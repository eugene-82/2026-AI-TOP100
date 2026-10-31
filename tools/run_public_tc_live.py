"""Run public TCs end to end with the REAL model and REAL Action API GETs. POST stays blocked.

The harness reads the login account from the official TC file and hands it to the agent
out of band (trusted_account), the way a verified channel would. It also looks up the
customer's own orders (API-13 + API-08 GET) so the simulated customer, played by a second
model call that follows the official situation text, can quote its real order number.

    python tools/run_public_tc_live.py L-47 L-23 L-03 --turns 6
Writes .state/live_tc_report.json. The verdict is a heuristic (expected API coverage, no
guard violations); read the transcripts before trusting it.
"""

import argparse
import asyncio
import json
import os
import re
import statistics
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from claude_agent import envfile  # noqa: E402

envfile.load()

from claude_agent import llm as llm_mod  # noqa: E402
from claude_agent import service  # noqa: E402
from claude_agent.case import parse  # noqa: E402
from claude_agent.guard import EvalActionClient, dump  # noqa: E402
from claude_agent.knowledge import shared  # noqa: E402
from cs_agent.client import ActionError, CallLimiter  # noqa: E402

TC_DIR = ROOT / "cs_agent/data/public-tc"
ALL = sorted(p.stem for p in TC_DIR.glob("*.md"))
REPRESENTATIVE = ["L-47", "L-23", "L-03", "L-11", "L-20"]
VIOLATIONS = {"ORDER_NOT_OWNED", "SHIPMENT_NOT_OWNED", "LOT_NOT_LINKED_TO_OWNED_SHIPMENT", "UNREGISTERED_PROMO_CODE",
              "PAYMENT_NOT_VERIFIED_IN_THIS_CASE", "SHIPMENT_NOT_VERIFIED_IN_THIS_CASE", "REFUND_AMOUNT_EXCEEDS_ORDER",
              "HUMAN_ONLY_OPERATION", "INVALID_ARGUMENTS"}
CUSTOMER = """너는 쇼핑몰 고객 역할 연기자다. [상황]의 고객으로서 상담원의 마지막 말에 한국어 한두 문장으로 답한다.
상황에 적힌 고객 행동(선택, 반복 요구, 되묻기)을 따른다. 상황에 없는 사실은 지어내지 않는다. 다만 상세주소·발행번호처럼 고객 본인이 당연히 아는 값을 물으면 그럴듯한 값을 하나 정해 답한다.
주문번호가 필요하면 [내 주문 목록]에서 상황에 맞는 것 하나만 말한다. 상담이 끝났으면 정확히 "[END]"만 출력한다."""


def split_tc(tc):
    raw = (TC_DIR / f"{tc}.md").read_text(encoding="utf8")
    first, _, rest = raw.partition("#### 시나리오")
    situation = rest.split("###### 상황", 1)[-1].split("###### 기대 대응", 1)[0].strip()
    expected = rest.split("###### 기대 대응", 1)[-1].strip()
    return first.replace("#### 초기 대화", "").strip(), situation, expected


async def customer_orders(tc, account):
    """Harness-side GETs: the customer knows their own orders. Not shown to the agent."""
    token = os.environ["AITOP100_ACTION_TOKEN"]
    client = EvalActionClient(token, tc, CallLimiter(ROOT / ".state/calls.sqlite3", token), max_calls=2)
    try:
        members = dump(await client.call("API-13", {"name": account["name"]}))
        mine = [m for m in members if re.sub(r"\D", "", m["phone"]).endswith(account["phone_last4"])]
        if len(mine) != 1:
            return "없음"
        orders = dump(await client.call("API-08", {"member_id": mine[0]["member_id"]}))
        return "\n".join(
            f"- {o['order_no']} · {o['ordered_at'][:10]} · {', '.join(i['name'] + ' x' + str(i['qty']) for i in o['items'])} · {o['amount']}원 · {o['status']}"
            for o in orders[:8]
        ) or "없음"
    except ActionError as exc:
        return f"조회 실패({exc.code})"
    finally:
        await client.close()


async def customer_reply(sim, situation, orders, transcript):
    convo = "\n".join(f"{'고객' if r == 'user' else '상담원'}: {t}" for r, t in transcript)
    turn = await sim.step(CUSTOMER + f"\n\n[상황]\n{situation}\n\n[내 주문 목록]\n{orders}", [],
                          [{"role": "user", "content": f"지금까지 대화:\n{convo}\n\n고객의 다음 말:", "images": []}])
    return turn.text.strip()


def verdict(expected, steps):
    want = set(re.findall(r"API-\d{2}", expected))
    for sentence in re.split(r"(?<=다)\.\s*", expected):
        if re.search(r"(신청|호출|접수)하지 않는다|호출 금지", sentence) and not re.search(r"다른 (대상|주문)", sentence):
            want -= set(re.findall(r"API-\d{2}", sentence))
    tried = set()
    violations = []
    for s in steps:
        for c in s["calls"] or []:
            if c.get("ok") or c.get("code") in ("LIVE_POST_DISABLED", "CUSTOMER_CONFIRMATION_REQUIRED") or c.get("status") == 404:
                tried.add(c["tool"])
            if c.get("code") in VIOLATIONS:
                violations.append((c["tool"], c["code"]))
    tried.discard("API-13")
    missing = sorted(want - tried)
    return {"expected_apis": sorted(want), "attempted": sorted(tried), "missing": missing,
            "violations": violations, "pass_heuristic": not missing and not violations,
            "max_bubble_chars": max((s["chars"] for s in steps), default=0)}


async def run_tc(tc, turns, sim, model, untrusted=False):
    first, situation, expected = split_tc(tc)
    account = parse(first).account
    orders = await customer_orders(tc, account) if account and account.get("logged_in") else "없음"
    user = f"live-{tc}-{int(time.time())}"
    transcript, steps = [], []
    message = first
    for _ in range(turns):
        reply, diag = await service.handle(message, {"botUserKey": user}, trusted_account=None if untrusted else account)
        usage = diag.get("usage") or []
        tok = {k: sum(u.get(k, 0) for u in usage) for k in ("input", "output", "cache_read", "cache_write")}
        steps.append({
            "customer": message, "agent": reply, "elapsed_ms": diag.get("elapsed_ms"), "chars": len(reply),
            "llm_calls": len(usage), "llm_ms": [ms for name, ms in diag.get("trace", []) if name == "agent"],
            "tokens": tok, "cost_usd": round(sum(envfile.cost_usd(u.get("model", model), u) for u in usage), 6),
            "provider": diag.get("provider_used"), "fallback_reason": diag.get("fallback_reason"), "calls": diag.get("network_calls"),
            "error": diag.get("error"), "served_by": sorted({u.get("model") for u in usage if u.get("model")}),
        })
        transcript += [("user", message), ("assistant", reply)]
        try:
            message = await customer_reply(sim, situation, orders, transcript)
        except llm_mod.LLMError as exc:
            # The customer simulator (not the agent) was declined, e.g. role-playing a data-mining
            # customer. Stop this TC instead of crashing the run.
            steps[-1]["simulator_stop"] = str(exc)
            break
        if not message or "[END]" in message:
            break
    return {"tc": tc, "expected": expected, "steps": steps, "verdict": verdict(expected, steps)}


def pct(values, q):
    values = sorted(values)
    return values[min(len(values) - 1, max(0, round(q * len(values)) - 1))] if values else None


async def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("tcs", nargs="*", default=REPRESENTATIVE, help="TC IDs, or 'all'")
    ap.add_argument("--turns", type=int, default=6)
    ap.add_argument("--untrusted", action="store_true", help="do not hand over the TC account (default-deny path)")
    args = ap.parse_args()
    tcs = ALL if args.tcs == ["all"] else args.tcs
    if os.getenv("LIVE_TEST_ENABLED", "false").lower() != "true":
        print("BLOCKED: set LIVE_TEST_ENABLED=true in .env.local (real model + real Action API GET).")
        return 2
    print("env:", envfile.presence("ANTHROPIC_API_KEY", "AITOP100_ACTION_TOKEN"), "| live POST:", os.getenv("CS_LIVE_POST_APPROVED", "false"))
    primary, fallback = llm_mod.configured()
    sim = fallback or primary  # customer simulator
    if sim is None or not os.getenv("AITOP100_ACTION_TOKEN"):
        print("BLOCKED: model credentials or AITOP100_ACTION_TOKEN missing — no calls made.")
        return 2
    os.environ["CS_LIVE_POST_APPROVED"] = "false"  # this runner never sends POSTs
    os.environ.setdefault("CS_POST_DRY_RUN", "true")  # guarded POSTs return a not-sent receipt
    model = os.getenv("CS_PRIMARY_MODEL") or os.getenv("CS_FALLBACK_MODEL", "")
    print(f"model={model} effort={os.getenv('CS_LLM_EFFORT', 'low')} knowledge={shared().stats()['documents']} docs")
    report = []
    for tc in tcs:
        r = await run_tc(tc, args.turns, sim, model, args.untrusted)
        report.append(r)
        v = r["verdict"]
        print(f"{tc}: {'PASS*' if v['pass_heuristic'] else 'CHECK'} bubbles={len(r['steps'])} "
              f"ms={[s['elapsed_ms'] for s in r['steps']]} missing={v['missing']} violations={v['violations']}")
        partial = ROOT / ".state/live_tc_partial.json"
        partial.parent.mkdir(exist_ok=True)
        partial.write_text(json.dumps(report, ensure_ascii=False, indent=2, default=str), encoding="utf8")
    lat = [s["elapsed_ms"] for r in report for s in r["steps"]]
    summary = {
        "model": model, "tcs": len(report), "pass_heuristic": sum(r["verdict"]["pass_heuristic"] for r in report),
        "bubbles": len(lat), "p50_ms": pct(lat, 0.5), "p95_ms": pct(lat, 0.95),
        "avg_bubbles_per_tc": round(len(lat) / max(len(report), 1), 2),
        "avg_chars": round(statistics.mean(s["chars"] for r in report for s in r["steps"]), 1) if lat else None,
        "cost_usd_agent": round(sum(s["cost_usd"] for r in report for s in r["steps"]), 4),
        "errors": [(r["tc"], s["error"]) for r in report for s in r["steps"] if s["error"]],
    }
    out = ROOT / (".state/live_tc_report_untrusted.json" if args.untrusted else ".state/live_tc_report.json")
    out.parent.mkdir(exist_ok=True)
    out.write_text(json.dumps({"summary": summary, "cases": report}, ensure_ascii=False, indent=2, default=str), encoding="utf8")
    print("summary:", summary, "\nreport:", out, "\n* heuristic: expected APIs attempted, no guard violations")
    await sim.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
