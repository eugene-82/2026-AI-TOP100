"""SQLite case store. One row per (hashed chat user, TC). No tokens are stored."""

import hashlib
import json
import sqlite3
import threading
import time

HISTORY_TURNS = 12


def new_case(tc_id):
    return {
        "tc_id": tc_id,
        "account": None,  # channel-displayed login account from case metadata
        "inquiry_date": None,
        "member_id": None,
        "member_status": "UNRESOLVED",  # UNRESOLVED | RESOLVED | NOT_FOUND | AMBIGUOUS | NO_LOGIN
        "member_profile": None,  # sanitized: member_type, grade, status, joined_at
        "owned_orders": {},  # order_no -> sanitized order
        "foreign_orders": [],  # order numbers verified to belong to another member
        "owned_shipments": {},  # shipment_id -> sanitized shipment
        "owned_payments": {},  # approval_no -> sanitized payment
        "owned_lots": [],
        "subscriptions": {},
        "verified_promos": [],
        "evidence": {},  # "API-xx:key" -> sanitized result (bounded)
        "receipts": [],  # [{"operation","target","receipt"}]
        "media": [],
        "transcripts": [],
        "history": [],  # [{"role","text"}]
        "bubbles": 0,
        "created_at": time.time(),
    }


class CaseStore:
    def __init__(self, path):
        self.path = str(path)
        self._lock = threading.Lock()
        with self._db() as db:
            db.execute("CREATE TABLE IF NOT EXISTS cases(k TEXT, tc TEXT, data TEXT, updated REAL, PRIMARY KEY(k, tc))")
            db.execute("CREATE TABLE IF NOT EXISTS active(k TEXT PRIMARY KEY, tc TEXT)")

    def _db(self):
        db = sqlite3.connect(self.path, timeout=5)
        db.execute("PRAGMA journal_mode=WAL")
        return db

    @staticmethod
    def key(user):
        return hashlib.sha256(user.encode()).hexdigest()

    def active_tc(self, user):
        with self._db() as db:
            row = db.execute("SELECT tc FROM active WHERE k=?", (self.key(user),)).fetchone()
        return row[0] if row else None

    def load(self, user, tc_id):
        with self._db() as db:
            row = db.execute("SELECT data FROM cases WHERE k=? AND tc=?", (self.key(user), tc_id)).fetchone()
        return json.loads(row[0]) if row else None

    def save(self, user, case):
        case["history"] = case["history"][-HISTORY_TURNS * 2 :]
        with self._lock, self._db() as db:
            db.execute(
                "INSERT OR REPLACE INTO cases VALUES(?,?,?,?)",
                (self.key(user), case["tc_id"], json.dumps(case, ensure_ascii=False), time.time()),
            )
            db.execute("INSERT OR REPLACE INTO active VALUES(?,?)", (self.key(user), case["tc_id"]))

    def reset(self, user, tc_id):
        with self._lock, self._db() as db:
            db.execute("DELETE FROM cases WHERE k=? AND tc=?", (self.key(user), tc_id))
