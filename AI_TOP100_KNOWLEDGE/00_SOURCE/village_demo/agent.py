from __future__ import annotations

import asyncio
import time
from typing import TypedDict

from langgraph.graph import END, START, StateGraph
from pydantic import BaseModel, ConfigDict, Field

from .contracts import Call, ContractTools, Decision
from .providers import TARGETS, Evidence, MockProvider, validate_records


class Budget(BaseModel):
    model_config = ConfigDict(allow_inf_nan=False)
    iterations: int = Field(default=3, ge=0, le=50)
    llm_calls: int = Field(default=4, ge=0)
    tool_calls: int = Field(default=5, ge=0)
    seconds: float = Field(default=10, ge=0)
    tool_timeout: float = Field(default=3, gt=0)
    model_timeout: float = Field(default=5, gt=0)
    cost_usd: float = Field(default=0.02, ge=0)


class Result(BaseModel):
    village: str
    problem: str
    findings: list[str]
    evidence: list[Evidence]
    recommended_actions: list[str]
    uncertainties: list[str]
    data_quality: str
    execution_metadata: dict


class State(TypedDict, total=False):
    text: str
    villages: list[str]
    intent: str
    started: float
    iterations: int
    llm_calls: int
    tool_calls: int
    pending: str | Decision
    observations: list[dict]
    evidence: list[Evidence]
    errors: list[str]
    result: Result
    formatted: str


class MockLLM:
    """Deterministic decision double; no network, tokens or fabricated observations."""

    async def decide(self, state):
        villages = state["villages"]
        observations = state.get("observations", [])
        if not observations:
            calls = []
            for v in villages:
                person = next((p for p in TARGETS[v] if p in state["text"]), "조합장")
                calls.append(
                    Call(
                        name="interview_person",
                        arguments={
                            "villages": [v],
                            "person": person,
                            "question": state["text"][:1000],
                        },
                    )
                )
            calls.append(Call(name="get_inventory", arguments={"villages": villages}))
            calls.append(
                Call(name="get_sales_or_orders", arguments={"villages": villages})
            )
            return Decision(calls=calls)
        ids = [
            o["evidence_id"]
            for o in observations
            if not o["error"] and o["tool"] == "get_inventory"
        ]
        if (
            not any(o["tool"] == "analyze_business_problem" for o in observations)
            and ids
        ):
            return Decision(
                calls=[
                    Call(name=n, arguments={"villages": villages, "evidence_ids": ids})
                    for n in ("analyze_business_problem",)
                ]
            )
        return Decision()


TOOLS = (
    "list_villages",
    "list_interview_targets",
    "interview_person",
    "get_village_info",
    "get_inventory",
    "get_sales_or_orders",
    "validate_records",
    "analyze_business_problem",
)


class ToolExecutor:
    def __init__(self, provider):
        self.provider = provider

    async def execute(self, name, villages):
        # Each retrieval includes joined stock/demand and independently labelled interviews.
        if name not in TOOLS:
            raise ValueError("Unknown tool")
        if name == "list_villages":
            return list(TARGETS)
        if name == "list_interview_targets":
            return {v: TARGETS[v] for v in villages}
        e = await self.provider.fetch(villages)
        if name in ("validate_records", "analyze_business_problem"):
            e = validate_records(e, villages)
        return e


class Agent:
    def __init__(self, provider=None, llm=None, budget=None):
        self.provider = provider if provider is not None else MockProvider()
        self.llm = llm or MockLLM()
        self.budget = budget or Budget()
        self.tools = ToolExecutor(self.provider)
        self.contract_tools = ContractTools(self.provider)
        g = StateGraph(State)
        for name, node in [
            ("intent_router", self.route),
            ("agent_decision", self.decide),
            ("tool_executor", self.execute),
            ("evidence_validator", self.validate),
            ("structured_finalizer", self.finalize),
            ("kakao_formatter", self.format),
        ]:
            g.add_node(name, node)
        g.add_edge(START, "intent_router")
        g.add_conditional_edges(
            "intent_router",
            lambda s: (
                "agent_decision"
                if s["villages"] and s["intent"] != "unknowns"
                else "structured_finalizer"
            ),
        )
        g.add_conditional_edges(
            "agent_decision",
            lambda s: (
                "structured_finalizer" if s["pending"] == "stop" else "tool_executor"
            ),
        )
        g.add_edge("tool_executor", "evidence_validator")
        g.add_conditional_edges(
            "evidence_validator",
            lambda s: "structured_finalizer" if s["errors"] else "agent_decision",
        )
        g.add_edge("structured_finalizer", "kakao_formatter")
        g.add_edge("kakao_formatter", END)
        self.graph = g.compile()

    def remaining(self, s):
        return max(0, self.budget.seconds - (time.perf_counter() - s["started"]))

    def route(self, s):
        text = s["text"]
        villages = (
            list(TARGETS) if "두 마을" in text else [v for v in TARGETS if v in text]
        )
        intent = (
            "unknowns"
            if "확인되지" in text
            else "interview"
            if "인터뷰" in text
            else "analysis"
        )
        return {"villages": villages, "intent": intent}

    async def decide(self, s):
        if (
            not self.remaining(s)
            or s["iterations"] >= self.budget.iterations
            or s["llm_calls"] >= self.budget.llm_calls
        ):
            return {
                "pending": "stop",
                "errors": s["errors"] + ["실행 예산 한도: 확보한 근거만 사용"],
            }
        updates = {"iterations": s["iterations"] + 1, "llm_calls": s["llm_calls"] + 1}
        try:
            pending = await asyncio.wait_for(
                self.llm.decide(s),
                (
                    self.remaining(s)
                    if hasattr(self.llm, "ledger")
                    else min(self.remaining(s), self.budget.model_timeout)
                ),
            )
            if isinstance(pending, Decision):
                if not pending.calls:
                    pending = "stop"
            elif pending != "stop" and pending not in TOOLS:
                raise ValueError("invalid structured decision")
            if (
                not isinstance(pending, Decision)
                and pending != "stop"
                and pending not in TOOLS
            ):
                raise ValueError("invalid structured decision")
            updates["pending"] = pending
        except Exception as exc:
            updates.update(
                pending="stop", errors=s["errors"] + ["LLM 오류: " + type(exc).__name__]
            )
        return updates

    async def execute(self, s):
        if isinstance(s["pending"], Decision):
            observations = list(s.get("observations", []))
            errors, count = list(s["errors"]), s["tool_calls"]
            evidence = list(s["evidence"])
            for call in s["pending"].calls:
                if count >= self.budget.tool_calls or not self.remaining(s):
                    errors.append("Tool 예산 초과")
                    break
                count += 1
                try:
                    result = await asyncio.wait_for(
                        self.contract_tools.execute(call),
                        min(self.remaining(s), self.budget.tool_timeout),
                    )
                    observations.append(result.model_dump())
                    if result.error:
                        errors.append("Tool 오류: " + result.error.code)
                    elif call.name == "get_inventory":
                        evidence.append(
                            self.contract_tools.evidence[result.evidence_id]
                        )
                except Exception as exc:
                    errors.append("Tool 오류: " + type(exc).__name__)
            return {
                "observations": observations,
                "errors": errors,
                "tool_calls": count,
                "evidence": evidence,
            }
        if s["tool_calls"] >= self.budget.tool_calls or not self.remaining(s):
            return {"errors": s["errors"] + ["Tool 예산 초과"]}
        try:
            e = await asyncio.wait_for(
                self.tools.execute(s["pending"], s["villages"]),
                min(self.remaining(s), self.budget.tool_timeout),
            )
            if not isinstance(e, Evidence):
                raise ValueError("Decision requires evidence-returning tool")
            return {"evidence": s["evidence"] + [e], "tool_calls": s["tool_calls"] + 1}
        except Exception as exc:
            return {
                "tool_calls": s["tool_calls"] + 1,
                "errors": s["errors"] + ["Tool 오류: " + type(exc).__name__],
            }

    def validate(self, s):
        evidence = [validate_records(e, s["villages"]) for e in s["evidence"]]
        return {
            "evidence": evidence,
            "errors": s["errors"] + [error for e in evidence for error in e.errors],
        }

    def finalize(self, s):
        findings, actions = [], []
        uncertainties = [
            "품질 검사 결과와 물류 처리 가능량 미확인. 보관기간만으로 안전·폐기·판매 가능 여부를 판단하지 않습니다."
        ]
        valid = [e for e in s["evidence"] if e.validation == "valid"]
        for e in valid:
            records = sorted(e.records, key=lambda r: (r.village, -r.age))
            for r in records:
                ref = f"[{e.source}/{r.village}/{r.item}]"
                if r.demand_kind == "orders":
                    findings.append(
                        f"{ref} 재고 {r.stock:g}kg, 주문 {r.demand:g}kg, 미주문 {max(0, r.stock - r.demand):g}kg, 보관 {r.age:g}일"
                    )
                    if r.demand > r.stock:
                        uncertainties.append(
                            f"{r.item}: 주문 초과분 {r.demand - r.stock:g}kg 확인 필요"
                        )
                else:
                    ratio = (
                        f"{r.stock / r.demand:.2f}" if r.demand else "계산 불가(판매 0)"
                    )
                    findings.append(
                        f"{ref} 재고 {r.stock:g}kg, 최근 판매 {r.demand:g}kg, 재고/판매 {ratio}, 보관 {r.age:g}시간"
                    )
                    if not r.sales_period:
                        uncertainties.append(
                            f"{r.item}: 판매 집계기간 미확인. 판매 속도·소진일 산출 불가"
                        )
            if s["intent"] == "interview":
                selected = [
                    a
                    for o in s.get("observations", [])
                    if o["tool"] == "interview_person"
                    for a in o["data"].get("answers", [])
                ]
                findings.extend(
                    f"[{e.source}] {i['village']} {i['person']}: {i['statement']}"
                    for i in (selected or e.interviews)
                )
                if not e.interviews:
                    uncertainties.append("관계자 인터뷰 자료 없음")
            if any(r.village == "교동마을" for r in records):
                names = ", ".join(r.item for r in records if r.village == "교동마을")
                actions.append(
                    f"보관기간 기준 확인 순서: {names}. 실제 출하는 품질 검사·주문 납기·물류 여력 확인 후 결정"
                )
            if any(r.village == "갯마을" for r in records):
                actions.append(
                    "품질 검사와 판매 집계기간 확인 후 판매 적합 품목의 조건부 할인 및 다음 입고량 조정 검토"
                )
        if not s["villages"] and s["intent"] != "unknowns":
            findings.append(
                "안녕하세요. 교동마을 또는 갯마을의 재고·인터뷰·문제 비교를 요청해 주세요."
            )
        if not valid and s["villages"]:
            uncertainties.append("검증된 조회 근거 없음: 수치나 우선순위 결론 보류")
        uncertainties.extend(s["errors"])
        meta = {k: s[k] for k in ("iterations", "llm_calls", "tool_calls")}
        meta.update(
            elapsed_ms=(time.perf_counter() - s["started"]) * 1000,
            tokens=0,
            cost_usd=0,
            llm="mock",
            status="limited" if s["errors"] else "complete",
        )
        ledger = getattr(self.llm, "ledger", None)
        if ledger:
            meta.update(
                llm_calls=ledger.calls,
                tokens=ledger.tokens,
                cost_usd=ledger.actual_usd,
                reserved_usd=ledger.reserved_usd,
                llm="sdk",
                llm_events=ledger.events,
            )
        meta["tool_results"] = s.get("observations", [])
        return {
            "result": Result(
                village=", ".join(s["villages"]),
                problem=s["text"],
                findings=findings,
                evidence=s["evidence"],
                recommended_actions=actions,
                uncertainties=list(dict.fromkeys(uncertainties)),
                data_quality="valid" if valid else "unverified",
                execution_metadata=meta,
            )
        }

    def format(self, s):
        r = s["result"]
        # Warning first so transport truncation cannot hide it. No LLM call.
        label = "[MOCK 데모]" if any(e.mock for e in r.evidence) else "[조회 결과]"
        text = "\n".join([label] + r.uncertainties + r.findings + r.recommended_actions)
        return {
            "formatted": text
            if len(text) <= 2900
            else text[:2850] + "\n[일부 생략: 구조화 결과 참조]"
        }

    async def run(self, text):
        return await self.graph.ainvoke(
            State(
                text=text,
                started=time.perf_counter(),
                iterations=0,
                llm_calls=0,
                tool_calls=0,
                evidence=[],
                errors=[],
                observations=[],
            ),
            config={"recursion_limit": self.budget.iterations * 3 + 10},
        )
