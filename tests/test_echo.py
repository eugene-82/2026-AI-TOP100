import asyncio
from unittest.mock import AsyncMock

import httpx

import main


def test_echo():
    assert asyncio.run(main.generate_reply("안녕", {})) == "echo: 안녕"


def test_webhook_auth_and_callback(monkeypatch):
    monkeypatch.setattr(main, "WEBHOOK_HEADER_NAME", "X-Bot-Secret")
    monkeypatch.setattr(main, "WEBHOOK_HEADER_VALUE", "test-only")
    callback = AsyncMock()
    monkeypatch.setattr(main, "send_callback", callback)
    main._seen_ids.clear()

    async def run():
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=main.app), base_url="http://test"
        ) as client:
            payload = {
                "op": 0,
                "t": "MESSAGE_CREATE",
                "d": {"id": "regression", "content": "hello", "callbackToken": "fake"},
            }
            assert (await client.post("/webhook", json=payload)).status_code == 401
            for _ in range(2):
                assert (
                    await client.post(
                        "/webhook", json=payload, headers={"X-Bot-Secret": "test-only"}
                    )
                ).status_code == 204
            await asyncio.gather(*list(main._tasks))
            assert (await client.get("/")).json() == {"ok": True}

    asyncio.run(run())
    callback.assert_awaited_once_with("fake", "echo: hello")


def test_existing_formatter():
    assert len(main.to_outputs("x" * 4000)) == 3
    assert all(
        len(x["simpleText"]["text"]) <= 1000 for x in main.to_outputs("x" * 4000)
    )


def test_demo_entrypoint_opt_in(monkeypatch):
    import demo_main

    monkeypatch.setenv("DEMO_MODE", "off")
    assert asyncio.run(demo_main.demo_reply("안녕", {})) == "echo: 안녕"
    monkeypatch.setenv("DEMO_MODE", "on")
    result = asyncio.run(demo_main.demo_reply("교동마을 재고", {}))
    assert "[MOCK 데모]" in result
    monkeypatch.setattr(main, "generate_reply", demo_main._original_reply)
