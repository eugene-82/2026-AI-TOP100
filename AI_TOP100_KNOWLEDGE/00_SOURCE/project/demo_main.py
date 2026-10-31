"""Explicit local demo entrypoint: uvicorn demo_main:app. Never used by Procfile."""

import os

import main
from village_demo.agent import Agent

_original_reply = main.generate_reply


async def demo_reply(text, data):
    if os.getenv("DEMO_MODE", "off").lower() not in ("1", "true", "on"):
        return await _original_reply(text, data)
    state = await Agent().run(text)
    return state["formatted"]


main.generate_reply = demo_reply
app = main.app
