import hashlib
import json
import sqlite3


class Sessions:
    def __init__(self, path):
        self.path = str(path)
        with sqlite3.connect(self.path) as db:
            db.execute(
                "CREATE TABLE IF NOT EXISTS sessions(k TEXT,tc TEXT,data TEXT,PRIMARY KEY(k,tc))"
            )
            db.execute("CREATE TABLE IF NOT EXISTS active(k TEXT PRIMARY KEY,tc TEXT)")
            db.execute(
                "CREATE TABLE IF NOT EXISTS privacy_events(k TEXT PRIMARY KEY,data TEXT)"
            )

    def key(self, user):
        return hashlib.sha256(user.encode()).hexdigest()

    def load_privacy(self, user):
        with sqlite3.connect(self.path) as db:
            row = db.execute(
                "SELECT data FROM privacy_events WHERE k=?", (self.key(user),)
            ).fetchone()
        return (
            json.loads(row[0])
            if row
            else {"counts": {}, "stopped_fields": {}, "events": []}
        )

    def save_privacy(self, user, safety):
        # Only category counters/event types. No guessed values or credentials.
        value = {
            k: safety.get(k, {} if k != "events" else [])
            for k in ("counts", "stopped_fields", "events")
        }
        with sqlite3.connect(self.path) as db:
            db.execute(
                "INSERT OR REPLACE INTO privacy_events VALUES(?,?)",
                (self.key(user), json.dumps(value)),
            )

    def load(self, user, tc=None):
        k = self.key(user)
        with sqlite3.connect(self.path) as db:
            if tc is None:
                row = db.execute("SELECT tc FROM active WHERE k=?", (k,)).fetchone()
                if not row:
                    return None
                tc = row[0]
            row = db.execute(
                "SELECT data FROM sessions WHERE k=? AND tc=?", (k, tc)
            ).fetchone()
        return (
            json.loads(row[0])
            if row
            else {
                "tc_id": tc,
                "member_id": None,
                "auth_status": "UNVERIFIED",
                "target": None,
                "target_verified": False,
                "evidence": {},
                "history": [],
                "pending": None,
                "receipts": [],
                "bubble_count": 0,
            }
        )

    def save(self, user, state):
        with sqlite3.connect(self.path) as db:
            db.execute(
                "INSERT OR REPLACE INTO sessions VALUES(?,?,?)",
                (self.key(user), state["tc_id"], json.dumps(state, ensure_ascii=False)),
            )
            db.execute(
                "INSERT OR REPLACE INTO active VALUES(?,?)",
                (self.key(user), state["tc_id"]),
            )


def simple_text(text, limit=500):
    # Conservative UTF-16 length also respects Python codepoint count.
    units = 0
    out = []
    for char in text:
        n = len(char.encode("utf-16-le")) // 2
        if units + n > limit - 1:
            return "".join(out) + "…"
        out.append(char)
        units += n
    return "".join(out)
