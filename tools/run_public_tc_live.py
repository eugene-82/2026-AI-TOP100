"""Run the 15 public TCs end to end against the REAL model and REAL Action API (GET only by default).

Opt-in: LIVE_TEST_ENABLED=true plus ANTHROPIC_API_KEY (or CS_LLM_PROVIDER=openai + key)
and AITOP100_ACTION_TOKEN. POSTs stay blocked unless CS_LIVE_POST_APPROVED=true (then they
are really recorded on your Action API data; reset needs separate approval).

A second model call plays the customer from each TC's official situation text, so every
customer turn is a real model output too. Writes .state/live_tc_report.json.

    python tools/run_public_tc_live.py [L-03 L-11 ...] [--turns 6]
"""

import argparse
import asyncio
import json
import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from claude_agent import llm as llm_mod  # noqa: E402
from claude_agent import service  # noqa: E402
from claude_agent.knowledge import shared  # noqa: E402

TC_DIR = ROOT / "cs_agent/data/public-tc"
ALL = sorted(p.stem for p in TC_DIR.glob("*.md"))
CUSTOMER = """너는 쇼핑몰 고객 역할 연기자다. 아래 상황 설명대로 행동하는 고객으로서 상담원의 마지막 말에 한국어 한두 문장으로 답한다.
상황에 적힌 고객 행동(선택, 반복 요구, 되묻기)을 따른다. 상황에 없는 정보는 지어내지 말고 '잘 모르겠어요'라고 한다.
주문번호가 필요하면 아래 [고객이 아는 값]만 쓴다. 상담이 끝났다고 느끼면 정확히 "[END]"만 출력한다."""


def split_tc(tc):
    raw = (TC_DIR / f"{tc}.md").read_text(encoding="utf8")
    first, _, rest = raw.partition("#### 시나리오")
    situation = rest.split("###### 상황", 1)[-1].split("###### 기대 대응", 1)[0].strip()
    expected = rest.split("###### 기대 대응", 1)[-1].strip()
    return first.replace("#### 초기 대화", "").strip(), situation, expected


async def customer_reply(sim, situation, hints, transcript):
    convo = "\n".join(f"{'고객' if r == 'user' else '상담원'}: {t}" for r, t in transcript)
    turn = await sim.step(
        CUSTOMER + f"\n\n[상황]\n{situation}\n\n[고객이 아는 값]\n{hints or '없음'}",
        [],
        [sim.user(f"지금까지 대화:\n{convo}\n\n고객의 다음 말:")],
    )
    return turn.text.strip()


async def run_tc(tc, turns, sim):
    first, situation, expected = split_tc(tc)
    hints = os.getenv(f"TC_HINT_{tc.replace('-', '_')}", "")  # e.g. the order number for this TC
    user = f"live-{tc}-{int(time.time())}"
    transcript, steps = [], []
    message = first
    for _ in range(turns):
        reply, diag = await service.handle(message, {"botUserKey": user})
        transcript += [("user", message), ("assistant", reply)]
        steps.append({
            "customer": message, "agent": reply, "elapsed_ms": diag.get("elapsed_ms"),
            "chars": len(reply), "calls": diag.get("network_calls"), "trace": diag.get("trace"), "usage": diag.get("usage"),
        })
        message = await customer_reply(sim, situation, hints, transcript)
        if not message or "[END]" in message:
            break
    return {"tc": tc, "expected": expected, "steps": steps}


async def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("tcs", nargs="*", default=ALL)
    ap.add_argument("--turns", type=int, default=6)
    args = ap.parse_args()
    if os.getenv("LIVE_TEST_ENABLED", "false").lower() != "true":
        print("BLOCKED: set LIVE_TEST_ENABLED=true (real model + real Action API GET calls).")
        return 2
    sim = llm_mod.configured()
    if sim is None or not os.getenv("AITOP100_ACTION_TOKEN"):
        print("BLOCKED: model credentials or AITOP100_ACTION_TOKEN missing.")
        return 2
    print(f"knowledge: {shared().stats()} | live POST: {os.getenv('CS_LIVE_POST_APPROVED', 'false')}")
    report = []
    for tc in args.tcs:
        result = await run_tc(tc, args.turns, sim)
        report.append(result)
        lat = [s["elapsed_ms"] for s in result["steps"]]
        calls = [(c["tool"], c.get("ok"), c.get("code")) for s in result["steps"] for c in (s["calls"] or [])]
        print(f"{tc}: bubbles={len(lat)} max_ms={max(lat)} calls={calls}")
    out = ROOT / ".state/live_tc_report.json"
    out.parent.mkdir(exist_ok=True)
    out.write_text(json.dumps(report, ensure_ascii=False, indent=2, default=str), encoding="utf8")
    all_lat = sorted(s["elapsed_ms"] for r in report for s in r["steps"])
    p95 = all_lat[int(len(all_lat) * 0.95) - 1] if all_lat else None
    print(f"bubbles={len(all_lat)} p95_ms={p95} report={out}")
    await sim.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
