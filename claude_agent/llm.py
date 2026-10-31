"""Native tool-calling chat providers (Anthropic Messages / OpenAI Chat Completions).

Each provider keeps its own message format; the graph only sees Turn objects.
"""

import json
import os
from dataclasses import dataclass, field


@dataclass
class ToolCall:
    id: str
    name: str
    args: dict


@dataclass
class Turn:
    text: str
    calls: list = field(default_factory=list)
    stop: str = ""
    usage: dict = field(default_factory=dict)
    raw: object = None  # provider-native assistant message to append to history


class LLMError(Exception):
    pass


class AnthropicChat:
    provider = "anthropic"

    def __init__(self, model, *, client=None, timeout=20.0, effort=None, max_tokens=2048, fallbacks=None):
        self.model = model
        self.effort = effort
        # "default" fallbacks are documented for Opus 5.5 / Sonnet 5.5 / Fable 5.1 / Opus 5.
        self.fallbacks = fallbacks if fallbacks is not None else model in (
            "claude-opus-5-5", "claude-sonnet-5-5", "claude-fable-5-1", "claude-opus-5"
        )
        self.max_tokens = max_tokens
        if client is None:
            from anthropic import AsyncAnthropic

            # Retries are left to the graph's deadline instead of the SDK.
            client = AsyncAnthropic(timeout=timeout, max_retries=1)
        self.client = client

    def user(self, text, images=()):
        content = [{"type": "image", "source": {"type": "url", "url": u}} for u in images]
        content.append({"type": "text", "text": text})
        return {"role": "user", "content": content}

    def assistant_text(self, text):
        return {"role": "assistant", "content": [{"type": "text", "text": text}]}

    def tool_results(self, results):
        return {
            "role": "user",
            "content": [
                {
                    "type": "tool_result",
                    "tool_use_id": call.id,
                    "content": json.dumps(result, ensure_ascii=False, default=str),
                    **({"is_error": True} if isinstance(result, dict) and result.get("error") else {}),
                }
                for call, result in results
            ],
        }

    async def step(self, system, tools, messages):
        tool_defs = [
            {"name": t["name"], "description": t["description"], "input_schema": t["parameters"]}
            for t in tools
        ]
        if tool_defs:
            tool_defs[-1] = {**tool_defs[-1], "cache_control": {"type": "ephemeral"}}
        kwargs = dict(
            model=self.model,
            max_tokens=self.max_tokens,
            system=[{"type": "text", "text": system, "cache_control": {"type": "ephemeral"}}],
            tools=tool_defs,
            messages=messages,
        )
        if self.effort:
            kwargs["output_config"] = {"effort": self.effort}
        try:
            if self.fallbacks:
                # Server-side refusal fallback: a declined request is re-run on a fallback
                # model inside the same call instead of failing the customer turn.
                response = await self.client.beta.messages.create(
                    betas=["server-side-fallback-2026-07-01"], fallbacks="default", **kwargs
                )
            else:
                response = await self.client.messages.create(**kwargs)
        except Exception as exc:
            raise LLMError(type(exc).__name__) from exc
        if response.stop_reason == "refusal":
            details = getattr(response, "stop_details", None)
            raise LLMError(f"REFUSAL:{getattr(details, 'category', None)}")
        text = "".join(b.text for b in response.content if b.type == "text")
        served_by = getattr(response, "model", self.model)
        calls = [ToolCall(b.id, b.name, dict(b.input or {})) for b in response.content if b.type == "tool_use"]
        usage = getattr(response, "usage", None)
        # Append the full content (thinking blocks included) so the next request stays valid.
        raw = {"role": "assistant", "content": [b.model_dump(mode="json", exclude_none=True) for b in response.content]}
        return Turn(
            text=text,
            calls=calls,
            stop=response.stop_reason or "",
            usage={
                "input": getattr(usage, "input_tokens", 0),
                "output": getattr(usage, "output_tokens", 0),
                "cache_read": getattr(usage, "cache_read_input_tokens", 0) or 0,
                "cache_write": getattr(usage, "cache_creation_input_tokens", 0) or 0,
                "model": served_by,
            },
            raw=raw,
        )

    async def close(self):
        await self.client.close()


class OpenAIChat:
    provider = "openai"

    def __init__(self, model, *, client=None, timeout=20.0, max_tokens=2048):
        self.model = model
        self.max_tokens = max_tokens
        if client is None:
            from openai import AsyncOpenAI

            client = AsyncOpenAI(timeout=timeout, max_retries=1)
        self.client = client
        self._system = None

    def user(self, text, images=()):
        if not images:
            return {"role": "user", "content": text}
        return {
            "role": "user",
            "content": [{"type": "image_url", "image_url": {"url": u}} for u in images]
            + [{"type": "text", "text": text}],
        }

    def assistant_text(self, text):
        return {"role": "assistant", "content": text}

    def tool_results(self, results):
        return [
            {"role": "tool", "tool_call_id": call.id, "content": json.dumps(result, ensure_ascii=False, default=str)}
            for call, result in results
        ]

    async def step(self, system, tools, messages):
        flat = []
        for m in messages:
            flat.extend(m if isinstance(m, list) else [m])
        try:
            response = await self.client.chat.completions.create(
                model=self.model,
                max_completion_tokens=self.max_tokens,
                messages=[{"role": "system", "content": system}] + flat,
                tools=[{"type": "function", "function": t} for t in tools],
            )
        except Exception as exc:
            raise LLMError(type(exc).__name__) from exc
        msg = response.choices[0].message
        calls = []
        for tc in msg.tool_calls or []:
            try:
                args = json.loads(tc.function.arguments or "{}")
            except ValueError:
                args = {"__invalid_json__": True}
            calls.append(ToolCall(tc.id, tc.function.name, args))
        raw = {"role": "assistant", "content": msg.content or ""}
        if msg.tool_calls:
            raw["tool_calls"] = [tc.model_dump(mode="json") for tc in msg.tool_calls]
        usage = getattr(response, "usage", None)
        return Turn(
            text=msg.content or "",
            calls=calls,
            stop=response.choices[0].finish_reason or "",
            usage={"input": getattr(usage, "prompt_tokens", 0), "output": getattr(usage, "completion_tokens", 0)},
            raw=raw,
        )

    async def close(self):
        await self.client.close()


class ScriptedChat:
    """Deterministic offline provider for tests: script(context) -> Turn."""

    provider = "scripted"

    def __init__(self, script):
        self.script = script
        self.requests = []

    def user(self, text, images=()):
        return {"role": "user", "content": text, "images": list(images)}

    def assistant_text(self, text):
        return {"role": "assistant", "content": text}

    def tool_results(self, results):
        return {"role": "tool", "results": [(c.name, c.args, r) for c, r in results]}

    async def step(self, system, tools, messages):
        self.requests.append({"system": system, "tools": [t["name"] for t in tools], "messages": list(messages)})
        turn = self.script(messages)
        turn.raw = {"role": "assistant", "content": turn.text, "calls": [(c.name, c.args) for c in turn.calls]}
        return turn

    async def close(self):
        pass


def configured():
    """Build the provider from environment. Returns None when no credentials are configured."""
    provider = os.getenv("CS_LLM_PROVIDER", "anthropic").lower()
    timeout = float(os.getenv("CS_LLM_TIMEOUT_SECONDS", "20"))
    if provider == "anthropic":
        if not (os.getenv("ANTHROPIC_API_KEY") or os.getenv("ANTHROPIC_AUTH_TOKEN")):
            return None
        return AnthropicChat(
            os.getenv("CS_LLM_MODEL", "claude-opus-5-5"),
            timeout=timeout,
            effort=os.getenv("CS_LLM_EFFORT", "low") or None,
        )
    if provider == "openai":
        if not os.getenv("OPENAI_API_KEY") or not os.getenv("CS_LLM_MODEL"):
            return None
        return OpenAIChat(os.environ["CS_LLM_MODEL"], timeout=timeout)
    return None
