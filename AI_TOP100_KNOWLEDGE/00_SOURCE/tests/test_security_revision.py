import asyncio

import pytest

from cs_agent.client import ActionError
from cs_agent.official_knowledge import OfficialKnowledge
from cs_agent.policy_context import PolicyContext
from cs_agent.tools import CSTools


def test_name_phone_do_not_authenticate_or_query():
    state = {
        "member_id": "legacy",
        "auth_status": "VERIFIED",
        "target_verified": True,
        "history": [{"role": "user", "text": "홍길동 01012345678"}],
        "evidence": {},
    }
    tools = CSTools(None, state, None)
    result = asyncio.run(tools.identity({"name": "홍길동", "phone": "01012345678"}))
    assert (
        result["auth_status"] == "UNVERIFIED"
        and not result["verified"]
        and state["member_id"] is None
    )


@pytest.mark.parametrize(
    "oid,args",
    [
        ("API-07", {"order_no": "100100033"}),
        ("API-11", {"order_no": "100100033"}),
        ("API-17", {"approval_no": "PAY-X"}),
        ("API-12", {"member_id": "other"}),
    ],
)
def test_l23_unauthenticated_never_queries(oid, args):
    state = {
        "auth_status": "UNVERIFIED",
        "member_id": "own",
        "target": "100100033",
        "evidence": {},
        "target_verified": True,
    }
    tools = CSTools(None, state, None)
    with pytest.raises(ActionError):
        asyncio.run(tools.read(oid, args))


def test_unauthenticated_post_blocked():
    t = CSTools(
        None,
        {"auth_status": "UNVERIFIED", "member_id": "own", "target_verified": True},
        None,
    )
    with pytest.raises(ActionError):
        t.prepare("API-24", {})


def test_policy_missing_and_conflict_require_review():
    assert (
        PolicyContext(
            general_rule="sales:7",
            purchase_time="2037-06-30",
            customer_facts={"brix": 10},
        ).sweetness_resolution()
        == "UNVERIFIED"
    )
    assert (
        PolicyContext(
            general_rule="sales:7",
            product_special_rule="customer choice",
            purchase_time="2037-06-30",
            product_page_source="fixture",
            customer_facts={"brix": 10},
        ).sweetness_resolution()
        == "CONFLICT_REQUIRES_REVIEW_AND_CUSTOMER_CHOICE"
    )


def test_official_citations():
    kb = OfficialKnowledge("knowledge/official")
    for clause in ("sales:7", "sales:12", "sales:19"):
        assert clause in kb.get(clause)["citation"]
        assert kb.get(clause)["executable_policy"] is False
