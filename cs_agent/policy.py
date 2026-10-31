import hashlib
import json
import secrets
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from .client import ActionError
from .official_knowledge import OfficialKnowledge


class Knowledge(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: str
    kind: Literal["policy", "fact", "experience", "speculation"]
    source: str
    speaker: str
    text: str
    reviewed: bool = False
    tc_scope: list[str] = Field(default_factory=list)
    operation: str | None = None
    required_evidence: list[str] = Field(default_factory=list)
    # Explicit reviewed policy predicate: JSON-pointer-ish observation or request field equals expected.
    conditions: dict[str, object] = Field(default_factory=dict)


class KnowledgeStore:
    def __init__(self, path, official_directory=None):
        self.entries = [
            Knowledge.model_validate(x)
            for x in json.loads(Path(path).read_text(encoding="utf8"))
        ]
        # Official source references never become reviewed executable policies.
        self.official = OfficialKnowledge(
            official_directory
            if official_directory is not None
            else Path(path).parent / "official"
        )

    def policies(self, tc, operation):
        return [
            e
            for e in self.entries
            if e.kind == "policy"
            and e.reviewed
            and e.operation == operation
            and tc in e.tc_scope
            and e.conditions
            and e.required_evidence
        ]


def digest(tc, operation, request):
    return hashlib.sha256(
        json.dumps(
            [tc, operation, request], sort_keys=True, ensure_ascii=False
        ).encode()
    ).hexdigest()


class PolicyGate:
    def __init__(self, knowledge):
        self.knowledge = knowledge
        self.permits = {}

    def issue(self, session, operation, request):
        if (
            session.get("auth_status") != "VERIFIED"
            or not session.get("member_id")
            or not session.get("target_verified")
        ):
            raise ActionError("IDENTITY_TARGET_REQUIRED")
        if operation == "API-35":
            raise ActionError("ESCALATION_INTEGRATION_NOT_VERIFIED")
        # R-05-a requires separately sourced product terms and conflict review;
        # no verified rule engine/customer-choice binding exists yet.
        if session.get("tc_id") == "R-05-a":
            raise ActionError("PRODUCT_TERMS_AND_CONFLICT_REVIEW_REQUIRED")
        if session.get("confirmed_digest") != digest(
            session["tc_id"], operation, request
        ):
            raise ActionError("CUSTOMER_CONFIRMATION_REQUIRED")
        evidence = session.get("evidence", {})
        valid = []
        for policy in self.knowledge.policies(session["tc_id"], operation):
            if not all(k in evidence for k in policy.required_evidence):
                continue
            facts = {"request": request, "evidence": evidence}
            matches = True
            for path, want in policy.conditions.items():
                current = facts
                try:
                    for part in path.split("."):
                        current = (
                            current[int(part)]
                            if isinstance(current, list)
                            else current[part]
                        )
                except (KeyError, IndexError, TypeError, ValueError):
                    matches = False
                    break
                if current != want:
                    matches = False
                    break
            if matches:
                valid.append(policy)
        # Conflicting reviewed statements for the same action require human resolution.
        if (
            len(valid) != 1
            or len(self.knowledge.policies(session["tc_id"], operation)) != 1
        ):
            raise ActionError("POLICY_MISSING_OR_CONFLICT")
        permit = secrets.token_urlsafe(24)
        self.permits[permit] = digest(session["tc_id"], operation, request)
        return permit

    def consume(self, permit, tc, operation, request):
        if not permit or self.permits.pop(permit, None) != digest(
            tc, operation, request
        ):
            raise ActionError("INVALID_PERMIT")
