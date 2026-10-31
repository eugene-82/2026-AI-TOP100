import asyncio
import time
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from cs_agent.agent import CSAgent
from cs_agent.case_guidance import GUIDANCE, guidance
from cs_agent.policy import KnowledgeStore, PolicyGate
from cs_agent.state import Sessions
from village_demo.contracts import Call, Decision


@pytest.mark.parametrize("tc", list(GUIDANCE))
def test_guidance_enters_decision_without_authorizing_calls(tmp_path, tc):
    store = KnowledgeStore("knowledge/interviews.json")
    case = guidance(tc, store.official)
    assert case["conditions"] and case["reads"] and case["actions"]
    assert case["prohibited"] and case["response"]
    assert all(
        p and p["citation"] and not p["executable_policy"] for p in case["policies"]
    )
    state = Sessions(tmp_path / "s.db").load("test", tc)

    class LLM:
        async def decide(self, observation):
            context = observation["observations"][0]["case_guidance"]
            assert context["conditions"] == case["conditions"]
            assert "API_07" not in {t["name"] for t in self.tool_definitions}
            return Decision(
                calls=[
                    Call(
                        name="respond",
                        arguments={
                            "text": "확인된 정책과 고객별 사실을 대조해야 합니다. 인증과 추가 확인이 필요합니다."
                        },
                    )
                ]
            )

    client = SimpleNamespace(deadline=time.monotonic() + 10, call=AsyncMock())
    response = asyncio.run(
        CSAgent(client, state, PolicyGate(store), LLM()).run(
            "관련 내용을 확인해 주세요"
        )
    )
    assert len(response.encode("utf-16-le")) // 2 <= 500
    assert "인증" in response and state["pending"] is None
    client.call.assert_not_awaited()
