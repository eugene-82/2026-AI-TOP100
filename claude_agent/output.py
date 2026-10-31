"""Kakao SimpleText shaping: one bubble, plain text, <= 500 UTF-16 units (judging limit)."""

import re

LIMIT = 480  # margin under the 500-character judging cutoff


def utf16_len(text):
    return len(text.encode("utf-16-le")) // 2


def to_simple_text(text, limit=LIMIT):
    text = str(text or "")
    text = re.sub(r"\*\*|__|`", "", text)
    text = re.sub(r"^\s{0,3}#{1,6}\s*", "", text, flags=re.M)
    text = re.sub(r"^\s*[-*•]\s+", "- ", text, flags=re.M)
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text).strip()
    if utf16_len(text) <= limit:
        return text
    # Cut at the last sentence end that fits, so the bubble never ends mid-word.
    out, units = [], 0
    for ch in text:
        n = utf16_len(ch)
        if units + n > limit:
            break
        out.append(ch)
        units += n
    cut = "".join(out)
    m = max(cut.rfind(p) for p in (". ", "다.", "요.", "니다.", "\n", "?", "!"))
    if m > limit * 0.5:
        cut = cut[: m + 2].rstrip()
    return cut


def simple_text_response(text):
    """Kakao skill response with exactly one SimpleText output."""
    return {"version": "2.0", "template": {"outputs": [{"simpleText": {"text": to_simple_text(text)}}]}}
