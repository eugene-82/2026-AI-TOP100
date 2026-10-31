"""Per-request state: no user/chat data retained or shared."""

import asyncio
import json
import logging
import os
import uuid

from .agent import Agent, Budget
from .config import configured_provider
from .llm import configured_llm


async def reply(text):
    llm = None
    try:
        budget = Budget(
            iterations=int(os.getenv("MAX_AGENT_ITERATIONS", "3")),
            llm_calls=int(os.getenv("MAX_LLM_CALLS", "4")),
            tool_calls=int(os.getenv("MAX_TOOL_CALLS", "5")),
            seconds=float(os.getenv("REQUEST_DEADLINE_SECONDS", "10")),
            tool_timeout=float(os.getenv("TOOL_TIMEOUT_SECONDS", "3")),
            model_timeout=float(os.getenv("MODEL_TIMEOUT_SECONDS", "5")),
            cost_usd=float(os.getenv("REQUEST_COST_USD", ".02")),
        )
        provider = configured_provider()
        if (
            os.getenv("APP_ENV") == "production"
            and os.getenv("LLM_PROVIDER", "mock") == "mock"
        ):
            raise ValueError("Production requires explicit LLM provider")
        llm = configured_llm(budget)
        state = await asyncio.wait_for(
            Agent(provider, llm, budget).run(text), budget.seconds + 0.1
        )
        meta = state["result"].execution_metadata
        logging.getLogger("agent.metrics").info(
            "%s",
            json.dumps(
                {
                    "request_id": uuid.uuid4().hex,
                    **{
                        k: meta[k]
                        for k in (
                            "iterations",
                            "llm_calls",
                            "tool_calls",
                            "tokens",
                            "cost_usd",
                            "elapsed_ms",
                            "status",
                        )
                    },
                    "reserved_usd": meta.get("reserved_usd", 0),
                },
                ensure_ascii=True,
            ),
        )
        return state["formatted"]
    except TimeoutError:
        return "요청 시간 예산을 초과했습니다. 확인되지 않은 결과는 제공하지 않습니다."
    except Exception:
        return "Agent 설정 또는 데이터 연결을 확인해 주세요. 검증된 결과가 없습니다."
    finally:
        if llm is not None:
            try:
                await asyncio.wait_for(llm.close(), 1)
            except Exception:
                pass
