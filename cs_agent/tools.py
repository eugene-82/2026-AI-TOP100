import json
from dataclasses import asdict

from .client import OPERATIONS, ActionError
from .escalation import assess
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
                "name": "assess_escalation",
                "description": "Read-only candidate lane and approval route. Does not submit, authenticate, or approve. Escalation sources and personal-data minimization must be reviewed.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "category": {
                            "type": "string",
                            "enum": [
                                "claim",
                                "safety",
                                "dispute",
                                "legal",
                                "policy_change",
                                "price_change",
                                "authority_change",
                                "security",
                                "logistics",
                                "supply",
                                "ordinary",
                                "unknown",
                            ],
                        },
                        "policy_conclusive": {"type": "boolean"},
                        "amount": {"type": ["number", "null"]},
                        "special_exception": {"type": ["boolean", "null"]},
                    },
                    "required": ["category"],
                    "additionalProperties": False,
                },
            },
            {
                "name": "search_policy",
                "description": "Read official policy/fact references with original clauses, conditions, exceptions, citations and unresolved reviews. Does not authorize actions. Facts are dated, never current by default.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "query": {"type": "string", "minLength": 1, "maxLength": 300},
                        "limit": {"type": "integer", "minimum": 1, "maximum": 5},
                    },
                    "required": ["query"],
                    "additionalProperties": False,
                },
            },
            {
                "name": "get_policy_clause",
                "description": "Retrieve a complete official article by clause_id (e.g. sales:5, weather:1-2), including every paragraph, exceptions, source locator/hash and review flags.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "clause_id": {"type": "string", "minLength": 1, "maxLength": 80}
                    },
                    "required": ["clause_id"],
                    "additionalProperties": False,
                },
            },
            {
                "name": "verify_identity",
                "description": "Identity verification is unavailable until a trusted login-to-member binding is established.",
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
        # Sales regulation art. 12(3): knowledge of name/telephone is not authentication.
        self.s.update(
            auth_status="UNVERIFIED",
            member_id=None,
            target_verified=False,
            evidence={},
            pending=None,
            confirmed_digest=None,
        )
        return {
            "verified": False,
            "auth_status": "UNVERIFIED",
            "reason": "공식 로그인 계정과 조합원 연결 근거가 필요합니다.",
        }

    async def own_order(self, order):
        if (
            self.s.get("auth_status") != "VERIFIED"
            or not self.s.get("member_id")
            or order != self.s["target"]
        ):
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
        if self.s.get("auth_status") != "VERIFIED" or not self.s.get("member_id"):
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
        if (
            self.s.get("auth_status") != "VERIFIED"
            or not self.s.get("member_id")
            or not self.s.get("target_verified")
        ):
            raise ActionError("IDENTITY_TARGET_REQUIRED")
        if oid == "API-35":
            # No verified minimization, routing record, or authenticated approval integration exists.
            raise ActionError("ESCALATION_INTEGRATION_NOT_VERIFIED")
        if oid == "API-24":
            # Pickup scan and return/reship state have no trusted, bound verifier.
            raise ActionError("DELIVERY_STATUS_INTEGRATION_UNVERIFIED")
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
        if name == "assess_escalation":
            try:
                if not isinstance(args, dict) or set(args) - {
                    "category",
                    "policy_conclusive",
                    "amount",
                    "special_exception",
                }:
                    raise ValueError("Invalid arguments")
                if (
                    "policy_conclusive" in args
                    and type(args["policy_conclusive"]) is not bool
                ):
                    raise ValueError("Invalid policy flag")
                if (
                    "special_exception" in args
                    and args["special_exception"] is not None
                    and type(args["special_exception"]) is not bool
                ):
                    raise ValueError("Invalid exception flag")
                if isinstance(args.get("amount"), bool):
                    raise ValueError("Invalid amount")
                return asdict(assess(**args))
            except (TypeError, ValueError) as exc:
                raise ActionError("INVALID_ESCALATION_ASSESSMENT") from exc
        if name in ("search_policy", "get_policy_clause"):
            if not isinstance(args, dict):
                raise ActionError("INVALID_POLICY_QUERY")
            try:
                if name == "search_policy":
                    if set(args) - {"query", "limit"}:
                        raise ValueError("Unexpected policy argument")
                    return {
                        "references": self.gate.knowledge.official.search(
                            args["query"], args.get("limit", 3), self.s["tc_id"]
                        )
                    }
                if (
                    set(args) != {"clause_id"}
                    or not isinstance(args["clause_id"], str)
                    or not 1 <= len(args["clause_id"]) <= 80
                ):
                    raise ValueError("Invalid clause ID")
                record = self.gate.knowledge.official.get(args["clause_id"])
                if record is None:
                    raise ActionError("POLICY_CLAUSE_NOT_FOUND")
                return {"reference": record}
            except (KeyError, TypeError, ValueError) as exc:
                raise ActionError("INVALID_POLICY_QUERY") from exc
        if name == "verify_identity":
            return await self.identity(args)
        oid = name.replace("_", "-")
        if oid not in OPERATIONS or oid == "resetMyActionData":
            raise ActionError("UNKNOWN_OR_FORBIDDEN_TOOL")
        if OPERATIONS[oid]["method"] == "GET":
            return await self.read(oid, args)
        return self.prepare(oid, args)
