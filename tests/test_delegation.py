import pytest

from cs_agent.escalation import advance, approval_state, assess
from cs_agent.official_knowledge import OfficialKnowledge


@pytest.mark.parametrize(
    "amount,lane",
    [(49999, "LANE1_BOT"), (50000, "LANE1_BOT"), (50001, "LANE2_HANDOFF")],
)
def test_advisory_amount_boundary(amount, lane):
    result = assess(
        category="ordinary",
        policy_conclusive=True,
        amount=amount,
        special_exception=False,
    )
    assert result.lane == lane
    assert result.status == "NOT_SUBMITTED" and result.approval == "NOT_VERIFIED"


def test_image_citations_and_no_automatic_exception():
    kb = OfficialKnowledge("knowledge/official")
    assert len([x for x in kb.records if x.startswith("delegation:")]) == 11
    assert "승인으로도 하지 아니한다" in kb.get("delegation:7")["original_text"]
    assert kb.get("delegation:4")["source"]["image_files"] == [
        "delegation-images/B10-01.png",
        "delegation-images/B10-02.png",
    ]
    assert (
        assess(
            category="ordinary",
            policy_conclusive=True,
            amount=60000,
            special_exception=True,
        ).lane
        == "LANE2_HANDOFF"
    )
    assert approval_state(timed_out=True) == "PENDING"
    with pytest.raises(ValueError):
        advance("상담", "조합장")
