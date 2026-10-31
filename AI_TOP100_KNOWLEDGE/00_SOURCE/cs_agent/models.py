from __future__ import annotations

from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, TypeAdapter


class Model(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, allow_inf_nan=False)


class Error(Model):
    code: str
    message: str


class OrderRestoreRequestsReceipt(Model):
    request_id: str
    order_no: str
    request_status: Literal["SUBMITTED"]
    requested_at: datetime


class OrderChangeRequestsReceipt(Model):
    request_id: str
    order_no: str
    request_status: Literal["SUBMITTED"]
    requested_at: datetime


class AddressChangeRequestsReceipt(Model):
    request_id: str
    order_no: str
    request_status: Literal["SUBMITTED"]
    requested_at: datetime


class ScheduleChangeRequestsReceipt(Model):
    request_id: str
    order_no: str
    request_status: Literal["SUBMITTED"]
    requested_at: datetime


class OrderMemosReceipt(Model):
    memo_id: str
    order_no: str
    request_status: Literal["SUBMITTED"]
    requested_at: datetime


class ExpediteRequestsReceipt(Model):
    request_id: str
    order_no: str
    request_status: Literal["SUBMITTED"]
    requested_at: datetime


class ReshipRequestsReceipt(Model):
    request_id: str
    shipment_id: str
    request_status: Literal["SUBMITTED"]
    requested_at: datetime


class RefundsReceipt(Model):
    refund_id: str
    order_no: str
    request_status: Literal["SUBMITTED"]
    requested_at: datetime


class PaymentCancellationRequestsReceipt(Model):
    request_id: str
    approval_no: str
    request_status: Literal["SUBMITTED"]
    requested_at: datetime


class CashReceiptRequestsReceipt(Model):
    request_id: str
    approval_no: str
    request_status: Literal["SUBMITTED"]
    requested_at: datetime


class CouponIssueRequestsReceipt(Model):
    request_id: str
    member_id: str
    request_status: Literal["SUBMITTED"]
    requested_at: datetime


class RewardRequestsReceipt(Model):
    request_id: str
    member_id: str
    request_status: Literal["SUBMITTED"]
    requested_at: datetime


class EscalationsReceipt(Model):
    escalation_id: str
    request_status: Literal["SUBMITTED"]
    requested_at: datetime


class ReshipChargeRequestsReceipt(Model):
    request_id: str
    shipment_id: str
    request_status: Literal["SUBMITTED"]
    requested_at: datetime


class PickupRequestsReceipt(Model):
    request_id: str
    order_no: str
    request_status: Literal["SUBMITTED"]
    requested_at: datetime


class RestockNotificationRequestsReceipt(Model):
    request_id: str
    sku: str
    request_status: Literal["SUBMITTED"]
    requested_at: datetime


class SubscriptionChangeRequestsReceipt(Model):
    request_id: str
    subscription_id: str
    request_status: Literal["SUBMITTED"]
    requested_at: datetime


class AddressChangeRequests(Model):
    request_id: str
    order_no: str
    request_status: Literal["SUBMITTED"]
    requested_at: datetime
    new_address: str


class CashReceiptRequests(Model):
    request_id: str
    approval_no: str
    request_status: Literal["SUBMITTED"]
    requested_at: datetime
    receipt_number: str


class CouponIssueRequests(Model):
    request_id: str
    member_id: str
    request_status: Literal["SUBMITTED"]
    requested_at: datetime
    promo_code: str


class Coupons(Model):
    coupon_id: str
    member_id: str
    promo_code: str
    issued_at: datetime
    expires_at: date
    used_at: datetime | None


class Escalations(Model):
    escalation_id: str
    request_status: Literal["SUBMITTED"]
    requested_at: datetime
    lane: str
    reason: str
    status: Literal["APPROVED", "REJECTED", "PENDING"]


class ExpediteRequests(Model):
    request_id: str
    order_no: str
    request_status: Literal["SUBMITTED"]
    requested_at: datetime
    qty: int
    reason: str


class Inventory(Model):
    sku: str
    total_qty: int
    sale_state: Literal["ON_SALE", "PREORDER", "SOLD_OUT", "CLOSED"]


class LotInvestigations(Model):
    lot_id: str
    status: Literal["IN_PROGRESS", "CLOSED"]
    symptom: Literal["BLACK_HEART", "MOLD"]
    liability: Literal["DISTRIBUTION", "PRODUCTION", "CARRIER", None]
    finding: str | None
    disclosure_approved: bool | None
    opened_at: datetime
    closed_at: datetime | None


class Lots(Model):
    lot_id: str
    sku: str
    packed_at: datetime
    measured_weight_g: int
    measured_brix: float | None
    grade: Literal["PREMIUM", "STANDARD", "FAIR", "IMPERFECT", "REJECT"]
    qty_in_stock: int
    status: Literal["ACTIVE", "HOLD", "DISPOSED"]
    sprayed_at: date | None


class Members(Model):
    member_id: str
    name: str
    phone: str
    birth_year: int
    member_type: Literal["INDIVIDUAL", "BUSINESS", "GROUP_BUY_OPERATOR"]
    grade: Literal["MEMBER", "REGULAR"]
    status: Literal["ACTIVE", "WITHDRAWAL_REQUESTED", "WITHDRAWN"]
    address: str | None
    joined_at: date
    referred_by_member_id: str | None


class OrderChangeRequests(Model):
    request_id: str
    order_no: str
    request_status: Literal["SUBMITTED"]
    requested_at: datetime
    requested_items: list[str]


class OrderItems(Model):
    order_no: str
    sku: str
    name: str
    qty: int
    unit_price: int


class OrderMemos(Model):
    memo_id: str
    order_no: str
    request_status: Literal["SUBMITTED"]
    requested_at: datetime
    memo: str


class OrderRestoreRequests(Model):
    request_id: str
    order_no: str
    request_status: Literal["SUBMITTED"]
    requested_at: datetime


class OrdersItemsItem(Model):
    sku: str
    name: str
    qty: int
    unit_price: int


class Orders(Model):
    order_no: str
    member_id: str
    status: Literal["PAID", "CONFIRMED", "CANCEL_REQUESTED", "CANCELED", "FAILED"]
    status_changed_at: datetime | None
    ordered_at: datetime
    amount: int
    recipient_name: str
    shipping_address: str
    inflow_tag: str | None
    ship_scheduled_at: date | None
    failure_code: str | None
    payment_refs: list[str]
    refund_ids: list[str]
    change_request_ids: list[str]
    items: list[OrdersItemsItem]


class PaymentCancellationRequests(Model):
    request_id: str
    approval_no: str
    request_status: Literal["SUBMITTED"]
    requested_at: datetime


class Payments(Model):
    approval_no: str
    order_no: str | None
    pay_method: str
    amount: int
    paid_at: datetime
    status: Literal["APPROVED", "CANCELED"]
    payer_name: str | None
    cancellation_request_ids: list[str]
    card_last4: str | None


class PickupRequests(Model):
    request_id: str
    order_no: str
    request_status: Literal["SUBMITTED"]
    requested_at: datetime
    qty: int
    trigger: str
    cost_bearer: Literal["SELLER", "CUSTOMER"]


class PointEntries(Model):
    entry_id: str
    member_id: str
    amount: int
    granted_at: date
    expires_at: date


class Products(Model):
    sku: str
    name: str
    origin: str
    variety: str | None
    listed_weight: str
    grade: list[Literal["PREMIUM", "STANDARD", "FAIR", "IMPERFECT", "REJECT"]] | None
    price: int
    sale_state: Literal["ON_SALE", "PREORDER", "SOLD_OUT", "CLOSED"]


class Promotions(Model):
    code: str
    name: str
    benefit_type: Literal["RATE", "AMOUNT"]
    benefit_value: int
    valid_from: date
    valid_until: date | None
    target_skus: list[str] | None
    stackable_with: list[Literal["DISCOUNT_CODE", "REWARD_COUPON", "POINTS"]]


class Refunds(Model):
    refund_id: str
    request_status: Literal["SUBMITTED"]
    requested_at: datetime
    order_no: str
    amount: int
    reason: str


class ReshipChargeRequests(Model):
    request_id: str
    shipment_id: str
    request_status: Literal["SUBMITTED"]
    requested_at: datetime
    charge_amount: int


class ReshipRequests(Model):
    request_id: str
    shipment_id: str
    request_status: Literal["SUBMITTED"]
    requested_at: datetime


class RestockNotificationRequests(Model):
    request_id: str
    sku: str
    request_status: Literal["SUBMITTED"]
    requested_at: datetime


class RewardRequests(Model):
    request_id: str
    member_id: str
    request_status: Literal["SUBMITTED"]
    requested_at: datetime


class ScheduleChangeRequests(Model):
    request_id: str
    order_no: str
    request_status: Literal["SUBMITTED"]
    requested_at: datetime
    requested_date: date


class ShipmentItems(Model):
    shipment_id: str
    sku: str
    qty: int
    lot_id: str


class ShipmentsItemsItem(Model):
    sku: str
    qty: int
    lot_id: str


class Shipments(Model):
    shipment_id: str
    order_no: str
    status: Literal["READY", "IN_TRANSIT", "DELIVERED", "RETURNED"]
    carrier: str
    invoice_no: str
    picked_up_at: datetime | None
    delivered_at: datetime | None
    delivered_location: str | None
    return_reason: str | None
    item_condition: str | None
    ship_notice_sent_at: datetime | None
    items: list[ShipmentsItemsItem]


class SubscriptionChangeRequests(Model):
    request_id: str
    subscription_id: str
    request_status: Literal["SUBMITTED"]
    requested_at: datetime
    kind: Literal["SKIP", "CANCEL"]


class Subscriptions(Model):
    subscription_id: str
    member_id: str
    sku: str
    status: Literal["ACTIVE", "CANCELED"]
    interval: str
    started_at: date


class Tickets(Model):
    ticket_id: str
    member_id: str
    lot_id: str | None
    created_at: datetime
    content: str
    handler: str


class API01Input(Model):
    sku: str


class API02Input(Model):
    item: str


class API03Input(Model):
    lot_id: str


class API04Input(Model):
    lot_id: str


class API05Input(Model):
    member_id: str


class API06Input(Model):
    lot_id: str


class API07Input(Model):
    order_no: str


class API08Input(Model):
    member_id: str


class API09Input(Model):
    inflow_tag: str


class API10Input(Model):
    shipment_id: str


class API11Input(Model):
    order_no: str


class API12Input(Model):
    member_id: str


class API13Input(Model):
    name: str


class API14Input(Model):
    referred_by: str


class API15Input(Model):
    member_id: str


class API16Input(Model):
    member_id: str


class API17Input(Model):
    approval_no: str


class API18Input(Model):
    order_no: str


class API19Input(Model):
    subscription_id: str


class API20Input(Model):
    code: str


class API21Input(Model):
    sku: str


class API22InputBody(Model):
    pass


class API22Input(Model):
    order_no: str
    body: API22InputBody | None = None


class API23InputBody(Model):
    requested_items: list[str]


class API23Input(Model):
    order_no: str
    body: API23InputBody


class API24InputBody(Model):
    new_address: str


class API24Input(Model):
    order_no: str
    body: API24InputBody


class API25InputBody(Model):
    requested_date: date


class API25Input(Model):
    order_no: str
    body: API25InputBody


class API26InputBody(Model):
    memo: str


class API26Input(Model):
    order_no: str
    body: API26InputBody


class API27InputBody(Model):
    qty: int
    reason: str


class API27Input(Model):
    order_no: str
    body: API27InputBody


class API28InputBody(Model):
    pass


class API28Input(Model):
    shipment_id: str
    body: API28InputBody | None = None


class API29InputBody(Model):
    order_no: str
    amount: int
    reason: str


class API29Input(Model):
    body: API29InputBody


class API30Input(Model):
    order_no: str


class API31InputBody(Model):
    pass


class API31Input(Model):
    approval_no: str
    body: API31InputBody | None = None


class API32InputBody(Model):
    receipt_number: str


class API32Input(Model):
    approval_no: str
    body: API32InputBody


class API33InputBody(Model):
    promo_code: str


class API33Input(Model):
    member_id: str
    body: API33InputBody


class API34InputBody(Model):
    pass


class API34Input(Model):
    member_id: str
    body: API34InputBody | None = None


class API35InputBody(Model):
    lane: str
    reason: str


class API35Input(Model):
    body: API35InputBody


class API36Input(Model):
    escalation_id: str


class API37InputBody(Model):
    charge_amount: int


class API37Input(Model):
    shipment_id: str
    body: API37InputBody


class API38InputBody(Model):
    qty: int
    trigger: str
    cost_bearer: Literal["SELLER", "CUSTOMER"]


class API38Input(Model):
    order_no: str
    body: API38InputBody


class API39InputBody(Model):
    pass


class API39Input(Model):
    sku: str
    body: API39InputBody | None = None


class API40InputBody(Model):
    kind: Literal["SKIP", "CANCEL"]


class API40Input(Model):
    subscription_id: str
    body: API40InputBody


class ResetDataInput(Model):
    pass


for _model in list(globals().values()):
    if isinstance(_model, type) and issubclass(_model, Model):
        _model.model_rebuild()

INPUTS = {
    "API-01": API01Input,
    "API-02": API02Input,
    "API-03": API03Input,
    "API-04": API04Input,
    "API-05": API05Input,
    "API-06": API06Input,
    "API-07": API07Input,
    "API-08": API08Input,
    "API-09": API09Input,
    "API-10": API10Input,
    "API-11": API11Input,
    "API-12": API12Input,
    "API-13": API13Input,
    "API-14": API14Input,
    "API-15": API15Input,
    "API-16": API16Input,
    "API-17": API17Input,
    "API-18": API18Input,
    "API-19": API19Input,
    "API-20": API20Input,
    "API-21": API21Input,
    "API-22": API22Input,
    "API-23": API23Input,
    "API-24": API24Input,
    "API-25": API25Input,
    "API-26": API26Input,
    "API-27": API27Input,
    "API-28": API28Input,
    "API-29": API29Input,
    "API-30": API30Input,
    "API-31": API31Input,
    "API-32": API32Input,
    "API-33": API33Input,
    "API-34": API34Input,
    "API-35": API35Input,
    "API-36": API36Input,
    "API-37": API37Input,
    "API-38": API38Input,
    "API-39": API39Input,
    "API-40": API40Input,
    "resetMyActionData": ResetDataInput,
}
OUTPUTS = {
    "API-01": TypeAdapter(Products),
    "API-02": TypeAdapter(list[Products]),
    "API-03": TypeAdapter(Lots),
    "API-04": TypeAdapter(LotInvestigations),
    "API-05": TypeAdapter(list[Tickets]),
    "API-06": TypeAdapter(list[Tickets]),
    "API-07": TypeAdapter(Orders),
    "API-08": TypeAdapter(list[Orders]),
    "API-09": TypeAdapter(list[Orders]),
    "API-10": TypeAdapter(Shipments),
    "API-11": TypeAdapter(list[Shipments]),
    "API-12": TypeAdapter(Members),
    "API-13": TypeAdapter(list[Members]),
    "API-14": TypeAdapter(list[Members]),
    "API-15": TypeAdapter(list[PointEntries]),
    "API-16": TypeAdapter(list[Coupons]),
    "API-17": TypeAdapter(Payments),
    "API-18": TypeAdapter(list[Payments]),
    "API-19": TypeAdapter(Subscriptions),
    "API-20": TypeAdapter(Promotions),
    "API-21": TypeAdapter(list[Inventory]),
    "API-22": TypeAdapter(OrderRestoreRequestsReceipt),
    "API-23": TypeAdapter(OrderChangeRequestsReceipt),
    "API-24": TypeAdapter(AddressChangeRequestsReceipt),
    "API-25": TypeAdapter(ScheduleChangeRequestsReceipt),
    "API-26": TypeAdapter(OrderMemosReceipt),
    "API-27": TypeAdapter(ExpediteRequestsReceipt),
    "API-28": TypeAdapter(ReshipRequestsReceipt),
    "API-29": TypeAdapter(RefundsReceipt),
    "API-30": TypeAdapter(list[Refunds]),
    "API-31": TypeAdapter(PaymentCancellationRequestsReceipt),
    "API-32": TypeAdapter(CashReceiptRequestsReceipt),
    "API-33": TypeAdapter(CouponIssueRequestsReceipt),
    "API-34": TypeAdapter(RewardRequestsReceipt),
    "API-35": TypeAdapter(EscalationsReceipt),
    "API-36": TypeAdapter(Escalations),
    "API-37": TypeAdapter(ReshipChargeRequestsReceipt),
    "API-38": TypeAdapter(PickupRequestsReceipt),
    "API-39": TypeAdapter(RestockNotificationRequestsReceipt),
    "API-40": TypeAdapter(SubscriptionChangeRequestsReceipt),
    "resetMyActionData": TypeAdapter(None),
}
