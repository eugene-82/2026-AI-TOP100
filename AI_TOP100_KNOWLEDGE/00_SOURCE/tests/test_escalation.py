import asyncio

import pytest

from cs_agent.client import ActionError
from cs_agent.escalation import advance, approval_state, assess
from cs_agent.official_knowledge import OfficialKnowledge
from cs_agent.tools import CSTools


@pytest.mark.parametrize(
    "category,lane",
    [
        ("claim", "LANE3_CLAIM"),
        ("safety", "LANE2_HANDOFF"),
        ("unknown", "LANE2_HANDOFF"),
        ("ordinary", "LANE1_BOT"),
    ],
)
def test_lanes_are_advisory(category, lane):
    a = assess(
        category=category, policy_conclusive=True, amount=50000, special_exception=False
    )
    assert (
        a.lane == lane and a.status == "NOT_SUBMITTED" and a.approval == "NOT_VERIFIED"
    )


def test_chain_and_limits():
    with pytest.raises(ValueError):
        advance("상담", "조합장")
    assert advance(advance("상담", "운영"), "조합장") == "조합장"
    assert (
        assess(
            category="ordinary",
            policy_conclusive=True,
            amount=50001,
            special_exception=False,
        ).lane
        == "LANE2_HANDOFF"
    )
    assert (
        assess(
            category="ordinary",
            policy_conclusive=True,
            amount=5,
            special_exception=None,
        ).lane
        == "LANE2_HANDOFF"
    )
    assert assess(category="supply").escalation_sequence == ("상담", "운영")
    for category in [
        "claim",
        "safety",
        "dispute",
        "policy_change",
        "price_change",
        "authority_change",
    ]:
        assert assess(category=category).requires_chair


def test_silence_and_unverified_claims_never_approve():
    assert approval_state(interview=True) == "PENDING"
    assert approval_state(timed_out=True) == "PENDING"
    assert (
        approval_state(official_record_id="unverified") == "OFFICIAL_RECORD_UNVERIFIED"
    )


def test_api35_no_sensitive_submission_and_sources():
    state = {"auth_status": "VERIFIED", "member_id": "fixture", "target_verified": True}
    tool = CSTools(None, state, None)
    with pytest.raises(ActionError, match="ESCALATION_INTEGRATION_NOT_VERIFIED"):
        tool.prepare(
            "API-35", {"body": {"lane": "LANE2_HANDOFF", "reason": "주소 123"}}
        )
    assert "pending" not in state
    state["auth_status"] = "UNVERIFIED"
    with pytest.raises(ActionError, match="IDENTITY_TARGET_REQUIRED"):
        tool.prepare("API-35", {})
    kb = OfficialKnowledge("knowledge/official")
    assert len([x for x in kb.records if x.startswith("escalation:")]) == 19
    assert "영업일 3일" in kb.get("escalation:13")["original_text"]
    assert "승인으로 읽지" in kb.get("escalation:14")["original_text"]
    result = asyncio.run(tool.execute("assess_escalation", {"category": "claim"}))
    assert result["status"] == "NOT_SUBMITTED"


def test_api35_gate_cannot_issue_direct_permit():
    from cs_agent.policy import KnowledgeStore, PolicyGate

    gate = PolicyGate(KnowledgeStore("knowledge/interviews.json"))
    state = {"auth_status": "VERIFIED", "member_id": "fixture", "target_verified": True}
    with pytest.raises(ActionError, match="ESCALATION_INTEGRATION_NOT_VERIFIED"):
        gate.issue(
            state, "API-35", {"body": {"lane": "LANE2_HANDOFF", "reason": "fixture"}}
        )
