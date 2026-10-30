import asyncio
import json
from types import SimpleNamespace as NS
from unittest.mock import AsyncMock

import httpx
import pytest

import main
from village_demo.agent import Agent, Budget
from village_demo.config import configured_provider
from village_demo.contracts import CONTRACTS, Call, ContractTools
from village_demo.llm import SDKLLM, Ledger, ResilientLLM
from village_demo.providers import MockProvider


@pytest.mark.parametrize("name", list(CONTRACTS))
def test_independent_contract(name):
    async def execute():
        tools = ContractTools(MockProvider(True))
        initial = await tools.execute(
            Call(name="get_inventory", arguments={"villages": ["교동마을"]})
        )
        args = {} if name == "list_villages" else {"villages": ["교동마을"]}
        if name == "interview_person":
            args.update(person="물류 담당자", question="운송 제약은?")
        if name in ("validate_records", "analyze_business_problem"):
            args["evidence_ids"] = [initial.evidence_id]
        result = await tools.execute(Call(name=name, arguments=args))
        assert result.error is None
        CONTRACTS[name][1].model_validate(result.data)
        if name == "interview_person":
            assert result.data["question"] == "운송 제약은?"
            assert all(a["person"] == "물류 담당자" for a in result.data["answers"])
        bad = await tools.execute(Call(name=name, arguments={"unexpected": True}))
        assert bad.error is not None

    asyncio.run(execute())


def test_stakeholder_and_multitool():
    s = asyncio.run(
        Agent(MockProvider(True)).run("교동마을 물류 담당자에게 인터뷰해 줘")
    )
    results = s["observations"]
    assert results[0]["data"]["person"] == "물류 담당자"
    assert {r["tool"] for r in results} >= {
        "interview_person",
        "get_inventory",
        "get_sales_or_orders",
        "analyze_business_problem",
    }
    assert "농가 담당자:" not in s["formatted"]


@pytest.mark.parametrize("provider", ["openai", "anthropic"])
def test_sdk_calling(provider):
    usage = NS(input_tokens=100, output_tokens=20)
    if provider == "openai":
        response = NS(
            output=[
                NS(
                    type="function_call",
                    name="get_inventory",
                    arguments=json.dumps({"villages": ["교동마을"]}),
                )
            ],
            usage=usage,
            status="completed",
        )
        method = AsyncMock(return_value=response)
        client = NS(responses=NS(create=method))
    else:
        response = NS(
            content=[
                NS(
                    type="tool_use",
                    name="get_inventory",
                    input={"villages": ["교동마을"]},
                )
            ],
            usage=usage,
            stop_reason="tool_use",
        )
        method = AsyncMock(return_value=response)
        client = NS(messages=NS(create=method))
    ledger = Ledger(limit_usd=1)
    llm = SDKLLM(
        provider,
        "configured-test-id",
        client=client,
        ledger=ledger,
        input_price=1,
        output_price=5,
    )
    decision = asyncio.run(llm.decide({"text": "재고", "villages": ["교동마을"]}))
    assert decision.calls[0].name == "get_inventory"
    assert ledger.calls == 1 and ledger.tokens == 120
    assert ledger.actual_usd == pytest.approx(0.0002)
    assert method.call_args.kwargs["tools"]


@pytest.mark.parametrize(
    "error,retry",
    [(TimeoutError(), True), (ConnectionError(), True), (ValueError(), False)],
)
def test_conditional_fallback(error, retry):
    ledger = Ledger()
    primary = NS(ledger=ledger, decide=AsyncMock(side_effect=error))
    fallback = NS(ledger=Ledger(), decide=AsyncMock(return_value="stop"))
    llm = ResilientLLM(primary, fallback)
    if retry:
        assert asyncio.run(llm.decide({})) == "stop"
    else:
        with pytest.raises(ValueError):
            asyncio.run(llm.decide({}))
    assert fallback.decide.await_count == int(retry)
    assert fallback.ledger is ledger


def test_ledger_limits():
    ledger = Ledger(limit_calls=1, limit_usd=0.001)
    with pytest.raises(RuntimeError):
        ledger.reserve(0.01)
    assert ledger.calls == 0
    ledger.reserve(0.001)
    with pytest.raises(RuntimeError):
        ledger.reserve(0)


def test_sdk_no_key_or_model():
    with pytest.raises(ValueError):
        SDKLLM("openai", "", input_price=1, output_price=5)


@pytest.mark.parametrize("mode", ["MOCK", "BAD"])
def test_production_modes(monkeypatch, mode):
    monkeypatch.setenv("DATA_MODE", mode)
    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.setenv("DEMO_MODE", "on")
    with pytest.raises((PermissionError, ValueError)):
        configured_provider()


def test_bad_json_and_user_isolation(monkeypatch):
    monkeypatch.setattr(main, "WEBHOOK_HEADER_NAME", "X-Bot-Secret")
    monkeypatch.setattr(main, "WEBHOOK_HEADER_VALUE", "test")
    monkeypatch.setenv("AGENT_ENABLED", "true")
    monkeypatch.setenv("DEMO_MODE", "on")
    monkeypatch.setenv("DATA_MODE", "MOCK")
    monkeypatch.setenv("LLM_PROVIDER", "mock")
    monkeypatch.setenv("APP_ENV", "development")
    callback = AsyncMock()
    monkeypatch.setattr(main, "send_callback", callback)
    main._seen_ids.clear()

    async def execute():
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=main.app),
            base_url="http://local",
            headers={"X-Bot-Secret": "test"},
        ) as client:
            for body in ["{", "[]", "null", '{"d":[]}']:
                assert (await client.post("/webhook", content=body)).status_code == 204
            for user, text in [("a", "교동마을 재고"), ("b", "갯마을 재고")]:
                payload = {
                    "op": 0,
                    "t": "MESSAGE_CREATE",
                    "d": {
                        "id": "same-id",
                        "botUserKey": user,
                        "callbackToken": user,
                        "content": text,
                    },
                }
                for _ in range(2):
                    assert (
                        await client.post("/webhook", json=payload)
                    ).status_code == 204
            await asyncio.gather(*list(main._tasks))

    asyncio.run(execute())
    assert callback.await_count == 2
    replies = {c.args[0]: c.args[1] for c in callback.await_args_list}
    assert "A농가" in replies["a"] and "고등어" not in replies["a"]
    assert "고등어" in replies["b"] and "A농가" not in replies["b"]


def test_service_timeout(monkeypatch):
    from village_demo import service

    monkeypatch.setenv("REQUEST_DEADLINE_SECONDS", ".001")
    monkeypatch.setenv("DATA_MODE", "MOCK")
    monkeypatch.setenv("DEMO_MODE", "on")

    async def slow(*args):
        await asyncio.sleep(1)

    monkeypatch.setattr(service.Agent, "run", slow)
    assert "시간 예산" in asyncio.run(service.reply("교동마을"))


def test_callback_wire_format(monkeypatch):
    post = AsyncMock(return_value=NS(status_code=200))
    client = AsyncMock()
    client.__aenter__.return_value = NS(post=post)
    monkeypatch.setattr(main.httpx, "AsyncClient", lambda **kw: client)
    asyncio.run(main.send_callback("fake", "x" * 4000))
    body = post.call_args.kwargs["json"]
    assert body["skillResponse"]["version"] == "2.0"
    assert len(body["skillResponse"]["template"]["outputs"]) == 3


def test_production_direct_mock_block(monkeypatch):
    monkeypatch.setenv("APP_ENV", "production")
    with pytest.raises(PermissionError):
        asyncio.run(MockProvider(True).fetch(["교동마을"]))


def test_invalid_sdk_output_still_accounts_tokens():
    response = NS(
        output=[NS(type="function_call", name="get_inventory", arguments="{")],
        usage=NS(input_tokens=10, output_tokens=2),
        status="completed",
    )
    ledger = Ledger(limit_usd=1)
    llm = SDKLLM(
        "openai",
        "test",
        client=NS(responses=NS(create=AsyncMock(return_value=response))),
        ledger=ledger,
        input_price=1,
        output_price=5,
    )
    with pytest.raises(ValueError):
        asyncio.run(llm.decide({"text": "x", "villages": []}))
    assert ledger.tokens == 12 and ledger.actual_usd > 0


def test_tool_timeout():
    class Slow:
        async def fetch(self, villages):
            await asyncio.sleep(1)

    state = asyncio.run(
        Agent(Slow(), budget=Budget(tool_timeout=0.01)).run("교동마을 재고")
    )
    assert "TimeoutError" in state["formatted"]
    assert not state["result"].findings


def test_service_missing_config(monkeypatch):
    from village_demo.service import reply

    monkeypatch.setenv("LLM_PROVIDER", "openai")
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.setenv("DATA_MODE", "API")
    assert "설정" in asyncio.run(reply("교동마을"))


def test_sdk_imports():
    from anthropic import AsyncAnthropic
    from openai import AsyncOpenAI

    assert AsyncOpenAI and AsyncAnthropic
