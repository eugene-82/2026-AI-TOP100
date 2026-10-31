import pytest

from cs_agent.client import ActionError
from cs_agent.delivery import DeliveryPhase, assess_delivery
from cs_agent.official_knowledge import OfficialKnowledge
from cs_agent.tools import CSTools


@pytest.mark.parametrize(
    "phase,address,cancel",
    [
        (DeliveryPhase.BEFORE_PICKUP, "POLICY_POSSIBLE", "POLICY_POSSIBLE"),
        (DeliveryPhase.AFTER_PICKUP, "NOT_ALLOWED", "NOT_ALLOWED"),
        (
            DeliveryPhase.RETURNED_FOR_RESHIP,
            "RESHIP_EXCEPTION_POSSIBLE",
            "VERIFY_REQUIRED",
        ),
        (DeliveryPhase.UNKNOWN, "VERIFY_REQUIRED", "VERIFY_REQUIRED"),
    ],
)
def test_phase_is_advisory_only(phase, address, cancel):
    result = assess_delivery(
        phase=phase, authenticated=True, ownership_verified=True, phase_verified=True
    )
    assert (
        result.address_change,
        result.cancel_before_pickup,
        result.authorization,
    ) == (address, cancel, "NOT_AUTHORIZED")


@pytest.mark.parametrize(
    "missing", ["authenticated", "ownership_verified", "phase_verified"]
)
def test_missing_evidence_blocks(missing):
    flags = dict(authenticated=True, ownership_verified=True, phase_verified=True)
    flags[missing] = False
    assert (
        assess_delivery(phase=DeliveryPhase.BEFORE_PICKUP, **flags).address_change
        == "VERIFY_REQUIRED"
    )


def test_no_assumed_status_or_address_post():
    with pytest.raises(ValueError):
        assess_delivery(
            phase="READY",
            authenticated=True,
            ownership_verified=True,
            phase_verified=True,
        )
    state = {"auth_status": "VERIFIED", "member_id": "fixture", "target_verified": True}
    with pytest.raises(ActionError, match="DELIVERY_STATUS_INTEGRATION_UNVERIFIED"):
        CSTools(None, state, None).prepare("API-24", {})
    state["auth_status"] = "UNVERIFIED"
    with pytest.raises(ActionError, match="IDENTITY_TARGET_REQUIRED"):
        CSTools(None, state, None).prepare("API-24", {})


def test_contract_sources():
    kb = OfficialKnowledge("knowledge/official")
    assert len([k for k in kb.records if k.startswith("delivery:")]) == 15
    assert "스캔 기록" in kb.get("delivery:3")["original_text"]
    assert (
        "집하후변경제한을적용하지아니한다"
        in kb.get("delivery:10")["original_text"].replace(" ", "")
    )
    assert kb.get("delivery:3")["source"]["pages"] == [1]
