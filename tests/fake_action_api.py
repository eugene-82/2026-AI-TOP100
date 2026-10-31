"""In-memory stand-in for the Action API, shaped after the 15 public TC situations.

The values are fixtures written for tests, not data read from the real Action API.
"""

import json
import re

import httpx

D = "2037-06-30T09:00:00+09:00"


def member(mid, name, phone, mtype="INDIVIDUAL", grade="MEMBER"):
    return {
        "member_id": mid, "name": name, "phone": phone, "birth_year": 1990, "member_type": mtype,
        "grade": grade, "status": "ACTIVE", "address": "제주 제주시 비공개로 1", "joined_at": "2037-03-05",
        "referred_by_member_id": None,
    }


def order(no, mid, amount, sku="WTM-STD-8", name="수박 특 8kg", qty=1, status="CONFIRMED", pay=None, ship=None, ordered="2037-06-25T10:00:00+09:00"):
    return {
        "order_no": no, "member_id": mid, "status": status, "status_changed_at": None, "ordered_at": ordered,
        "amount": amount, "recipient_name": "수령인", "shipping_address": "서울 비공개구 1", "inflow_tag": None,
        "ship_scheduled_at": ship, "failure_code": None, "payment_refs": pay or [f"PAY-{no}"],
        "refund_ids": [], "change_request_ids": [],
        "items": [{"sku": sku, "name": name, "qty": qty, "unit_price": amount // qty}],
    }


def shipment(sid, no, status, lot, qty=1, sku="WTM-STD-8", picked=None, delivered=None, invoice="INV-1"):
    return {
        "shipment_id": sid, "order_no": no, "status": status, "carrier": "시원배송", "invoice_no": invoice,
        "picked_up_at": picked, "delivered_at": delivered, "delivered_location": "문 앞", "return_reason": None,
        "item_condition": None, "ship_notice_sent_at": None,
        "items": [{"sku": sku, "qty": qty, "lot_id": lot}],
    }


def lot(lid, sku, brix=None):
    return {
        "lot_id": lid, "sku": sku, "packed_at": "2037-06-24T06:00:00+09:00", "measured_weight_g": 8200, "measured_brix": brix,
        "grade": "STANDARD", "qty_in_stock": 10, "status": "ACTIVE", "sprayed_at": None,
    }


def payment(no, order_no, method, amount):
    return {
        "approval_no": no, "order_no": order_no, "pay_method": method, "amount": amount, "paid_at": "2037-06-23T10:00:00+09:00",
        "status": "APPROVED", "payer_name": "결제자", "cancellation_request_ids": [], "card_last4": None,
    }


MEMBERS = [
    member("MB-77001", "서지호", "019-1111-5231"),
    member("MB-77002", "임태경", "019-2314-9701"),
    member("MB-77003", "강은비", "019-2222-4165"),
    member("MB-77004", "천우진", "019-3333-5298"),
    member("MB-77005", "윤재호", "019-4444-8326"),
    member("MB-79999", "타인회원", "019-9999-0000"),
    member("MB-77006", "신동혁", "019-5555-8845"),
    member("MB-77007", "채아름", "019-6666-6829"),
    member("MB-77008", "남기웅", "019-7777-6754"),
    member("MB-77016", "도현우", "019-8888-7864"),
    member("MB-77099", "도현우", "019-1234-0001"),  # same-name decoy
    member("MB-77017", "석민경", "019-1212-9440", grade="REGULAR"),
    member("MB-77010", "유상혁", "019-1313-7383"),
    member("MB-77011", "조은지", "019-1414-2279"),
    member("MB-77012", "표리원", "019-1515-4425"),
    member("MB-77013", "고은샘", "019-1616-5085"),
    member("MB-77014", "마준혁", "019-1717-3869"),
]
ORDERS = [
    order("100100003", "MB-77001", 32000, status="PAID"),
    order("100100005", "MB-77002", 32000, pay=["PAY-3706-0003"]),
    order("100100006", "MB-77002", 32000, pay=["PAY-3706-0004"]),
    order("100100011", "MB-77003", 34900),
    order("100100033", "MB-79999", 32000),
    order("100100032", "MB-77006", 32000),
    order("100100020", "MB-77007", 640000, qty=20),
    order("100100034", "MB-77008", 32000, status="PAID", ship="2037-07-01"),
    order("100100040", "MB-77016", 1600000, qty=50),
    order("100100041", "MB-77016", 1600000, qty=50),
    order("100100047", "MB-77017", 32000, ordered="2037-06-25T09:00:00+09:00"),
    order("100300009", "MB-77011", 39000, sku="HGL-BRIX-3", name="당도선별 하우스감귤 3kg"),
    order("100100072", "MB-77012", 32000),
    order("100400017", "MB-77013", 59000, sku="MNG-APL-2", name="애플망고 2kg"),
]
SHIPMENTS = [
    shipment("SHP-100100011-01", "100100011", "DELIVERED", "KD-WTM-370624-03", delivered="2037-06-26T15:00:00+09:00", picked="2037-06-25T09:00:00+09:00"),
    shipment("SHP-100100032-01", "100100032", "DELIVERED", "KD-WTM-370626-01", delivered="2037-06-28T15:00:00+09:00", picked="2037-06-27T09:00:00+09:00"),
    shipment("SHP-100100020-01", "100100020", "DELIVERED", "KD-WTM-370628-02", qty=12, delivered="2037-06-30T08:00:00+09:00", picked="2037-06-29T09:00:00+09:00"),
    shipment("SHP-100300009-01", "100300009", "DELIVERED", "KD-HGL-370624-03", sku="HGL-BRIX-3", delivered="2037-06-28T15:00:00+09:00", picked="2037-06-27T09:00:00+09:00"),
    shipment("SHP-100100072-01", "100100072", "DELIVERED", "KD-WTM-370624-01", delivered="2037-06-26T14:00:00+09:00", picked="2037-06-25T09:00:00+09:00"),
    shipment("SHP-100400017-01", "100400017", "READY", "KD-MNG-370604-01", sku="MNG-APL-2"),
]
LOTS = [
    lot("KD-WTM-370624-03", "WTM-STD-8"),
    lot("KD-HGL-370624-03", "HGL-BRIX-3", brix=10.2),
]
TICKETS = [
    {"ticket_id": "TK-1", "member_id": "MB-70001", "lot_id": "KD-WTM-370624-03", "created_at": "2037-06-28T10:00:00+09:00", "content": "다른 고객의 곰팡이 신고 원문", "handler": "이민준"},
]
PAYMENTS = [
    payment("PAY-3706-0003", "100100005", "BANK_TRANSFER", 32000),
    payment("PAY-3706-0004", "100100006", "CARD", 32000),
]
PRODUCTS = [
    {"sku": "WTM-STD-8", "name": "수박 특 8kg", "origin": "제주 교동", "variety": None, "listed_weight": "8kg", "grade": None, "price": 27900, "sale_state": "ON_SALE"},
]
PROMOS = [
    {"code": "SUBAK15", "name": "수박공구 15%", "benefit_type": "RATE", "benefit_value": 15, "valid_from": "2037-06-26", "valid_until": "2037-07-03", "target_skus": ["WTM-STD-8"], "stackable_with": ["REWARD_COUPON", "POINTS"]},
]
RECEIPT_ID = {"API-29": "refund_id", "API-35": "escalation_id", "API-26": "memo_id"}
POSTS = {
    r"^/api/orders/(\d+)/address-change-requests$": ("API-24", "order_no"),
    r"^/api/orders/(\d+)/schedule-change-requests$": ("API-25", "order_no"),
    r"^/api/orders/(\d+)/expedite-requests$": ("API-27", "order_no"),
    r"^/api/shipments/([\w-]+)/reship-requests$": ("API-28", "shipment_id"),
    r"^/api/refunds$": ("API-29", None),
    r"^/api/payments/([\w-]+)/cash-receipt-requests$": ("API-32", "approval_no"),
    r"^/api/members/([\w-]+)/coupon-issue-requests$": ("API-33", "member_id"),
    r"^/api/escalations$": ("API-35", None),
}


class FakeActionAPI:
    def __init__(self):
        self.calls = []  # (method, path, params, body, tc)
        self.seq = 0

    def transport(self):
        return httpx.MockTransport(self.handle)

    def client(self):
        return httpx.AsyncClient(transport=self.transport(), base_url="https://fake.action")

    def handle(self, request):
        path = request.url.path
        params = dict(request.url.params)
        body = json.loads(request.content) if request.content else None
        self.calls.append((request.method, path, params, body, request.headers.get("X-Aitop100-Test-Case-Id")))
        if not request.headers.get("Authorization", "").startswith("Bearer "):
            return httpx.Response(401, json={"code": "UNAUTHORIZED", "message": "x"})
        if request.method == "GET":
            return self.get(path, params)
        for pattern, (oid, key) in POSTS.items():
            m = re.match(pattern, path)
            if m:
                self.seq += 1
                rid = RECEIPT_ID.get(oid, "request_id")
                receipt = {rid: f"{'ESC' if oid == 'API-35' else 'REQ'}-20370630-{self.seq:03d}", "request_status": "SUBMITTED", "requested_at": D}
                if key:
                    receipt[key] = m.group(1)
                if oid == "API-29":
                    receipt["order_no"] = body["order_no"]
                return httpx.Response(200, json=receipt)
        return httpx.Response(404)

    def get(self, path, params):
        def one(rows, key, value):
            row = next((r for r in rows if r[key] == value), None)
            return httpx.Response(200, json=row) if row else httpx.Response(404)

        m = re.match(r"^/api/(\w[\w-]*)(?:/([^/]+))?(?:/(\w+))?$", path)
        if not m:
            return httpx.Response(404)
        kind, ident, sub = m.groups()
        if kind == "members" and ident:
            return one(MEMBERS, "member_id", ident)
        if kind == "members" and "name" in params:
            return httpx.Response(200, json=[x for x in MEMBERS if x["name"] == params["name"]])
        if kind == "orders" and ident:
            return one(ORDERS, "order_no", ident)
        if kind == "orders" and "member_id" in params:
            return httpx.Response(200, json=[x for x in ORDERS if x["member_id"] == params["member_id"]])
        if kind == "shipments" and ident:
            return one(SHIPMENTS, "shipment_id", ident)
        if kind == "shipments":
            return httpx.Response(200, json=[x for x in SHIPMENTS if x["order_no"] == params.get("order_no")])
        if kind == "lots" and sub == "investigation":
            return httpx.Response(404)
        if kind == "lots":
            return one(LOTS, "lot_id", ident)
        if kind == "tickets":
            return httpx.Response(200, json=[t for t in TICKETS if t["lot_id"] == params.get("lot_id") or t["member_id"] == params.get("member_id")])
        if kind == "payments" and ident:
            return one(PAYMENTS, "approval_no", ident)
        if kind == "payments":
            return httpx.Response(200, json=[p for p in PAYMENTS if p["order_no"] == params.get("order_no")])
        if kind == "products" and ident:
            return one(PRODUCTS, "sku", ident)
        if kind == "promos":
            return one(PROMOS, "code", ident)
        return httpx.Response(404)

    def ops(self):
        """Simplified call list: [(method, path)]."""
        return [(c[0], c[1]) for c in self.calls]
