"""카카오톡 봇 웹훅 서버 (AI_TOP_100 예선용 템플릿)

흐름: 웹훅 수신 → 즉시 204 응답(기존 구현; 공식 제한 미검증) → 백그라운드에서 답변 생성 → 메시지 콜백 API로 답장
대회 당일에는 generate_reply() 안만 바꾸면 된다.
"""

import asyncio
import hmac
import logging
import os
from collections import OrderedDict

import httpx
from fastapi import FastAPI, Request, Response

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger("bot")
logging.getLogger("httpx").setLevel(logging.WARNING)
logging.getLogger("httpx2").setLevel(logging.WARNING)

BOT_TOKEN = os.getenv("BOT_TOKEN", "")
# 웹훅 등록 시 커스텀 헤더를 설정했다면 같은 이름/값을 환경변수로 넣는다 (선택)
WEBHOOK_HEADER_NAME = os.getenv("WEBHOOK_HEADER_NAME", "")
WEBHOOK_HEADER_VALUE = os.getenv("WEBHOOK_HEADER_VALUE", "")

CALLBACK_URL = "https://kapi.kakao.com/v1/bot/callback"
OP_DISPATCH = 0
REPLY_TIMEOUT_SEC = 240  # 기존 값 유지; 공식 콜백 만료시간 미검증
MAX_BUBBLE_CHARS = 500  # 말풍선 하나에 너무 긴 글이 들어가지 않도록 분할
MAX_BUBBLES = 3

app = FastAPI()
_tasks: set[asyncio.Task] = set()  # 백그라운드 작업이 GC로 사라지지 않게 참조 보관
_seen_ids = OrderedDict()  # bounded per-process deduplication


# ─────────────────────────────────────────────
# 대회 당일 여기만 수정: 사용자 메시지 → 답변 텍스트
# d 에는 content, botUserKey(사용자 식별), botGroupKey(채팅방 식별) 등이 들어 있다.
# ─────────────────────────────────────────────
async def generate_reply(text: str, d: dict) -> str:
    if os.getenv("CS_AGENT_ENABLED", "false").lower() == "true":
        if os.getenv("CS_AGENT_IMPL", "codex").lower() == "claude":
            from claude_agent.service import reply as claude_reply

            return await claude_reply(text, d)
        from cs_agent.service import reply as cs_reply

        return await cs_reply(text, d)
    if os.getenv("AGENT_ENABLED", "false").lower() == "true":
        from village_demo.service import reply

        return await reply(text)
    return f"echo: {text}"


@app.on_event("startup")
async def warm_up() -> None:
    # Import the agent and build the knowledge index before traffic arrives; doing it
    # inside the first background task blocks the event loop and delays the webhook 2xx.
    if (
        os.getenv("CS_AGENT_ENABLED", "false").lower() == "true"
        and os.getenv("CS_AGENT_IMPL", "codex").lower() == "claude"
    ):
        try:
            from claude_agent import graph, llm, service  # noqa: F401
            from claude_agent.knowledge import shared

            for sdk in ("openai", "anthropic"):  # provider SDKs are imported lazily otherwise
                try:
                    __import__(sdk)
                except ImportError:
                    pass
            log.info("claude agent warmed up: %s docs", shared().stats()["documents"])
        except Exception:
            log.exception("claude agent warm-up failed")


@app.get("/")
async def health() -> dict:
    return {"ok": True}


@app.post("/webhook")
async def webhook(request: Request) -> Response:
    if not WEBHOOK_HEADER_NAME or not WEBHOOK_HEADER_VALUE:
        # The Kakao webhook only carries a custom header if one was registered with it.
        # Fail closed only when the operator says the header is mandatory.
        if os.getenv("WEBHOOK_AUTH_REQUIRED", "false").lower() == "true":
            return Response(status_code=503)
        log.warning("webhook custom header not configured — accepting without header check")
    if WEBHOOK_HEADER_NAME and not hmac.compare_digest(
        request.headers.get(WEBHOOK_HEADER_NAME, ""), WEBHOOK_HEADER_VALUE
    ):
        log.warning("custom header mismatch — rejected")
        return Response(status_code=401)

    try:
        payload = await request.json()
    except Exception:
        return Response(status_code=204)

    if not isinstance(payload, dict) or not isinstance(payload.get("d", {}), dict):
        return Response(status_code=204)
    op, t, d = payload.get("op"), payload.get("t"), payload.get("d") or {}
    log.info("event op=%s t=%s", op, t)

    if op == OP_DISPATCH and t == "MESSAGE_CREATE" and d.get("callbackToken"):
        if not isinstance(d.get("content", ""), str) or not isinstance(
            d["callbackToken"], str
        ):
            return Response(status_code=204)
        if len(d.get("content", "")) > 8000:
            return Response(status_code=413)
        raw_id = d.get("id")
        if raw_id is not None and not isinstance(raw_id, (str, int)):
            return Response(status_code=204)
        event_id = (
            (str(d.get("botUserKey", "")), str(d.get("botGroupKey", "")), raw_id)
            if raw_id is not None
            else None
        )
        if event_id is not None and event_id in _seen_ids:
            return Response(status_code=204)
        if event_id is not None:
            _seen_ids[event_id] = None
            if len(_seen_ids) > 5000:
                _seen_ids.popitem(last=False)
        task = asyncio.create_task(handle_message(d))
        _tasks.add(task)
        task.add_done_callback(_tasks.discard)

    # 처리 완료를 기다리지 않고 바로 응답 (1초 이내 2xx 규칙)
    return Response(status_code=204)


async def handle_message(d: dict) -> None:
    text = d.get("content", "")
    token = d["callbackToken"]
    log.info("MESSAGE_CREATE received")
    try:
        reply = await asyncio.wait_for(
            generate_reply(text, d), timeout=REPLY_TIMEOUT_SEC
        )
    except TimeoutError:
        log.error("generate_reply timeout")
        reply = "처리 시간이 길어지고 있어요. 잠시 후 다시 시도해 주세요."
    except Exception:
        log.error("generate_reply failed")
        reply = "일시적인 오류가 발생했어요. 다시 시도해 주세요."
    if reply:
        await send_callback(token, reply)


def to_outputs(text: str) -> list[dict]:
    chunks, current, units = [], [], 0
    for char in text:
        size = len(char.encode("utf-16-le")) // 2
        if units + size > MAX_BUBBLE_CHARS:
            chunks.append("".join(current))
            if len(chunks) >= MAX_BUBBLES:
                break
            current, units = [], 0
        current.append(char)
        units += size
    else:
        if current:
            chunks.append("".join(current))
    return [{"simpleText": {"text": c}} for c in chunks[:MAX_BUBBLES]]


async def send_callback(callback_token: str, text: str) -> None:
    body = {
        "skillResponse": {"version": "2.0", "template": {"outputs": to_outputs(text)}}
    }
    headers = {
        "Authorization": f"KakaoAK {BOT_TOKEN}",
        "X-Bot-Callback-Token": callback_token,
    }
    try:
        async with httpx.AsyncClient(timeout=10) as client:
            resp = await client.post(CALLBACK_URL, json=body, headers=headers)
        if resp.status_code != 200:
            log.error("callback failed — %d", resp.status_code)
        else:
            log.info("callback ok")
    except Exception:
        log.error("callback request error")


if __name__ == "__main__":
    import uvicorn

    if not BOT_TOKEN:
        log.warning("BOT_TOKEN 환경변수가 비어 있습니다")
    port = int(os.getenv("PORT", "8000"))
    uvicorn.run(app, host="0.0.0.0", port=port)
