import asyncio
import hashlib
import json
import sqlite3
import time
from pathlib import Path
from urllib.parse import quote

import httpx
from pydantic import BaseModel, SecretStr

from .models import INPUTS, OUTPUTS
from .typed_methods import TypedMethods

DATA = Path(__file__).parent / "data"
OPERATIONS = json.loads(
    (Path(__file__).parent / "operations.json").read_text(encoding="utf8")
)
PUBLIC_TCS = frozenset(
    c["id"] for c in json.loads((DATA / "public-tcs.json").read_text(encoding="utf8"))
)
BASE_URL = "https://gyodong-mall-action.aitop100.org"


class ActionError(Exception):
    def __init__(self, code, status=0, retry_after=0):
        super().__init__(code)
        self.code = code
        self.status = status
        self.retry_after = retry_after


class CallLimiter:
    """SQLite shared process/restart accounting. No tokens/PII in database."""

    def __init__(self, path, token, cap=3000):
        self.path = str(path)
        self.key = hashlib.sha256(token.encode()).hexdigest()
        self.cap = cap
        with sqlite3.connect(self.path) as db:
            db.execute("CREATE TABLE IF NOT EXISTS calls(k TEXT,t REAL)")
            db.execute(
                "CREATE TABLE IF NOT EXISTS cooldown(k TEXT PRIMARY KEY,until REAL,blocked INTEGER)"
            )

    def reserve(self):
        now = time.time()
        with sqlite3.connect(self.path, timeout=2) as db:
            db.execute("BEGIN IMMEDIATE")
            c = db.execute(
                "SELECT until,blocked FROM cooldown WHERE k=?", (self.key,)
            ).fetchone()
            if c and (c[1] or c[0] > now):
                raise ActionError("RATE_LIMIT", 429, max(0, c[0] - now))
            total = db.execute(
                "SELECT count(*) FROM calls WHERE k=?", (self.key,)
            ).fetchone()[0]
            recent = db.execute(
                "SELECT count(*) FROM calls WHERE k=? AND t>?", (self.key, now - 60)
            ).fetchone()[0]
            if total >= self.cap:
                raise ActionError("TOTAL_CALL_LIMIT", 429)
            if recent >= 100:
                raise ActionError("WINDOW_LIMIT", 429, 60)
            db.execute("INSERT INTO calls VALUES(?,?)", (self.key, now))

    def cooldown(self, seconds, blocked=False):
        with sqlite3.connect(self.path) as db:
            db.execute(
                "INSERT INTO cooldown VALUES(?,?,?) ON CONFLICT(k) DO UPDATE SET until=max(until,excluded.until),blocked=max(blocked,excluded.blocked)",
                (self.key, time.time() + seconds, int(blocked)),
            )


class ActionClient(TypedMethods):
    def __init__(
        self,
        token,
        tc_id,
        limiter,
        *,
        http=None,
        deadline=None,
        max_calls=8,
        gate=None,
        live_writes=False,
    ):
        if tc_id not in PUBLIC_TCS:
            raise ActionError("PUBLIC_TC_REQUIRED")
        if not token:
            raise ActionError("ACTION_TOKEN_MISSING")
        self._token = SecretStr(token)
        self.tc_id = tc_id
        self.limiter = limiter
        self.http = http or httpx.AsyncClient(
            base_url=BASE_URL, timeout=5, follow_redirects=False
        )
        self.owns_http = http is None
        self.deadline = deadline or time.monotonic() + 15
        self.max_calls = max_calls
        self.calls = 0
        self.gate = gate
        self.live_writes = live_writes

    async def close(self):
        if self.owns_http:
            await self.http.aclose()

    async def call(self, operation, request, *, permit=None):
        op = OPERATIONS[operation]
        if operation == "resetMyActionData":
            raise ActionError("RESET_REQUIRES_SEPARATE_USER_APPROVAL")
        value = (
            request.model_dump(mode="json", exclude_none=True)
            if isinstance(request, BaseModel)
            else request
        )
        req = INPUTS[operation].model_validate_json(json.dumps(value))
        value = req.model_dump(mode="json", exclude_none=True)
        if op["method"] == "POST":
            if not self.live_writes:
                raise ActionError("LIVE_POST_NOT_APPROVED")
            if not self.gate:
                raise ActionError("POLICY_GATE_REQUIRED")
            self.gate.consume(permit, self.tc_id, operation, value)
        path = op["path"].split("?")[0]
        params = {}
        for name, location in op["parameters"]:
            if location == "path":
                path = path.replace("{" + name + "}", quote(str(value[name]), safe=""))
            else:
                params[name] = value[name]
        for attempt in range(2 if op["method"] == "GET" else 1):
            remaining = self.deadline - time.monotonic()
            if remaining <= 0:
                raise ActionError("DEADLINE")
            if self.calls >= self.max_calls:
                raise ActionError("REQUEST_CALL_LIMIT")
            self.limiter.reserve()
            self.calls += 1
            try:
                response = await asyncio.wait_for(
                    self.http.request(
                        op["method"],
                        path,
                        params=params or None,
                        json=value.get("body", {}) if op["method"] == "POST" else None,
                        headers={
                            "Authorization": "Bearer " + self._token.get_secret_value(),
                            "X-Aitop100-Test-Case-Id": self.tc_id,
                        },
                    ),
                    min(5, remaining),
                )
            except (httpx.HTTPError, TimeoutError):
                raise ActionError("TRANSPORT_UNCERTAIN") from None
            if response.status_code == 429:
                try:
                    detail = response.json()
                except ValueError:
                    detail = {}
                blocked = detail.get("message") == "누적 API 호출 한도를 초과했습니다."
                try:
                    delay = max(0, float(response.headers.get("Retry-After", "60")))
                except ValueError:
                    delay = 60
                if not 0 <= delay <= 86400:
                    delay = 86400
                self.limiter.cooldown(delay, blocked)
                if (
                    not blocked
                    and attempt == 0
                    and op["method"] == "GET"
                    and delay < self.deadline - time.monotonic()
                ):
                    await asyncio.sleep(delay)
                    continue
                raise ActionError(
                    "TOTAL_CALL_LIMIT" if blocked else "RATE_LIMIT", 429, delay
                )
            if response.status_code >= 400:
                raise ActionError("ACTION_HTTP_ERROR", response.status_code)
            if response.status_code not in (200, 204):
                raise ActionError("UNEXPECTED_STATUS", response.status_code)
            try:
                return OUTPUTS[operation].validate_json(
                    response.content if response.status_code != 204 else b"null"
                )
            except ValueError:
                raise ActionError("RESPONSE_SCHEMA_MISMATCH") from None
