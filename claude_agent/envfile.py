"""Load KEY=VALUE lines from a local, git-ignored env file. Values are never printed."""

import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEFAULT = ROOT / ".env.local"


def load(path=None):
    path = Path(path or os.getenv("CS_ENV_FILE") or DEFAULT)
    if not path.is_file():
        return []
    loaded = []
    for line in path.read_text(encoding="utf-8-sig").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        key, value = key.strip(), value.strip().strip('"').strip("'")
        if key and value and key not in os.environ:  # real environment wins
            os.environ[key] = value
            loaded.append(key)
    return loaded


def presence(*keys):
    return {k: ("set" if os.getenv(k) else "unset") for k in keys}


# Standard per-million USD prices (Anthropic first-party, cached 2026-10-06). Override with
# CS_PRICE_INPUT_PER_M / CS_PRICE_OUTPUT_PER_M after checking the official pricing page.
PRICES = {
    "claude-opus-5-5": (4.00, 20.00),
    "claude-sonnet-5-5": (2.00, 10.00),
    "claude-haiku-5-5": (0.10, 0.50),
    "gpt-6.1-terra": (1.00, 5.00),  # Codex README, OpenAI docs read 2026-10-31; re-check before billing decisions
}


def cost_usd(model, usage):
    base = PRICES.get(model, (None, None))
    pin = float(os.getenv("CS_PRICE_INPUT_PER_M") or base[0] or 0)
    pout = float(os.getenv("CS_PRICE_OUTPUT_PER_M") or base[1] or 0)
    tokens_in = usage.get("input", 0) + usage.get("cache_write", 0) * 1.25 + usage.get("cache_read", 0) * 0.1
    return round((tokens_in * pin + usage.get("output", 0) * pout) / 1_000_000, 6)
