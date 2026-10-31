import asyncio
import json
import sys

from .agent import Agent


async def main():
    state = await Agent().run(" ".join(sys.argv[1:]) or "안녕")
    print(state["formatted"])
    print(json.dumps(state["result"].model_dump(), ensure_ascii=False, indent=2))


asyncio.run(main())
