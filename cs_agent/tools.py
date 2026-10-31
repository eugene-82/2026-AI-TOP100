import json
import re

from .client import OPERATIONS, ActionError
from .models import INPUTS
from .policy import digest

PUBLIC_READS = {"API-01", "API-02", "API-20", "API-21"}
MEMBER_READS = {"API-05", "API-08", "API-12", "API-15", "API-16"}


def tool_schemas():
    tools = []
    for oid, op in OPERATIONS.items():
        if oid == "resetMyActionData" or oid in ("API-09", "API-13", "API-14"):
            continue
        tools.append(
            {
                "name": oid.replace("-", "_"),
                "description": (
                    "Read, ownership checked: "
                    if op["method"] == "GET"
                    else "Prepare only; never submits: "
                )
                + op["summary"],
                "parameters": INPUTS[oid].model_json_schema(),
            }
        )
    tools.extend(
        [
            {
                "name": "verify_identity",
                "description": "Match customer supplied name and full phone. No partial results disclosed.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "name": {"type": "string"},
                        "phone": {"type": "string"},
                    },
                    "required": ["name", "phone"],
                    "additionalProperties": False,
                },
            },
            {
                "name": "respond",
                "description": "Concise Korean customer reply; never claim unperformed actions or invent policy.",
                "parameters": {
                    "type": "object",
                    "properties": {"text": {"type": "string"}},
                    "required": ["text"],
                    "additionalProperties": False,
                },
            },
        ]
    )
    return tools


class CSTools:
    def __init__(self, client, state, gate):
        self.client = client
        self.s = state
        self.gate = gate

    async def fetch(self, oid, args):
        result = await self.client.call(oid, args)
        return (
            [x.model_dump(mode="json") for x in result]
            if isinstance(result, list)
            else result.model_dump(mode="json")
        )

    async def identity(self, args):
        name = args.get("name", "")
        phone = re.sub(r"\D", "", args.get("phone", ""))
        utterances = " ".join(
            x["text"] for x in self.s["history"] if x["role"] == "user"
        )
        if (
            not name
            or name not in utterances
            or len(phone) < 10
            or phone not in re.sub(r"\D", "", utterances)
        ):
            raise ActionError("CUSTOMER_IDENTITY_INPUT_REQUIRED")
        rows = await self.fetch("API-13", {"name": name})
        matches = [
            r
            for r in rows
            if r["name"] == name and re.sub(r"\D", "", r["phone"]) == phone
        ]
        if len(matches) != 1:
            raise ActionError("IDENTITY_NOT_VERIFIED")
        if self.s.get("member_id") != matches[0]["member_id"]:
            self.s.update(
                target_verified=False, evidence={}, pending=None, confirmed_digest=None
            )
        self.s["member_id"] = matches[0]["member_id"]
        return {"verified": True, "member_id": self.s["member_id"]}

    async def own_order(self, order):
        if not self.s["member_id"] or order != self.s["target"]:
            raise ActionError("CONFIRMED_TARGET_REQUIRED")
        raw = await self.fetch("API-07", {"order_no": order})
        if raw["member_id"] != self.s["member_id"]:
            self.s["target_verified"] = False
            raise ActionError("OTHER_CUSTOMER_ORDER")
        self.s["target_verified"] = True
        self.s["evidence"]["API-07"] = raw
        return raw

    async def read(self, oid, args):
        if oid in PUBLIC_READS:
            raw = await self.fetch(oid, args)
            self.s["evidence"][oid] = raw
            return raw
        if not self.s["member_id"]:
            raise ActionError("IDENTITY_REQUIRED")
        if oid == "API-07":
            raw = await self.own_order(args["order_no"])
        elif oid in MEMBER_READS:
            if args.get("member_id") != self.s["member_id"]:
                raise ActionError("OTHER_CUSTOMER")
            raw = await self.fetch(oid, args)
        elif oid in ("API-11", "API-18", "API-30"):
            await self.own_order(args["order_no"])
            raw = await self.fetch(oid, args)
        elif oid in ("API-03", "API-04", "API-06"):
            lots = {
                i["lot_id"]
                for sh in self.s["evidence"].get("API-11", [])
                for i in sh["items"]
            }
            if args["lot_id"] not in lots:
                raise ActionError("LOT_NOT_LINKED_TO_TARGET")
            raw = await self.fetch(oid, args)
            if oid == "API-06":
                raw = {"report_count": len(raw)}
            if oid == "API-04" and not raw.get("disclosure_approved"):
                raw = {"status": raw["status"], "disclosure_approved": False}
        elif oid == "API-10":
            shipments = self.s["evidence"].get("API-11", [])
            if args["shipment_id"] not in {x["shipment_id"] for x in shipments}:
                raise ActionError("SHIPMENT_NOT_VERIFIED")
            raw = await self.fetch(oid, args)
        elif oid == "API-17":
            order = self.s["evidence"].get("API-07", {})
            if args["approval_no"] not in order.get("payment_refs", []):
                raise ActionError("PAYMENT_NOT_VERIFIED")
            raw = await self.fetch(oid, args)
        elif oid == "API-19":
            raw = await self.fetch(oid, args)
            if raw["member_id"] != self.s["member_id"]:
                raise ActionError("OTHER_CUSTOMER")
        elif oid == "API-36":
            if args["escalation_id"] not in {
                r.get("escalation_id") for r in self.s["receipts"]
            }:
                raise ActionError("RECEIPT_NOT_VERIFIED")
            raw = await self.fetch(oid, args)
        else:
            raise ActionError("PRIVACY_RESTRICTED_QUERY")
        self.s["evidence"][oid] = raw

        # Omit identity/address/card details from model observations; stored evidence remains server-side.
        def clean(value):
            if isinstance(value, list):
                return [clean(x) for x in value]
            if isinstance(value, dict):
                return {
                    k: clean(v)
                    for k, v in value.items()
                    if k
                    not in (
                        "phone",
                        "address",
                        "shipping_address",
                        "recipient_name",
                        "payer_name",
                        "card_last4",
                        "content",
                        "name",
                        "birth_year",
                    )
                }
            return value

        return clean(raw)

    def prepare(self, oid, args):
        if not self.s["member_id"] or not self.s["target_verified"]:
            raise ActionError("IDENTITY_TARGET_REQUIRED")
        request = (
            INPUTS[oid]
            .model_validate_json(json.dumps(args))
            .model_dump(mode="json", exclude_none=True)
        )
        target = request.get("order_no", request.get("body", {}).get("order_no"))
        if target and target != self.s["target"]:
            raise ActionError("WRONG_TARGET")
        if request.get("member_id", self.s["member_id"]) != self.s["member_id"]:
            raise ActionError("WRONG_MEMBER")
        if "shipment_id" in request and request["shipment_id"] not in {
            x["shipment_id"] for x in self.s["evidence"].get("API-11", [])
        }:
            raise ActionError("WRONG_SHIPMENT")
        if "approval_no" in request and request["approval_no"] not in self.s[
            "evidence"
        ].get("API-07", {}).get("payment_refs", []):
            raise ActionError("WRONG_PAYMENT")
        if not self.gate.knowledge.policies(self.s["tc_id"], oid):
            raise ActionError("POLICY_NOT_ACQUIRED")
        if "subscription_id" in request and request["subscription_id"] != self.s[
            "evidence"
        ].get("API-19", {}).get("subscription_id"):
            raise ActionError("WRONG_SUBSCRIPTION")
        if len(json.dumps(request, ensure_ascii=False)) > 300:
            raise ActionError("CONFIRMATION_SUMMARY_TOO_LONG")
        hash_ = digest(self.s["tc_id"], oid, request)
        self.s["pending"] = {"operation": oid, "request": request, "digest": hash_}
        self.s["confirmed_digest"] = None
        return {
            "confirmation_required": True,
            "prompt": f"{OPERATIONS[oid]['summary']} 요청 내용: {json.dumps(request, ensure_ascii=False)}. 맞으면 ‘확인 {hash_[:8]}’이라고 답해주세요. 아직 접수하지 않았습니다.",
        }

    async def execute(self, name, args):
        if name == "verify_identity":
            return await self.identity(args)
        oid = name.replace("_", "-")
        if oid not in OPERATIONS or oid == "resetMyActionData":
            raise ActionError("UNKNOWN_OR_FORBIDDEN_TOOL")
        if OPERATIONS[oid]["method"] == "GET":
            return await self.read(oid, args)
        return self.prepare(oid, args)
