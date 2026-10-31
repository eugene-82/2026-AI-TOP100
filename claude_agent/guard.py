"""Server-side authorization for every Action API call the model requests.

The model never supplies member IDs; they come from the channel-authenticated account.
Order-scoped calls require ownership proven by API-07 in this case. POSTs additionally
require the live-write switch. Results are sanitized before the model sees them.
"""

import asyncio
import json
import re
import secrets
import time

import httpx

from cs_agent.client import BASE_URL, OPERATIONS, ActionClient, ActionError
from cs_agent.models import INPUTS

TC_FORMAT = re.compile(r"^[A-Z]-\d{2}(?:-[a-z])?$")
PRIVATE_FIELDS = {
    "phone", "address", "shipping_address", "recipient_name", "payer_name",
    "card_last4", "birth_year", "content", "name", "delivered_location",
}
LANES = {"LANE1_BOT", "LANE2_HANDOFF", "LANE3_CLAIM"}
PUBLIC_GETS = {"API-01", "API-02", "API-20", "API-21"}
MEMBER_GETS = {"API-05", "API-08", "API-12", "API-15", "API-16"}
ORDER_GETS = {"API-11", "API-18", "API-30"}
LOT_GETS = {"API-03", "API-04", "API-06"}
BLOCKED = {"API-09", "API-13", "API-14", "resetMyActionData"}  # API-13 is server-internal only
ORDER_POSTS = {"API-22", "API-23", "API-24", "API-25", "API-26", "API-27", "API-38"}
SHIPMENT_POSTS = {"API-28", "API-37"}
PAYMENT_POSTS = {"API-31", "API-32"}
MEMBER_POSTS = {"API-33", "API-34"}


class EvalActionClient(ActionClient):
    """Codex's typed client, without the practice-only public-TC whitelist.

    Evaluation sends private TC IDs; the server validates them (INVALID_TEST_CASE_ID).
    """

    def __init__(self, token, tc_id, limiter, *, http=None, deadline=None, max_calls=14, live_writes=False):
        if not tc_id or not TC_FORMAT.match(tc_id):
            raise ActionError("INVALID_TC_FORMAT")
        if not token:
            raise ActionError("ACTION_TOKEN_MISSING")
        from pydantic import SecretStr

        self._token = SecretStr(token)
        self.tc_id = tc_id
        self.limiter = limiter
        self.http = http or httpx.AsyncClient(base_url=BASE_URL, timeout=6, follow_redirects=False)
        self.owns_http = http is None
        self.deadline = deadline or time.monotonic() + 30
        self.max_calls = max_calls
        self.calls = 0
        self.gate = _GuardPermits()
        self.live_writes = live_writes


class _GuardPermits:
    """One-time permits so ActionClient only sends POSTs that passed ToolGuard."""

    def __init__(self):
        self.permits = {}

    def issue(self, operation, request):
        permit = secrets.token_urlsafe(16)
        self.permits[permit] = json.dumps([operation, request], sort_keys=True, ensure_ascii=False)
        return permit

    def consume(self, permit, tc, operation, request):
        if not permit or self.permits.pop(permit, None) != json.dumps(
            [operation, request], sort_keys=True, ensure_ascii=False
        ):
            raise ActionError("INVALID_PERMIT")


def sanitize(value):
    if isinstance(value, list):
        return [sanitize(v) for v in value]
    if isinstance(value, dict):
        return {k: sanitize(v) for k, v in value.items() if k not in PRIVATE_FIELDS}
    return value


def dump(result):
    if isinstance(result, list):
        return [x.model_dump(mode="json") for x in result]
    if result is None:
        return None
    return result.model_dump(mode="json")


def nest(oid, flat):
    """Flattened tool arguments -> official request shape {path/query..., body:{...}}."""
    params = {name for name, _ in OPERATIONS[oid]["parameters"]}
    top = {k: v for k, v in flat.items() if k in params}
    body = {k: v for k, v in flat.items() if k not in params}
    schema = INPUTS[oid].model_json_schema()
    if "body" in schema.get("properties", {}):
        top["body"] = body
    elif body:
        raise ActionError("UNEXPECTED_ARGUMENT")
    return top


class ToolGuard:
    def __init__(self, client, case, kb, *, live_writes=False):
        self.client = client
        self.case = case
        self.kb = kb
        self.live_writes = live_writes
        self.log = []  # [{"tool","args","ok","code","ms","network"}]
        self._order_locks = {}

    # ---------- identity ----------
    async def resolve_member(self):
        """Channel-displayed login account -> member_id via API-13 name search + phone suffix."""
        c = self.case
        account = c.get("account") or {}
        if c["member_status"] != "UNRESOLVED":
            return c["member_id"]
        if not account.get("logged_in"):
            c["member_status"] = "NO_LOGIN"
            return None
        members = dump(await self._call("API-13", {"name": account["name"]}))
        matches = [
            m for m in members or []
            if m.get("name") == account["name"]
            and (not account.get("phone_last4") or re.sub(r"\D", "", m.get("phone", "")).endswith(account["phone_last4"]))
            and (not account.get("phone_prefix") or re.sub(r"\D", "", m.get("phone", "")).startswith(account["phone_prefix"]))
        ]
        if len(matches) == 1:
            m = matches[0]
            c["member_id"] = m["member_id"]
            c["member_status"] = "RESOLVED"
            c["member_profile"] = {k: m.get(k) for k in ("member_id", "member_type", "grade", "status", "joined_at")}
        else:
            c["member_status"] = "AMBIGUOUS" if matches else "NOT_FOUND"
        return c["member_id"]

    # ---------- ownership ----------
    async def verify_order(self, order_no):
        c = self.case
        if order_no in c["owned_orders"]:
            return True
        if order_no in c["foreign_orders"]:
            return False
        if not c["member_id"]:
            raise ActionError("LOGIN_ACCOUNT_REQUIRED")
        lock = self._order_locks.setdefault(order_no, asyncio.Lock())
        async with lock:
            if order_no in c["owned_orders"]:
                return True
            if order_no in c["foreign_orders"]:
                return False
            order = dump(await self._call("API-07", {"order_no": order_no}))
            if order["member_id"] != c["member_id"]:
                c["foreign_orders"].append(order_no)
                return False
            c["owned_orders"][order_no] = sanitize(order)
            return True

    def _remember(self, oid, key, data):
        ev = self.case["evidence"]
        ev[f"{oid}:{key}"] = data
        if len(ev) > 30:
            ev.pop(next(iter(ev)))

    # ---------- execution ----------
    async def _call(self, oid, request, permit=None):
        started = time.monotonic()
        entry = {"tool": oid, "args": request, "network": True}
        try:
            result = await self.client.call(oid, request, permit=permit)
            entry.update(ok=True)
            return result
        except ActionError as exc:
            entry.update(ok=False, code=exc.code, status=exc.status)
            raise
        finally:
            entry["ms"] = round((time.monotonic() - started) * 1000)
            self.log.append(entry)

    async def run(self, oid, flat):
        """Entry point for model tool calls. Returns a JSON-able dict; never raises."""
        try:
            return await self._run(oid, dict(flat or {}))
        except ActionError as exc:
            if exc.status == 404 or exc.code == "ACTION_HTTP_ERROR" and exc.status == 404:
                return {"error": "NOT_FOUND", "detail": "해당 값으로 조회된 결과가 없습니다."}
            return {"error": exc.code, "status": exc.status or None}
        except (ValueError, TypeError, KeyError) as exc:
            return {"error": "INVALID_ARGUMENTS", "detail": str(exc)[:200]}

    async def _run(self, oid, flat):
        c = self.case
        if oid in BLOCKED or oid not in OPERATIONS:
            raise ActionError("TOOL_NOT_AVAILABLE")
        method = OPERATIONS[oid]["method"]
        if oid in MEMBER_GETS or oid in MEMBER_POSTS:
            if not c["member_id"]:
                raise ActionError("LOGIN_ACCOUNT_REQUIRED")
            flat["member_id"] = c["member_id"]  # never trust a model-supplied member id
        request = INPUTS[oid].model_validate_json(json.dumps(nest(oid, flat))).model_dump(mode="json", exclude_none=True)
        if method == "GET":
            return await self._get(oid, request)
        return await self._post(oid, request)

    async def _get(self, oid, req):
        c = self.case
        if oid in PUBLIC_GETS:
            data = dump(await self._call(oid, req))
            if oid == "API-20":
                c["verified_promos"] = sorted(set(c["verified_promos"]) | {data["code"].upper()})
            self._remember(oid, next(iter(req.values())), data)
            return {"result": data}
        if oid == "API-07":
            owned = await self.verify_order(req["order_no"])
            if not owned:
                return {"result": {"order_no": req["order_no"], "owned_by_inbound_account": False},
                        "note": "인입 계정의 주문이 아님. 상태·주소·수령인 등 어떤 정보도 안내 금지."}
            return {"result": c["owned_orders"][req["order_no"]], "owned_by_inbound_account": True}
        if oid in MEMBER_GETS:
            data = sanitize(dump(await self._call(oid, req)))
            if oid == "API-12":
                c["member_profile"] = data
            self._remember(oid, c["member_id"], data)
            return {"result": data}
        if oid in ORDER_GETS:
            if not await self.verify_order(req["order_no"]):
                raise ActionError("ORDER_NOT_OWNED")
            data = sanitize(dump(await self._call(oid, req)))
            if oid == "API-11":
                for sh in data:
                    c["owned_shipments"][sh["shipment_id"]] = sh
                    c["owned_lots"] = sorted(set(c["owned_lots"]) | {i["lot_id"] for i in sh.get("items", [])})
            if oid == "API-18":
                for p in data:
                    c["owned_payments"][p["approval_no"]] = p
            self._remember(oid, req["order_no"], data)
            return {"result": data, "note": "빈 배열이면 해당 주문의 배송 건이 아직 없음(집하 전)." if oid == "API-11" and not data else None}
        if oid == "API-10":
            data = dump(await self._call(oid, req))
            if not await self.verify_order(data["order_no"]):
                raise ActionError("SHIPMENT_NOT_OWNED")
            data = sanitize(data)
            c["owned_shipments"][data["shipment_id"]] = data
            c["owned_lots"] = sorted(set(c["owned_lots"]) | {i["lot_id"] for i in data.get("items", [])})
            return {"result": data}
        if oid in LOT_GETS:
            if req["lot_id"] not in c["owned_lots"]:
                raise ActionError("LOT_NOT_LINKED_TO_OWNED_SHIPMENT")
            data = dump(await self._call(oid, req))
            if oid == "API-06":
                # Other customers' tickets: only counts/dates, never content or member ids.
                mine = [t for t in data if t.get("member_id") == c["member_id"]]
                data = {
                    "lot_id": req["lot_id"],
                    "report_count": len(data),
                    "other_customer_reports": len(data) - len(mine),
                    "report_dates": sorted(t.get("created_at", "")[:10] for t in data),
                }
            self._remember(oid, req["lot_id"], data)
            return {"result": data}
        if oid == "API-17":
            data = dump(await self._call(oid, req))
            if not data.get("order_no") or not await self.verify_order(data["order_no"]):
                raise ActionError("PAYMENT_NOT_OWNED")
            data = sanitize(data)
            c["owned_payments"][data["approval_no"]] = data
            return {"result": data}
        if oid == "API-19":
            data = dump(await self._call(oid, req))
            if data.get("member_id") != c["member_id"]:
                raise ActionError("SUBSCRIPTION_NOT_OWNED")
            c["subscriptions"][data["subscription_id"]] = sanitize(data)
            return {"result": sanitize(data)}
        if oid == "API-36":
            if req["escalation_id"] not in {r["receipt"].get("escalation_id") for r in c["receipts"]}:
                raise ActionError("ESCALATION_NOT_FROM_THIS_CASE")
            return {"result": dump(await self._call(oid, req))}
        raise ActionError("TOOL_NOT_AVAILABLE")

    async def _owned_payment(self, approval_no):
        c = self.case
        if approval_no in c["owned_payments"]:
            return True
        if any(approval_no in o.get("payment_refs", []) for o in c["owned_orders"].values()):
            return True
        return False

    async def _post(self, oid, req):
        c = self.case
        body = req.get("body") or {}
        target = None
        if oid in ORDER_POSTS:
            target = req["order_no"]
            if not await self.verify_order(target):
                raise ActionError("ORDER_NOT_OWNED")
            if oid == "API-24" and len(body.get("new_address", "").strip()) < 8:
                raise ActionError("DETAILED_ADDRESS_REQUIRED")
        elif oid in SHIPMENT_POSTS:
            target = req["shipment_id"]
            if target not in c["owned_shipments"]:
                raise ActionError("SHIPMENT_NOT_VERIFIED_IN_THIS_CASE")
        elif oid in PAYMENT_POSTS:
            target = req["approval_no"]
            if not await self._owned_payment(target):
                raise ActionError("PAYMENT_NOT_VERIFIED_IN_THIS_CASE")
        elif oid in MEMBER_POSTS:
            target = req["member_id"]
            if oid == "API-33":
                code = body["promo_code"].strip().upper()
                body["promo_code"] = code
                if code not in c["verified_promos"] and not self._known_code(code):
                    raise ActionError("UNREGISTERED_PROMO_CODE")
        elif oid == "API-29":
            target = body["order_no"]
            if not await self.verify_order(target):
                raise ActionError("ORDER_NOT_OWNED")
            paid = c["owned_orders"][target].get("amount", 0)
            if not 0 < body["amount"] <= paid:
                raise ActionError("REFUND_AMOUNT_EXCEEDS_ORDER")
        elif oid == "API-35":
            if body["lane"] not in LANES:
                raise ActionError("INVALID_LANE")
            body["reason"] = re.sub(r"01[016789][- ]?\d{3,4}[- ]?\d{4}", "[연락처 생략]", body["reason"])[:1000]
            target = body["lane"] + ":" + body["reason"][:60]
        elif oid == "API-39":
            if not c["member_id"]:
                raise ActionError("LOGIN_ACCOUNT_REQUIRED")
            target = req["sku"]
        elif oid == "API-40":
            target = req["subscription_id"]
            if target not in c["subscriptions"]:
                raise ActionError("SUBSCRIPTION_NOT_VERIFIED_IN_THIS_CASE")
        else:
            raise ActionError("TOOL_NOT_AVAILABLE")
        for r in c["receipts"]:
            if r["operation"] == oid and r["target"] == target and r.get("request") == req:
                return {"result": r["receipt"], "note": "이미 접수된 동일 요청(재호출 안 함)."}
        if not self.live_writes:
            self.log.append({"tool": oid, "args": req, "ok": False, "code": "LIVE_POST_DISABLED", "network": False, "ms": 0})
            raise ActionError("LIVE_POST_DISABLED")
        permit = self.client.gate.issue(oid, req)
        receipt = dump(await self._call(oid, req, permit=permit))
        c["receipts"].append({"operation": oid, "target": target, "request": req, "receipt": receipt})
        return {"result": receipt, "note": "접수(요청 기록)일 뿐 처리 완료가 아님."}

    def _known_code(self, code):
        # Compensation coupons (CARE*) are not promotions and may not be returned by API-20;
        # they must still be listed in the knowledge base. Everything else needs API-20.
        if not re.fullmatch(r"CARE\d{4,5}", code):
            return False
        return any(re.search(rf"\b{code}\b", d.text) for d in self.kb.search(code + " 보상 쿠폰", limit=8))
