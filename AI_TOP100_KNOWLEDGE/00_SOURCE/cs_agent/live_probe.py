"""Read-only action probe + one bounded model probe. No Kakao messages/POST/reset."""

import asyncio
import json
import os
from pathlib import Path

from village_demo.agent import Budget
from village_demo.llm import configured_llm

from .agent import SYSTEM
from .client import ActionClient, CallLimiter
from .models import API20Input
from .tools import tool_schemas


async def main():
    report = {
        "action_get": "BLOCKED: missing token",
        "llm_tool_calling": "BLOCKED: missing credentials/model",
        "kakao": "BLOCKED: real inbound callback required",
        "post_requests": 0,
        "reset_requests": 0,
    }
    token = os.getenv("AITOP100_ACTION_TOKEN")
    if token:
        directory = Path(os.getenv("CS_STATE_DIR", ".state"))
        directory.mkdir(exist_ok=True, parents=True)
        client = ActionClient(
            token, "L-60", CallLimiter(directory / "calls.sqlite3", token), max_calls=1
        )
        try:
            await client.api_20(API20Input(code="SUBAK15"))
            report["action_get"] = "VERIFIED: 1 GET, L-60"
        except Exception as exc:
            report["action_get"] = "FAILED: " + type(exc).__name__
        finally:
            await client.close()
    if os.getenv("LLM_PROVIDER", "mock") in ("openai", "anthropic"):
        llm = None
        try:
            llm = configured_llm(Budget(llm_calls=1, cost_usd=0.05, seconds=10))
            for p in (llm.primary, llm.fallback):
                if p:
                    p.tool_definitions = [
                        x for x in tool_schemas() if x["name"] == "API_20"
                    ]
                    p.system_prompt = (
                        SYSTEM + " Call API_20 with code SUBAK15; no other action."
                    )
            result = await asyncio.wait_for(
                llm.decide({"text": "SUBAK15 프로모션 조회", "villages": []}), 10
            )
            report["llm_tool_calling"] = (
                "VERIFIED"
                if any(c.name == "API_20" for c in result.calls)
                else "FAILED: no expected tool call"
            )
            report["llm_usage"] = llm.ledger.events
        except Exception as exc:
            report["llm_tool_calling"] = "BLOCKED/FAILED: " + type(exc).__name__
        finally:
            if llm:
                await llm.close()
    print(json.dumps(report, ensure_ascii=True, indent=2))


if __name__ == "__main__":
    asyncio.run(main())
