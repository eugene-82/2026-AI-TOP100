"""Webhook-facing entry point: reply(text, kakao_payload) -> SimpleText string."""

import asyncio
import logging
import os
import time
from pathlib import Path

from cs_agent.client import CallLimiter

from . import case as case_mod
from . import llm as llm_mod
from .graph import CSGraph
from .guard import EvalActionClient, ToolGuard
from .knowledge import shared
from .output import to_simple_text
from .store import CaseStore, new_case

log = logging.getLogger("claude_agent")
ROOT = Path(__file__).resolve().parents[1]
_locks: dict[str, asyncio.Lock] = {}
_store = None

NO_CASE = "안녕하세요, 교동마을 산지직송입니다. 문의하실 내용을 말씀해 주세요."


def store():
    global _store
    if _store is None:
        state_dir = Path(os.getenv("CS_STATE_DIR", str(ROOT / ".state")))
        state_dir.mkdir(parents=True, exist_ok=True)
        _store = CaseStore(state_dir / "claude_cases.sqlite3")
    return _store


def _deadline_seconds():
    value = float(os.getenv("CS_DEADLINE_SECONDS", "40"))
    return min(max(value, 5.0), 55.0)  # judging stops waiting at 60 s


async def transcribe(url):
    """Optional speech-to-text for audio attachments (CS_TRANSCRIBE=openai)."""
    if os.getenv("CS_TRANSCRIBE", "").lower() != "openai" or not os.getenv("OPENAI_API_KEY"):
        return None
    try:
        import httpx
        from openai import AsyncOpenAI

        async with httpx.AsyncClient(timeout=8, follow_redirects=False) as http:
            resp = await http.get(url)
        if resp.status_code != 200 or len(resp.content) > 10_000_000:
            return None
        client = AsyncOpenAI(timeout=15, max_retries=0)
        result = await client.audio.transcriptions.create(
            model=os.getenv("CS_TRANSCRIBE_MODEL", "gpt-4o-mini-transcribe"),
            file=("audio.m4a", resp.content),
        )
        return (getattr(result, "text", "") or "").strip()[:1000] or None
    except Exception:
        log.warning("transcription failed")
        return None


def _trusted_payload_account(data):
    """A login display delivered in a structured webhook field the operator vouches for.

    Kakao's documented bot payload (content/botUserKey/botGroupKey/callbackToken/id) has no
    member-account field. If the evaluation channel adds one, name it in
    CS_TRUSTED_ACCOUNT_FIELD after confirming who fills it.
    """
    field = os.getenv("CS_TRUSTED_ACCOUNT_FIELD", "")
    value = data.get(field) if field else None
    if isinstance(value, str):
        return case_mod.parse_account(value)
    if isinstance(value, dict) and value.get("name"):
        return case_mod.parse_account(f"회원 로그인 · {value['name']} · {value.get('phone', '')}")
    return None


def _open_case(user, inbound, st, data=None, trusted_account=None):
    """A message carrying case metadata starts a fresh case; otherwise continue the active one.

    Identity has two separate steps: (1) is the login display from a trusted source?
    (2) which member record does it link to (guard.resolve_member)? Order ownership is a
    third, per-order step (guard.verify_order).
    """
    opening = inbound.has_metadata and inbound.tc_id
    if opening:
        case = new_case(inbound.tc_id)
    else:
        tc = inbound.tc_id or st.active_tc(user)
        case = st.load(user, tc) if tc else None
        if case is None and tc:
            case = new_case(tc)
    if case is None:
        return None
    if not case.get("account"):
        # Bound once per case; later messages cannot swap identity.
        payload_account = _trusted_payload_account(data or {})
        if trusted_account:
            case.update(account=trusted_account, account_trusted=True, account_source="harness")
        elif payload_account:
            case.update(account=payload_account, account_trusted=True, account_source="payload_field")
        elif inbound.account:
            # Message text is typed by whoever is chatting: a claim, not authentication,
            # unless the operator has confirmed the evaluation channel injects it.
            trust_text = os.getenv("CS_TRUST_CASE_METADATA", "false").lower() == "true" and bool(opening)
            case.update(account=inbound.account, account_trusted=trust_text, account_source="message_text")
    if inbound.inquiry_date and not case.get("inquiry_date"):
        case["inquiry_date"] = inbound.inquiry_date
    if inbound.media:
        case["media"] = (case.get("media", []) + inbound.media)[-4:]
    return case


async def handle(text, data, *, llm=None, http=None, kb=None, live_writes=None, trusted_account=None, now=time.monotonic):
    """Core turn handler. Returns (reply_text, diagnostics)."""
    started = now()
    deadline = started + _deadline_seconds()
    user = f"{data.get('botUserKey', '')}|{data.get('botGroupKey', '')}"
    if not data.get("botUserKey"):
        return "상담 고객 식별자가 없어 답변할 수 없습니다. 1:1 채팅에서 다시 문의해 주세요.", {}
    inbound = case_mod.parse(text)
    st = store()
    kb = kb or shared()
    case = _open_case(user, inbound, st, data, trusted_account)
    log.info("webhook payload keys=%s", sorted(k for k in data if k != "callbackToken"))
    diag = {"tc_id": case and case["tc_id"], "network_calls": [], "trace": []}
    if case is None:
        if not inbound.text:
            return NO_CASE, diag
        # No TC/case context: general answers only, no Action API access.
        case = new_case(None)
    for m in inbound.media:
        if m["type"] == "audio":
            transcript = await transcribe(m["url"])
            if transcript:
                case.setdefault("transcripts", []).append(transcript)
    token = os.getenv("AITOP100_ACTION_TOKEN", "")
    if live_writes is None:
        live_writes = os.getenv("CS_LIVE_POST_APPROVED", "false").lower() == "true"
    client = None
    owns_llm = llm is None
    fallback = None
    if llm is None:
        llm, fallback = llm_mod.configured()
    elif isinstance(llm, tuple):
        llm, fallback = llm
    try:
        if case["tc_id"] and token:
            state_dir = Path(os.getenv("CS_STATE_DIR", str(ROOT / ".state")))
            limiter = CallLimiter(state_dir / "calls.sqlite3", token)
            client = EvalActionClient(token, case["tc_id"], limiter, http=http, deadline=deadline, live_writes=live_writes)
        said = [h["text"] for h in case["history"] if h["role"] == "user"] + [inbound.text or ""]
        guard = ToolGuard(client or _NoClient(), case, kb, live_writes=live_writes, customer_messages=said)
        graph = CSGraph(llm, guard, kb, case, inbound, deadline=deadline, fallback=fallback)
        reply = await graph.run()
        diag["network_calls"] = guard.log
        diag["trace"] = graph.trace
        diag["usage"] = graph.usage
        diag["fallback_reason"] = graph.fallback_reason
        diag["provider_used"] = getattr(graph.llm, "provider", None)
    except Exception as exc:
        log.exception("turn failed")
        diag["error"] = type(exc).__name__
        reply = "일시적으로 확인이 어렵습니다. 잠시 후 다시 말씀해 주세요. 확인되지 않은 처리 결과는 안내하지 않겠습니다."
    finally:
        if client:
            await client.close()
        if owns_llm:
            for provider in (llm, fallback):
                if provider is not None:
                    try:
                        await asyncio.wait_for(provider.close(), 1)
                    except Exception:
                        pass
    reply = to_simple_text(reply)
    if case["tc_id"]:
        case["history"].append({"role": "user", "text": (inbound.text or "(첨부)")[:1500]})
        case["history"].append({"role": "assistant", "text": reply})
        case["bubbles"] += 1
        st.save(user, case)
    diag["elapsed_ms"] = round((now() - started) * 1000)
    return reply, diag


class _NoClient:
    """Stands in when no TC or token is available: every Action API call fails closed."""

    gate = None

    async def call(self, *a, **k):
        from cs_agent.client import ActionError

        raise ActionError("ACTION_API_UNAVAILABLE")

    async def close(self):
        pass


async def reply(text, data):
    user = f"{data.get('botUserKey', '')}|{data.get('botGroupKey', '')}"
    if len(_locks) > 5000 and user not in _locks:
        _locks.clear()
    lock = _locks.setdefault(user, asyncio.Lock())
    async with lock:
        try:
            text_out, diag = await asyncio.wait_for(handle(text, data), _deadline_seconds() + 3)
        except TimeoutError:
            return "확인에 시간이 걸리고 있어 잠시 후 다시 안내드리겠습니다. 아직 확인되지 않은 처리 결과는 안내하지 않겠습니다."
    log.info(
        "cs turn tc=%s ms=%s calls=%s",
        diag.get("tc_id"),
        diag.get("elapsed_ms"),
        [(c["tool"], c.get("ok"), c.get("code")) for c in diag.get("network_calls", [])],
    )
    return text_out
