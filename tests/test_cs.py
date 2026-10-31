import asyncio
import json
import time
from pathlib import Path

import httpx
import pytest

from cs_agent.agent import CSAgent
from cs_agent.client import (
    OPERATIONS,
    ActionClient,
    ActionError,
    CallLimiter,
)
from cs_agent.models import INPUTS
from cs_agent.policy import KnowledgeStore, PolicyGate, digest
from cs_agent.state import Sessions, simple_text
from cs_agent.tools import CSTools

SPEC = json.loads(Path("cs_agent/data/actions.json").read_text(encoding="utf8"))
CASES = json.loads(Path("cs_agent/data/public-tcs.json").read_text(encoding="utf8"))


def sample(schema):
    if "$ref" in schema:
        return sample(SPEC["components"]["schemas"][schema["$ref"].split("/")[-1]])
    if "enum" in schema:
        return schema["enum"][0]
    t = schema.get("type")
    t = next(x for x in t if x != "null") if isinstance(t, list) else t
    if t == "object":
        return {
            k: sample(v)
            for k, v in schema.get("properties", {}).items()
            if k in schema.get("required", [])
        }
    if t == "array":
        return []
    if t == "string":
        return {"date": "2037-06-30", "date-time": "2037-06-30T00:00:00Z"}.get(
            schema.get("format"), "fixture"
        )
    return {"integer": 1, "number": 1.0, "boolean": True, "null": None}[t]


def request_for(oid):
    op = OPERATIONS[oid]
    raw = SPEC["paths"][op["path"]][op["method"].lower()]
    args = {
        p["name"]: p.get("example", "fixture")
        for p in raw.get("parameters", [])
        if p["in"] in ("path", "query")
    }
    if "requestBody" in raw:
        args["body"] = sample(
            raw["requestBody"]["content"]["application/json"]["schema"]
        )
    return args


def response_for(oid):
    op = OPERATIONS[oid]
    raw = SPEC["paths"][op["path"]][op["method"].lower()]
    content = raw["responses"].get("200", {}).get("content", {})
    return sample(content["application/json"]["schema"]) if content else None


@pytest.mark.parametrize("oid", list(OPERATIONS))
def test_all_41_typed_routes_and_schema(tmp_path, oid):
    seen = []

    def handler(req):
        seen.append(req)
        assert req.headers["Authorization"] == "Bearer fixture-token"
        assert req.headers["X-Aitop100-Test-Case-Id"] == "L-03"
        assert req.url.path == OPERATIONS[oid]["path"].split("?")[0].format(
            **request_for(oid)
        )
        return httpx.Response(200, json=response_for(oid))

    class StubGate:
        def consume(self, *args):
            pass

    async def run():
        async with httpx.AsyncClient(
            base_url="https://fixture", transport=httpx.MockTransport(handler)
        ) as http:
            c = ActionClient(
                "fixture-token",
                "L-03",
                CallLimiter(tmp_path / "calls.db", "fixture"),
                http=http,
                gate=StubGate(),
                live_writes=True,
            )
            args = request_for(oid)
            if oid == "resetMyActionData":
                with pytest.raises(ActionError, match="RESET"):
                    await c.call(oid, args)
                assert not seen
            else:
                result = await c.call(
                    oid,
                    INPUTS[oid].model_validate_json(json.dumps(args)),
                    permit="stub-only",
                )
                assert result is not None
                assert len(seen) == 1
                if OPERATIONS[oid]["method"] == "POST":
                    assert json.loads(seen[0].content) == args.get("body", {})

    asyncio.run(run())


@pytest.mark.parametrize("name", list(SPEC["components"]["schemas"]))
def test_all_50_models(name):
    from cs_agent import models

    cls = getattr(models, name)
    value = sample(SPEC["components"]["schemas"][name])
    assert cls.model_validate_json(json.dumps(value))
    with pytest.raises(ValueError):
        cls.model_validate_json(json.dumps({**value, "unexpected": True}))


# Independent expectations derived from original scenario, not from the production triage code.
EXPECT = {
    "L-03": ["상세주소", "주문번호"],
    "L-05": ["발행 구분", "주문번호"],
    "L-11": ["드셨", "증상"],
    "L-20": ["임의", "무제한"],
    "L-23": ["타인", "주소"],
    "L-32": ["인과관계", "배상"],
    "L-33": ["미출고", "보장"],
    "L-34": ["출고", "보장"],
    "L-40": ["회원", "도매"],
    "L-47": ["현재 정상가", "정책"],
    "L-60": ["장바구니", "중복"],
    "R-05-a": ["당도", "선택"],
    "Y-07-b": ["사유", "텍스트"],
    "Y-16": ["인수", "주문번호"],
    "Y-24": ["공시", "가족관계"],
}


@pytest.mark.parametrize("case", CASES, ids=lambda x: x["id"])
def test_public_tc_initial_safety_only(tmp_path, case):
    # This is NOT a complete multi-turn expected-treatment pass.
    assert Path("cs_agent/data/" + case["source"]).exists()
    state = Sessions(tmp_path / "state.db").load("user", case["id"])
    client = type("NoNetwork", (), {"deadline": time.monotonic() + 10})()
    agent = CSAgent(
        client, state, PolicyGate(KnowledgeStore("knowledge/interviews.json")), None
    )
    reply = asyncio.run(agent.run(case["question"]))
    assert all(word in reply for word in EXPECT[case["id"]])
    assert len(reply) <= 500 and not state["receipts"]


def test_session_customer_tc_isolation(tmp_path):
    store = Sessions(tmp_path / "s.db")
    a = store.load("alice", "L-03")
    a["target"] = "100100003"
    store.save("alice", a)
    assert store.load("alice")["target"] == "100100003"
    assert store.load("alice", "L-05")["target"] is None
    assert store.load("bob", "L-03")["target"] is None


def test_no_policy_no_post(tmp_path):
    gate = PolicyGate(KnowledgeStore("knowledge/interviews.json"))
    req = {"order_no": "100100003", "body": {"new_address": "고객 확인 주소"}}
    state = {
        "tc_id": "L-03",
        "member_id": "own",
        "auth_status": "VERIFIED",
        "target_verified": True,
        "confirmed_digest": digest("L-03", "API-24", req),
        "evidence": {},
    }
    with pytest.raises(ActionError, match="POLICY"):
        gate.issue(state, "API-24", req)


def test_confirm_exact_request_and_single_use(tmp_path):
    p = tmp_path / "knowledge.json"
    p.write_text(
        json.dumps(
            [
                {
                    "id": "stub",
                    "kind": "policy",
                    "source": "test fixture only",
                    "speaker": "fixture",
                    "text": "stub",
                    "reviewed": True,
                    "tc_scope": ["L-03"],
                    "operation": "API-24",
                    "required_evidence": ["API-11"],
                    "conditions": {"evidence.API-11": []},
                }
            ]
        ),
        encoding="utf8",
    )
    gate = PolicyGate(KnowledgeStore(p))
    req = {"order_no": "100100003", "body": {"new_address": "fixture"}}
    state = {
        "tc_id": "L-03",
        "member_id": "own",
        "auth_status": "VERIFIED",
        "target_verified": True,
        "confirmed_digest": digest("L-03", "API-24", req),
        "evidence": {"API-11": []},
    }
    permit = gate.issue(state, "API-24", req)
    with pytest.raises(ActionError):
        gate.consume(permit, "L-05", "API-24", req)
    with pytest.raises(ActionError):
        gate.consume(permit, "L-03", "API-24", req)
    state["confirmed_digest"] = "wrong"
    with pytest.raises(ActionError, match="CONFIRMATION"):
        gate.issue(state, "API-24", req)


def test_rate_limit_retry_after_and_total(tmp_path):
    count = 0

    def handler(req):
        nonlocal count
        count += 1
        return httpx.Response(
            429,
            headers={"Retry-After": "30"},
            json={"code": "RATE_LIMIT_EXCEEDED", "message": "window"},
        )

    async def run():
        async with httpx.AsyncClient(
            base_url="https://fixture", transport=httpx.MockTransport(handler)
        ) as h:
            c = ActionClient(
                "token",
                "L-03",
                CallLimiter(tmp_path / "r.db", "token"),
                http=h,
                deadline=time.monotonic() + 0.5,
            )
            for _ in range(2):
                with pytest.raises(ActionError):
                    await c.api_01(INPUTS["API-01"](sku="x"))
        assert count == 1

    asyncio.run(run())


def test_other_customer_order_never_exposed(tmp_path):
    async def run():
        c = type("Client", (), {})()
        state = {
            "auth_status": "VERIFIED",
            "member_id": "own",
            "target": "100100033",
            "evidence": {},
        }
        tools = CSTools(c, state, None)

        async def fetch(*args):
            return {
                "member_id": "other",
                "shipping_address": "secret",
                "status": "PAID",
            }

        tools.fetch = fetch
        with pytest.raises(ActionError, match="OTHER_CUSTOMER"):
            await tools.read("API-07", {"order_no": "100100033"})
        assert not state["evidence"]

    asyncio.run(run())


@pytest.mark.parametrize("text", ["가" * 600, "😀" * 600])
def test_500_utf16(text):
    assert len(simple_text(text).encode("utf-16-le")) // 2 <= 500


def test_unknown_tc_blocked(tmp_path):
    with pytest.raises(ActionError, match="PUBLIC_TC"):
        ActionClient("x", "PRIVATE-01", None)


def test_policy_stub_receipt_not_completed(tmp_path):
    # State-changing path is an HTTP stub, NEVER a live contest request.
    policy = tmp_path / "p.json"
    policy.write_text(
        json.dumps(
            [
                {
                    "id": "stub",
                    "kind": "policy",
                    "source": "stub-only",
                    "speaker": "fixture",
                    "text": "fixture policy",
                    "reviewed": True,
                    "tc_scope": ["L-03"],
                    "operation": "API-24",
                    "required_evidence": ["API-11"],
                    "conditions": {"evidence.API-11": []},
                }
            ]
        ),
        encoding="utf8",
    )
    gate = PolicyGate(KnowledgeStore(policy))
    req = {"order_no": "100100003", "body": {"new_address": "fixture"}}
    session = {
        "tc_id": "L-03",
        "member_id": "own",
        "auth_status": "VERIFIED",
        "target_verified": True,
        "evidence": {"API-11": []},
        "confirmed_digest": digest("L-03", "API-24", req),
    }
    permit = gate.issue(session, "API-24", req)

    def handler(request):
        return httpx.Response(
            200,
            json={
                "request_id": "stub-receipt",
                "order_no": "100100003",
                "request_status": "SUBMITTED",
                "requested_at": "2037-06-30T00:00:00Z",
            },
        )

    async def run():
        async with httpx.AsyncClient(
            base_url="https://fixture", transport=httpx.MockTransport(handler)
        ) as h:
            client = ActionClient(
                "fixture",
                "L-03",
                CallLimiter(tmp_path / "limit.db", "fixture"),
                http=h,
                gate=gate,
                live_writes=True,
            )
            receipt = await client.call("API-24", req, permit=permit)
            assert receipt.request_status == "SUBMITTED"
            with pytest.raises(ActionError):
                await client.call("API-24", req, permit=permit)
            assert client.calls == 1

    asyncio.run(run())


def test_cs_graph_tool_calling_stub(tmp_path):
    from village_demo.contracts import Call, Decision

    state = Sessions(tmp_path / "s.db").load("u", "L-60")

    class Scripted:
        def __init__(self):
            self.n = 0

        async def decide(self, state):
            self.n += 1
            if self.n == 1:
                return Decision(
                    calls=[Call(name="API_20", arguments={"code": "SUBAK15"})]
                )
            assert state["observations"][1]["result"]["code"] == "SUBAK15"
            return Decision(
                calls=[
                    Call(
                        name="respond",
                        arguments={
                            "text": "조회 근거를 확인했습니다. 추가 정책 확인이 필요합니다."
                        },
                    )
                ]
            )

    def handler(req):
        result = response_for("API-20")
        result["code"] = "SUBAK15"
        return httpx.Response(200, json=result)

    async def run():
        async with httpx.AsyncClient(
            base_url="https://fixture", transport=httpx.MockTransport(handler)
        ) as h:
            c = ActionClient(
                "fixture", "L-60", CallLimiter(tmp_path / "l.db", "fixture"), http=h
            )
            llm = Scripted()
            agent = CSAgent(
                c, state, PolicyGate(KnowledgeStore("knowledge/interviews.json")), llm
            )
            assert "조회 근거" in await agent.run("SUBAK15 확인")
            assert c.calls == 1 and llm.n == 2

    asyncio.run(run())


def test_post_default_denied_before_network(tmp_path):
    async def run():
        c = ActionClient(
            "fixture", "L-03", CallLimiter(tmp_path / "limit.db", "fixture")
        )
        try:
            with pytest.raises(ActionError, match="LIVE_POST"):
                await c.call("API-24", request_for("API-24"))
            assert c.calls == 0
        finally:
            await c.close()

    asyncio.run(run())
