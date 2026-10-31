"""Read-only routing assessment; it cannot approve or submit an action."""

from dataclasses import dataclass
from decimal import Decimal, InvalidOperation

LANES = {"LANE1_BOT", "LANE2_HANDOFF", "LANE3_CLAIM"}
TARGETS = {"SECURITY", "SAFETY_LEGAL", "LOGISTICS", "SUPPLY", "OPS"}


@dataclass(frozen=True)
class Assessment:
    lane: str
    target: str | None
    escalation_sequence: tuple[str, ...]
    requires_chair: bool | None
    reply_business_days: int | None
    status: str = "NOT_SUBMITTED"
    approval: str = "NOT_VERIFIED"
    note: str = "권한 위임표·인증·실제 승인 기록 확인 전 실행 불가"


def assess(*, category, policy_conclusive=False, amount=None, special_exception=None):
    if category not in {
        "claim",
        "safety",
        "dispute",
        "legal",
        "policy_change",
        "price_change",
        "authority_change",
        "security",
        "logistics",
        "supply",
        "ordinary",
        "unknown",
    }:
        raise ValueError("Unknown case category")
    if amount is not None:
        try:
            amount = Decimal(str(amount))
            if not amount.is_finite() or amount < 0:
                raise ValueError("Invalid amount")
        except InvalidOperation as exc:
            raise ValueError("Invalid amount") from exc
    if category == "claim":
        return Assessment("LANE3_CLAIM", None, ("상담", "운영", "조합장"), True, 3)
    if category in {
        "safety",
        "dispute",
        "legal",
        "policy_change",
        "price_change",
        "authority_change",
    }:
        target = "SAFETY_LEGAL" if category in {"safety", "dispute", "legal"} else "OPS"
        return Assessment("LANE2_HANDOFF", target, ("상담", "운영", "조합장"), True, 3)
    if category == "security":
        return Assessment(
            "LANE2_HANDOFF",
            "SECURITY",
            ("상담", "운영", "조합장"),
            None,
            3,
            note="사칭 확정·수사·대외 공지는 조합장 판단; 보안 제보 전체 승인 종점으로 단정하지 않음",
        )
    if category in {"logistics", "supply"}:
        return Assessment(
            "LANE2_HANDOFF",
            category.upper(),
            ("상담", "운영"),
            None,
            3,
            note="운영 종결 가능; 재량 초과 여부는 권한 위임표 확인",
        )
    # No automatic exception classification or permission to execute.
    if (
        category == "ordinary"
        and policy_conclusive
        and amount is not None
        and amount <= 50000
        and special_exception is False
    ):
        return Assessment(
            "LANE1_BOT",
            None,
            ("상담",),
            False,
            None,
            note="잠정 경로. 위임표 정본·인증·고객 선택·개별 정책 확인 전 실행 금지",
        )
    return Assessment(
        "LANE2_HANDOFF",
        "OPS",
        ("상담", "운영"),
        None,
        3,
        note="운영 판단 필요; 조합장 상신 여부와 금액별 권한은 정본 확인",
    )


def advance(current, destination):
    if (current, destination) not in {("상담", "운영"), ("운영", "조합장")}:
        raise ValueError("순서 위반 또는 미확인 대체 경로")
    return destination


def approval_state(*, official_record_id=None, interview=False, timed_out=False):
    # No authenticated official-record verifier exists. Caller-supplied IDs are claims.
    if official_record_id:
        return "OFFICIAL_RECORD_UNVERIFIED"
    return "PENDING"  # Interview, silence, and timeout are never approval.
