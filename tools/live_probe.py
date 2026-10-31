"""Minimal real-connection probe: 1 Anthropic call with Tool Calling + 2 public Action API GETs.

No POST, no reset, no member data. Reads .env.local; prints presence, never values.

    python tools/live_probe.py
"""

import asyncio
import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from claude_agent import envfile  # noqa: E402

envfile.load()

from claude_agent.guard import EvalActionClient, dump  # noqa: E402
from claude_agent.llm import AnthropicChat  # noqa: E402
from cs_agent.client import ActionError, CallLimiter  # noqa: E402

TOOL = {
    "name": "API_01",
    "description": "[API-01 조회] 상품 조회. 현재 판매가·판매상태 확인.",
    "parameters": {"type": "object", "properties": {"sku": {"type": "string"}}, "required": ["sku"], "additionalProperties": False},
}
GETS = [("L-47", "API-01", {"sku": "WTM-STD-8"}), ("L-60", "API-20", {"code": "SUBAK15"})]


async def probe_llm():
    model = os.getenv("CS_LLM_MODEL", "claude-opus-5-5")
    chat = AnthropicChat(model, timeout=30, effort=os.getenv("CS_LLM_EFFORT", "low") or None, max_tokens=1024)
    t0 = time.monotonic()
    try:
        turn = await chat.step(
            "너는 쇼핑몰 상담원이다. 상품 가격 질문에는 반드시 API_01 도구로 조회한다.",
            [TOOL],
            [{"role": "user", "content": "WTM-STD-8 상품 지금 가격 얼마예요?", "images": []}],
        )
    except Exception as exc:
        return {"ok": False, "error": str(exc)[:200], "ms": round((time.monotonic() - t0) * 1000)}
    finally:
        await chat.close()
    ms = round((time.monotonic() - t0) * 1000)
    called = [(c.name, c.args) for c in turn.calls]
    return {
        "ok": called == [("API_01", {"sku": "WTM-STD-8"})],
        "model": model, "ms": ms, "stop": turn.stop, "tool_calls": called,
        "usage": turn.usage, "cost_usd": envfile.cost_usd(model, turn.usage),
    }


async def probe_gets():
    token = os.environ["AITOP100_ACTION_TOKEN"]
    state = ROOT / ".state"
    state.mkdir(exist_ok=True)
    out = []
    for tc, oid, args in GETS:
        client = EvalActionClient(token, tc, CallLimiter(state / "calls.sqlite3", token), max_calls=1)
        t0 = time.monotonic()
        try:
            data = dump(await client.call(oid, args))
            out.append({"tc": tc, "api": oid, "ok": True, "ms": round((time.monotonic() - t0) * 1000), "fields": sorted(data)})
        except ActionError as exc:
            out.append({"tc": tc, "api": oid, "ok": False, "code": exc.code, "status": exc.status, "ms": round((time.monotonic() - t0) * 1000)})
        finally:
            await client.close()
    return out


async def main():
    print("env:", envfile.presence("ANTHROPIC_API_KEY", "AITOP100_ACTION_TOKEN"))
    rc = 0
    if os.getenv("ANTHROPIC_API_KEY") or os.getenv("ANTHROPIC_AUTH_TOKEN"):
        result = await probe_llm()
        print("LLM:", result)
        rc |= 0 if result["ok"] else 1
    else:
        print("LLM: BLOCKED (ANTHROPIC_API_KEY unset) — no call made")
        rc |= 2
    if os.getenv("AITOP100_ACTION_TOKEN"):
        for r in await probe_gets():
            print("GET:", r)
            rc |= 0 if r["ok"] else 1
    else:
        print("GET: BLOCKED (AITOP100_ACTION_TOKEN unset) — no call made")
        rc |= 2
    return rc


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
