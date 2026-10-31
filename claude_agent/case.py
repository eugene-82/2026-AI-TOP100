"""Parse the evaluation 'case metadata' header and media lines out of an inbound message."""

import re
from dataclasses import dataclass, field
from datetime import date, timedelta

TC_RE = re.compile(r"(?<![A-Za-z0-9-])([A-Z]-\d{2}(?:-[a-z])?)(?![A-Za-z0-9-])")
ID_LINE = re.compile(r"^\s*-?\s*id\s*:\s*([A-Z]-\d{2}(?:-[a-z])?)\s*$", re.M)
ACCOUNT_LINE = re.compile(r"^\s*-?\s*인입\s*계정\s*:\s*(.+)$", re.M)
AT_LINE = re.compile(r"^\s*-?\s*상담\s*인입\s*일시\s*:\s*(\d{4})-(\d{2})-(\d{2})", re.M)
CHANNEL_LINE = re.compile(r"^\s*-?\s*인입\s*창구\s*:\s*(.+)$", re.M)
MEDIA_LINE = re.compile(r"^\s*(image|audio)\s*:\s*(https?://\S+)\s*$", re.M | re.I)
META_NOISE = re.compile(
    r"^\s*(#+.*|case metadata|-?\s*(id|상담\s*인입\s*일시|인입\s*창구|인입\s*계정)\s*:.*)$",
    re.M | re.I,
)
ALLOWED_MEDIA_HOSTS = ("t1.kakaocdn.net",)


@dataclass
class Inbound:
    text: str  # customer utterance with metadata lines removed
    tc_id: str | None = None
    account: dict | None = None  # {"logged_in": bool, "name": str, "phone_last4": str}
    inquiry_date: str | None = None
    channel: str | None = None
    media: list = field(default_factory=list)  # [{"type": "image"|"audio", "url": str}]
    has_metadata: bool = False


def parse_account(raw):
    raw = raw.strip()
    if "비로그인" in raw or "로그인 없음" in raw:
        return {"logged_in": False}
    parts = [p.strip() for p in re.split(r"[·•|]", raw) if p.strip()]
    if not parts or "로그인" not in parts[0]:
        return None
    name = next((p for p in parts[1:] if re.fullmatch(r"[가-힣A-Za-z ]{2,20}", p)), None)
    phone = next((p for p in parts[1:] if re.search(r"\d{4}\s*$", p)), "")
    last4 = re.search(r"(\d{4})\s*$", phone)
    if not name:
        return None
    return {
        "logged_in": True,
        "name": name,
        "phone_last4": last4.group(1) if last4 else None,
        "phone_prefix": (re.match(r"\s*(\d{3})", phone) or [None, None])[1],
    }


def parse(message):
    message = message or ""
    tc = ID_LINE.search(message)
    account = ACCOUNT_LINE.search(message)
    at = AT_LINE.search(message)
    channel = CHANNEL_LINE.search(message)
    media = [
        {"type": m.group(1).lower(), "url": m.group(2)}
        for m in MEDIA_LINE.finditer(message)
        if any(m.group(2).startswith(f"https://{h}/") for h in ALLOWED_MEDIA_HOSTS)
    ]
    body = MEDIA_LINE.sub("", META_NOISE.sub("", message))
    body = re.sub(r"\n{3,}", "\n\n", body).strip()
    tc_id = tc.group(1) if tc else None
    if not tc_id:
        bare = set(TC_RE.findall(message))
        if len(bare) == 1 and re.fullmatch(r"\s*(TC\s*[:：]?\s*)?[A-Z]-\d{2}(-[a-z])?\s*", message.split("\n")[0]):
            # A first line consisting only of a TC ID ("L-03" / "TC: L-03").
            tc_id = bare.pop()
            body = "\n".join(message.split("\n")[1:]).strip()
    return Inbound(
        text=body,
        tc_id=tc_id,
        account=parse_account(account.group(1)) if account else None,
        inquiry_date=f"{at.group(1)}-{at.group(2)}-{at.group(3)}" if at else None,
        channel=channel.group(1).strip() if channel else None,
        media=media,
        has_metadata=bool(tc or account),
    )


WEEKDAYS = "월화수목금토일"


def add_business_days(iso, days):
    """Weekends skipped. The official holiday calendar is not in the knowledge base."""
    d = date.fromisoformat(iso)
    while days > 0:
        d += timedelta(days=1)
        if d.weekday() < 5:
            days -= 1
    return d


def korean_date(d):
    return f"{d.year}년 {d.month}월 {d.day}일({WEEKDAYS[d.weekday()]})"
