"""Explicit opt-in small live probe: <=2 generation requests, shared $0.05 reservation."""

import asyncio
import json
import os

from .llm import SDKLLM, Ledger


async def main():
    ledger = Ledger(limit_calls=2, limit_usd=0.05)
    reports = []
    for provider in ("openai", "anthropic"):
        prefix = provider.upper()
        if not os.getenv(prefix + "_API_KEY") or not os.getenv(prefix + "_MODEL"):
            reports.append(
                {
                    "provider": provider,
                    "status": "BLOCKED",
                    "reason": "credentials/model missing",
                }
            )
            continue
        if os.getenv("LIVE_TEST_ENABLED") != "true":
            reports.append(
                {
                    "provider": provider,
                    "status": "BLOCKED",
                    "reason": "LIVE_TEST_ENABLED required",
                }
            )
            continue
        client = None
        try:
            llm = SDKLLM(
                provider,
                os.environ[prefix + "_MODEL"],
                os.environ[prefix + "_API_KEY"],
                ledger=ledger,
                input_price=float(os.environ[prefix + "_INPUT_USD_PER_M"]),
                output_price=float(os.environ[prefix + "_OUTPUT_USD_PER_M"]),
            )
            client = llm.client
            await asyncio.wait_for(client.models.retrieve(llm.model), 5)
            decision = await llm.decide(
                {"text": "교동마을의 관계자 목록을 조회해 줘", "villages": ["교동마을"]}
            )
            reports.append(
                {
                    "provider": provider,
                    "status": "VERIFIED",
                    "tool_calls": len(decision.calls),
                }
            )
        except Exception as exc:
            reports.append(
                {"provider": provider, "status": "BLOCKED", "error": type(exc).__name__}
            )
        finally:
            if client:
                await client.close()
    print(
        json.dumps(
            {
                "reports": reports,
                "events": ledger.events,
                "reserved_usd": ledger.reserved_usd,
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    asyncio.run(main())
