"""Model providers behind one interface (OpenAI Responses / Anthropic Messages).

The graph keeps a provider-neutral transcript:
  {"role": "user", "content": str, "images": [url]}
  {"role": "assistant", "content": str, "calls": [ToolCall], "native": {...}}
  {"role": "tool", "results": [(ToolCall, result_dict)]}
Each provider renders it to its own wire format, so the same state can be handed to the
fallback provider. Errors are classified so the graph can decide whether to fall back.
"""

import json
import os
from dataclasses import dataclass, field


@dataclass
class ToolCall:
    id: str
    name: str
    args: dict
    invalid: bool = False  # arguments were not valid JSON


@dataclass
class Turn:
    text: str
    calls: list = field(default_factory=list)
    stop: str = ""
    usage: dict = field(default_factory=dict)
    native: object = None  # provider-native assistant output, replayed to the same provider


class LLMError(Exception):
    """kind: timeout | rate_limit | server | connection | auth | bad_request | refusal | parse | empty"""

    def __init__(self, kind, detail=""):
        super().__init__(f"{kind}:{detail}" if detail else kind)
        self.kind = kind
        self.detail = detail


# Every model-side failure may move to the fallback provider. Security/policy blocks are
# tool results, never LLMErrors, so switching models cannot lift them.
FALLBACK_KINDS = {"timeout", "rate_limit", "server", "connection", "auth", "bad_request", "refusal", "parse", "empty"}


def classify_error(exc):
    if isinstance(exc, LLMError):
        return exc.kind
    name = type(exc).__name__
    status = getattr(exc, "status_code", None) or getattr(getattr(exc, "response", None), "status_code", None)
    if "Timeout" in name or isinstance(exc, TimeoutError):
        return "timeout"
    if status == 429 or "RateLimit" in name:
        return "rate_limit"
    if (status or 0) >= 500 or "InternalServer" in name or "Overloaded" in name:
        return "server"
    if "Connection" in name:
        return "connection"
    if status in (401, 403, 404) or name in ("AuthenticationError", "PermissionDeniedError", "NotFoundError"):
        return "auth"
    if status in (400, 409, 413, 422) or "BadRequest" in name or "UnprocessableEntity" in name:
        return "bad_request"
    return "server"


def _json(result):
    return json.dumps(result, ensure_ascii=False, default=str)


class AnthropicChat:
    provider = "anthropic"

    def __init__(self, model, *, client=None, timeout=20.0, effort=None, max_tokens=2048, fallbacks=None):
        self.model = model
        self.effort = effort
        self.max_tokens = max_tokens
        # Server-side refusal fallback ("default") is documented for these models.
        self.fallbacks = fallbacks if fallbacks is not None else model in (
            "claude-opus-5-5", "claude-sonnet-5-5", "claude-fable-5-1", "claude-opus-5"
        )
        if client is None:
            from anthropic import AsyncAnthropic

            client = AsyncAnthropic(timeout=timeout, max_retries=0)
        self.client = client

    def render(self, messages):
        out = []
        for m in messages:
            if m["role"] == "user":
                content = [{"type": "image", "source": {"type": "url", "url": u}} for u in m.get("images", [])]
                content.append({"type": "text", "text": m["content"]})
                out.append({"role": "user", "content": content})
            elif m["role"] == "assistant":
                native = m.get("native") or {}
                if native.get("provider") == self.provider and native.get("model") == self.model:
                    out.append({"role": "assistant", "content": native["content"]})  # thinking blocks intact
                else:
                    blocks = [{"type": "text", "text": m["content"]}] if m.get("content") else []
                    blocks += [{"type": "tool_use", "id": c.id, "name": c.name, "input": c.args} for c in m.get("calls", [])]
                    out.append({"role": "assistant", "content": blocks or [{"type": "text", "text": "."}]})
            else:
                out.append({
                    "role": "user",
                    "content": [
                        {"type": "tool_result", "tool_use_id": c.id, "content": _json(r),
                         **({"is_error": True} if isinstance(r, dict) and r.get("error") else {})}
                        for c, r in m["results"]
                    ],
                })
        return out

    async def step(self, system, tools, messages):
        tool_defs = [{"name": t["name"], "description": t["description"], "input_schema": t["parameters"]} for t in tools]
        if tool_defs:
            tool_defs[-1] = {**tool_defs[-1], "cache_control": {"type": "ephemeral"}}
        kwargs = dict(
            model=self.model,
            max_tokens=self.max_tokens,
            system=[{"type": "text", "text": system, "cache_control": {"type": "ephemeral"}}],
            messages=self.render(messages),
        )
        if tool_defs:
            kwargs["tools"] = tool_defs
        if self.effort:
            kwargs["output_config"] = {"effort": self.effort}
        try:
            if self.fallbacks:
                response = await self.client.beta.messages.create(
                    betas=["server-side-fallback-2026-07-01"], fallbacks="default", **kwargs
                )
            else:
                response = await self.client.messages.create(**kwargs)
        except Exception as exc:
            raise LLMError(classify_error(exc), type(exc).__name__) from exc
        if response.stop_reason == "refusal":
            raise LLMError("refusal", str(getattr(getattr(response, "stop_details", None), "category", "")))
        text = "".join(b.text for b in response.content if b.type == "text")
        calls = [ToolCall(b.id, b.name, dict(b.input or {})) for b in response.content if b.type == "tool_use"]
        if not text and not calls:
            raise LLMError("empty", response.stop_reason or "")
        u = getattr(response, "usage", None)
        return Turn(
            text=text,
            calls=calls,
            stop=response.stop_reason or "",
            usage={
                "provider": self.provider,
                "model": getattr(response, "model", self.model),
                "input": getattr(u, "input_tokens", 0) or 0,
                "output": getattr(u, "output_tokens", 0) or 0,
                "cache_read": getattr(u, "cache_read_input_tokens", 0) or 0,
                "cache_write": getattr(u, "cache_creation_input_tokens", 0) or 0,
            },
            native={"provider": self.provider, "model": self.model,
                    "content": [b.model_dump(mode="json", exclude_none=True) for b in response.content]},
        )

    async def close(self):
        await self.client.close()


class OpenAIChat:
    """OpenAI Responses API. Chat Completions rejects function tools on reasoning models such
    as gpt-6.1-terra (verified on this account, 2026-10-31)."""

    provider = "openai"

    def __init__(self, model, *, client=None, timeout=20.0, effort=None, max_tokens=2048):
        self.model = model
        self.effort = effort
        self.max_tokens = max_tokens
        if client is None:
            from openai import AsyncOpenAI

            client = AsyncOpenAI(timeout=timeout, max_retries=0)
        self.client = client

    def render(self, messages):
        items = []
        for m in messages:
            if m["role"] == "user":
                if m.get("images"):
                    content = [{"type": "input_image", "image_url": u} for u in m["images"]]
                    content.append({"type": "input_text", "text": m["content"]})
                    items.append({"role": "user", "content": content})
                else:
                    items.append({"role": "user", "content": m["content"]})
            elif m["role"] == "assistant":
                native = m.get("native") or {}
                if native.get("provider") == self.provider and native.get("model") == self.model:
                    items.extend(native["items"])  # reasoning + function_call items, replayed as-is
                    continue
                if m.get("content"):
                    items.append({"role": "assistant", "content": m["content"]})
                for c in m.get("calls", []):
                    items.append({"type": "function_call", "call_id": c.id, "name": c.name,
                                  "arguments": json.dumps(c.args, ensure_ascii=False)})
            else:
                for c, r in m["results"]:
                    items.append({"type": "function_call_output", "call_id": c.id, "output": _json(r)})
        return items

    async def step(self, system, tools, messages):
        kwargs = dict(model=self.model, instructions=system, input=self.render(messages), max_output_tokens=self.max_tokens)
        if tools:
            kwargs["tools"] = [{"type": "function", **t} for t in tools]
        if self.effort:
            kwargs["reasoning"] = {"effort": self.effort}
        try:
            response = await self.client.responses.create(**kwargs)
        except Exception as exc:
            raise LLMError(classify_error(exc), type(exc).__name__) from exc
        if getattr(response, "status", "completed") not in ("completed", None):
            reason = getattr(getattr(response, "incomplete_details", None), "reason", "") or response.status
            raise LLMError("empty", str(reason))
        text, calls, native = [], [], []
        for item in response.output:
            native.append(item.model_dump(mode="json", exclude_none=True))
            if item.type == "message":
                for part in item.content or []:
                    if getattr(part, "type", "") == "output_text":
                        text.append(part.text)
                    elif getattr(part, "type", "") == "refusal":
                        raise LLMError("refusal", "openai")
            elif item.type == "function_call":
                try:
                    args = json.loads(item.arguments or "{}")
                    calls.append(ToolCall(item.call_id, item.name, args if isinstance(args, dict) else {}))
                except ValueError:
                    calls.append(ToolCall(item.call_id, item.name, {}, invalid=True))
        if not text and not calls:
            raise LLMError("empty", "no output")
        u = getattr(response, "usage", None)
        cached = getattr(getattr(u, "input_tokens_details", None), "cached_tokens", 0) or 0
        return Turn(
            text="".join(text),
            calls=calls,
            stop=getattr(response, "status", "") or "",
            usage={
                "provider": self.provider,
                "model": getattr(response, "model", self.model),
                "input": (getattr(u, "input_tokens", 0) or 0) - cached,
                "output": getattr(u, "output_tokens", 0) or 0,
                "cache_read": cached,
                "cache_write": 0,
                "reasoning": getattr(getattr(u, "output_tokens_details", None), "reasoning_tokens", 0) or 0,
            },
            native={"provider": self.provider, "model": self.model, "items": native},
        )

    async def close(self):
        await self.client.close()


class ScriptedChat:
    """Deterministic offline provider for tests: script(messages) -> Turn, or an exception to raise."""

    def __init__(self, script, provider="scripted", model="scripted"):
        self.script = script
        self.provider = provider
        self.model = model
        self.requests = []

    def render(self, messages):
        return [
            {"role": "tool", "results": [(c.name, c.args, r) for c, r in m["results"]]} if m["role"] == "tool" else m
            for m in messages
        ]

    async def step(self, system, tools, messages):
        self.requests.append({"system": system, "tools": [t["name"] for t in tools], "messages": self.render(messages)})
        turn = self.script(messages)
        if isinstance(turn, Exception):
            raise turn
        turn.usage = {"provider": self.provider, "model": self.model, **turn.usage}
        turn.native = {"provider": self.provider, "model": self.model}
        return turn

    async def close(self):
        pass


def _build(provider, model, role):
    timeout = float(os.getenv(f"CS_{role}_TIMEOUT_SECONDS", os.getenv("CS_LLM_TIMEOUT_SECONDS", "20")))
    effort = os.getenv(f"CS_{role}_EFFORT", "") or None
    if provider == "openai":
        if not os.getenv("OPENAI_API_KEY") or not model:
            return None
        return OpenAIChat(model, timeout=timeout, effort=effort)
    if provider == "anthropic":
        if not (os.getenv("ANTHROPIC_API_KEY") or os.getenv("ANTHROPIC_AUTH_TOKEN")) or not model:
            return None
        return AnthropicChat(model, timeout=timeout, effort=effort)
    return None


def configured():
    """(primary, fallback) from environment. Model IDs are never defaulted in code."""
    primary = _build(os.getenv("CS_PRIMARY_PROVIDER", "openai").lower(), os.getenv("CS_PRIMARY_MODEL", ""), "PRIMARY")
    fallback = _build(os.getenv("CS_FALLBACK_PROVIDER", "anthropic").lower(), os.getenv("CS_FALLBACK_MODEL", ""), "FALLBACK")
    if primary is None and fallback is not None:
        return fallback, None
    return primary, fallback
