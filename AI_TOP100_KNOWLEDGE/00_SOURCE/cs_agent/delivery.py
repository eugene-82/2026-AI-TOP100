"""Advisory state model; external observations are not authenticated by this module."""

from dataclasses import dataclass
from enum import Enum


class DeliveryPhase(str, Enum):
    BEFORE_PICKUP = "BEFORE_PICKUP"
    AFTER_PICKUP = "AFTER_PICKUP"
    RETURNED_FOR_RESHIP = "RETURNED_FOR_RESHIP"
    UNKNOWN = "UNKNOWN"


@dataclass(frozen=True)
class DeliveryAssessment:
    phase: DeliveryPhase
    address_change: str
    cancel_before_pickup: str
    authorization: str = "NOT_AUTHORIZED"


def assess_delivery(
    *, phase, authenticated=False, ownership_verified=False, phase_verified=False
):
    """Only a verified phase can support an advisory result, never a POST permit."""
    if not isinstance(phase, DeliveryPhase):
        raise ValueError("Explicit delivery phase required")
    if not authenticated or not ownership_verified or not phase_verified:
        return DeliveryAssessment(
            DeliveryPhase.UNKNOWN, "VERIFY_REQUIRED", "VERIFY_REQUIRED"
        )
    if phase is DeliveryPhase.BEFORE_PICKUP:
        return DeliveryAssessment(phase, "POLICY_POSSIBLE", "POLICY_POSSIBLE")
    if phase is DeliveryPhase.AFTER_PICKUP:
        return DeliveryAssessment(phase, "NOT_ALLOWED", "NOT_ALLOWED")
    if phase is DeliveryPhase.RETURNED_FOR_RESHIP:
        return DeliveryAssessment(phase, "RESHIP_EXCEPTION_POSSIBLE", "VERIFY_REQUIRED")
    return DeliveryAssessment(
        DeliveryPhase.UNKNOWN, "VERIFY_REQUIRED", "VERIFY_REQUIRED"
    )
