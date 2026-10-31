"""Internal adapter contracts; not a competition API specification."""

import time
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from .providers import TARGETS, Evidence, validate_records


class Contract(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Empty(Contract):
    pass


class VillageInput(Contract):
    villages: list[Literal["교동마을", "갯마을"]] = Field(min_length=1, max_length=2)


class InterviewInput(VillageInput):
    person: str = Field(min_length=1, max_length=80)
    question: str = Field(min_length=1, max_length=1000)


class RecordsInput(VillageInput):
    evidence_ids: list[str] = Field(min_length=1, max_length=20)


class VillagesOutput(Contract):
    villages: list[str]


class TargetsOutput(Contract):
    targets: dict[str, list[str]]


class InterviewOutput(Contract):
    person: str
    question: str
    answers: list[dict[str, str]]


class InfoOutput(Contract):
    villages: dict[str, str]


class InventoryOutput(Contract):
    records: list[dict]


class DemandOutput(Contract):
    records: list[dict]


class ValidationOutput(Contract):
    valid: bool
    errors: list[str]


class AnalysisOutput(Contract):
    metrics: list[dict]
    uncertainties: list[str]


class ToolError(Contract):
    code: str
    retryable: bool = False


class ToolResult(Contract):
    tool: str
    evidence_id: str
    source: str = "internal"
    retrieved_at: str = ""
    elapsed_ms: float = 0
    mock: bool = False
    data: dict = Field(default_factory=dict)
    error: ToolError | None = None


class Call(Contract):
    name: str
    arguments: dict = Field(default_factory=dict)


class Decision(Contract):
    calls: list[Call] = Field(default_factory=list, max_length=5)


CONTRACTS = {
    "list_villages": (Empty, VillagesOutput),
    "list_interview_targets": (VillageInput, TargetsOutput),
    "interview_person": (InterviewInput, InterviewOutput),
    "get_village_info": (VillageInput, InfoOutput),
    "get_inventory": (VillageInput, InventoryOutput),
    "get_sales_or_orders": (VillageInput, DemandOutput),
    "validate_records": (RecordsInput, ValidationOutput),
    "analyze_business_problem": (RecordsInput, AnalysisOutput),
}


def schemas():
    return [
        {
            "name": name,
            "description": "Internal read-only adapter: " + name,
            "parameters": pair[0].model_json_schema(),
        }
        for name, pair in CONTRACTS.items()
    ]


class ContractTools:
    def __init__(self, provider):
        self.provider = provider
        self.evidence: dict[str, Evidence] = {}
        self.counter = 0

    async def execute(self, call: Call) -> ToolResult:
        started = time.perf_counter()
        self.counter += 1
        result = ToolResult(tool=call.name, evidence_id=f"e{self.counter}")
        try:
            input_model, output_model = CONTRACTS[call.name]
            args = input_model.model_validate(call.arguments)
            if call.name == "list_villages":
                data = {"villages": list(TARGETS)}
            elif call.name == "list_interview_targets":
                data = {"targets": {v: TARGETS[v] for v in args.villages}}
            elif call.name == "get_village_info":
                data = {
                    "villages": {
                        v: ("농산물 조합" if v == "교동마을" else "수산물 조합")
                        for v in args.villages
                    }
                }
            elif call.name in ("validate_records", "analyze_business_problem"):
                selected = [self.evidence[i] for i in args.evidence_ids]
                # References are server-owned, never model-supplied records.
                records = {
                    (r.village, r.item): r
                    for e in selected
                    for r in e.records
                    if r.village in args.villages
                }
                if any(e.errors for e in selected):
                    raise ValueError("invalid source")
                e = Evidence(
                    source="derived:" + ",".join(args.evidence_ids),
                    mock=any(e.mock for e in selected),
                    records=list(records.values()),
                )
                e = validate_records(e, args.villages)
                self.evidence[result.evidence_id] = e
                result.source, result.retrieved_at, result.mock = (
                    e.source,
                    e.retrieved_at,
                    e.mock,
                )
                if call.name == "validate_records":
                    data = {"valid": e.validation == "valid", "errors": e.errors}
                else:
                    if e.validation != "valid":
                        raise ValueError("unvalidated data")
                    data = {
                        "metrics": [
                            {
                                "village": r.village,
                                "item": r.item,
                                "unallocated_kg": max(0, r.stock - r.demand)
                                if r.demand_kind == "orders"
                                else None,
                                "stock_sales_ratio": r.stock / r.demand
                                if r.demand_kind == "sales" and r.demand
                                else None,
                            }
                            for r in e.records
                        ],
                        "uncertainties": [
                            "품질·물류 확인 필요",
                            "판매 집계기간 확인 전 속도 계산 금지",
                        ],
                    }
            else:
                if call.name == "interview_person" and any(
                    args.person not in TARGETS[v] for v in args.villages
                ):
                    raise ValueError("unknown stakeholder")
                e = validate_records(
                    await self.provider.fetch(args.villages), args.villages
                )
                if e.validation != "valid":
                    raise ValueError("invalid records")
                self.evidence[result.evidence_id] = e
                result.source, result.retrieved_at, result.mock = (
                    e.source,
                    e.retrieved_at,
                    e.mock,
                )
                if call.name == "interview_person":
                    data = {
                        "person": args.person,
                        "question": args.question,
                        "answers": [
                            i for i in e.interviews if i["person"] == args.person
                        ],
                    }
                elif call.name == "get_inventory":
                    data = {
                        "records": [
                            r.model_dump(
                                include={
                                    "village",
                                    "item",
                                    "stock",
                                    "unit",
                                    "age",
                                    "age_unit",
                                    "quality",
                                    "logistics",
                                }
                            )
                            for r in e.records
                        ]
                    }
                else:
                    data = {
                        "records": [
                            r.model_dump(
                                include={
                                    "village",
                                    "item",
                                    "demand",
                                    "demand_kind",
                                    "unit",
                                    "sales_period",
                                }
                            )
                            for r in e.records
                        ]
                    }
            result.data = output_model.model_validate(data).model_dump()
        except Exception as exc:
            result.error = ToolError(code=type(exc).__name__)
        result.elapsed_ms = (time.perf_counter() - started) * 1000
        return result
