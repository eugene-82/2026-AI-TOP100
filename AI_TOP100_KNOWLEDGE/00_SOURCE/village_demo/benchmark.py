import asyncio
import json
import statistics
import time
from pathlib import Path

from .agent import Agent, Budget
from .providers import MockProvider


class RepeatingMock:
    async def decide(self, state):
        return "get_inventory"


async def main():
    results = []
    for limit in (1, 2, 3, 5):
        agent = Agent(
            MockProvider(True),
            RepeatingMock(),
            Budget(iterations=limit, llm_calls=limit, tool_calls=limit),
        )
        times = []
        success = 0
        for _ in range(50):
            start = time.perf_counter()
            state = await agent.run("두 마을의 문제를 비교해 줘")
            times.append((time.perf_counter() - start) * 1000)
            success += bool(state["result"].findings) and state["iterations"] == limit
        times.sort()
        results.append(
            dict(
                iterations=limit,
                runs=50,
                mean_ms=statistics.mean(times),
                p50_ms=statistics.median(times),
                p95_ms=times[47],
                success_rate=success / 50,
                llm_calls=limit,
                tool_calls=limit,
                tokens=0,
                cost_usd=0,
                termination="iteration budget; partial grounded response",
            )
        )
    Path("BENCHMARK.json").write_text(json.dumps(results, indent=2), encoding="utf8")
    print(json.dumps(results, indent=2))


asyncio.run(main())
