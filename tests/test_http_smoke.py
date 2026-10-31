"""Real loopback HTTP + Uvicorn; outbound Kakao callback replaced in child only."""

import os
import socket
import subprocess
import sys
import time

import httpx
import pytest


@pytest.mark.parametrize("enabled", [False, True, "cs"])
def test_uvicorn_http(enabled, tmp_path):
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    code = """
import main,uvicorn
captured=[]
async def callback(token,text): captured.append(text)
main.send_callback=callback
@main.app.get('/_test_results')
async def results(): return captured
uvicorn.run(main.app,host='127.0.0.1',port=PORT,log_level='error')
""".replace("PORT", str(port))
    env = {
        **os.environ,
        "AGENT_ENABLED": str(enabled).lower(),
        "CS_AGENT_ENABLED": str(enabled == "cs").lower(),
        "CS_STATE_DIR": str(tmp_path),
        "AITOP100_ACTION_TOKEN": "",
        "DATA_MODE": "MOCK",
        "DEMO_MODE": "on",
        "APP_ENV": "development",
        "LLM_PROVIDER": "mock",
        "WEBHOOK_HEADER_NAME": "X-Bot-Secret",
        "WEBHOOK_HEADER_VALUE": "local-test",
        "BOT_TOKEN": "",
    }
    proc = subprocess.Popen(
        [sys.executable, "-c", code],
        env=env,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
    try:
        with httpx.Client(base_url=f"http://127.0.0.1:{port}", timeout=1) as client:
            for _ in range(100):
                try:
                    if client.get("/").status_code == 200:
                        break
                except httpx.TransportError:
                    pass
                time.sleep(0.05)
            else:
                pytest.fail("server did not start")
            payload = {
                "op": 0,
                "t": "MESSAGE_CREATE",
                "d": {
                    "id": "http",
                    "content": "L-03 주소 변경" if enabled == "cs" else "교동마을 재고",
                    "botUserKey": "local-test-user",
                    "callbackToken": "fake",
                },
            }
            assert client.post("/webhook", json=payload).status_code == 401
            assert (
                client.post(
                    "/webhook", json=payload, headers={"X-Bot-Secret": "local-test"}
                ).status_code
                == 204
            )
            for _ in range(100):
                replies = client.get("/_test_results").json()
                if replies:
                    break
                time.sleep(0.02)
            assert replies
            assert (
                "액션 API 연결"
                if enabled == "cs"
                else "[MOCK 데모]"
                if enabled
                else "echo:"
            ) in replies[0]
    finally:
        proc.terminate()
        proc.wait(timeout=5)
