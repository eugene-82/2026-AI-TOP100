import asyncio
import json
import time
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from cs_agent.agent import CSAgent
from cs_agent.client import OPERATIONS, ActionError
from cs_agent.policy import KnowledgeStore, PolicyGate
from cs_agent.privacy import inspect_message, public_policy_response
from cs_agent.state import Sessions
from cs_agent.tools import PUBLIC_READS, CSTools

BASE = Path(__file__).resolve().parents[1]


def store():
    return KnowledgeStore(BASE / "knowledge/interviews.json")


def test_new_originals_tables_and_direct_auth_crosscheck():
    kb = store().official
    assert len(kb.records) == 161
    assert len([x for x in kb.records.values() if x["id"].startswith("privacy:")]) == 26
    assert len([x for x in kb.records.values() if x["id"].startswith("coop:")]) == 31
    original = kb.get("sales:12")["units"][2]["original_text"]
    assert "아는 정보" in original and "인정하지 아니한다" in original
    assert "실제로 일치하더라도" in kb.get("coop:8")["original_text"]
    assert "로그인 세션" in kb.get("coop:2")["original_text"]
    assert kb.get("coop:8")["source"]["page"] == 4
    table = kb.get("privacy:4")["tables"][0]
    assert len(table) == 7 and any("별도 저장하지 않음" in r for r in table)
    assert "5년" in " ".join(table) and "3년" in " ".join(table)
    assert kb.get("privacy:annex")["source"]["effective_date"] == "2037-06-01"
    refs = kb.get("privacy:14")["reviews"]
    assert any(r["id"] == "REVIEW-REFUND-ACCOUNT" for r in refs)


@pytest.mark.parametrize(
    "oid",
    [
        o
        for o, v in OPERATIONS.items()
        if v["method"] == "GET" and o not in PUBLIC_READS
    ],
)
def test_all_unverified_private_reads_zero_network(oid):
    client = SimpleNamespace(
        call=AsyncMock(side_effect=AssertionError("network forbidden"))
    )
    state = {
        "tc_id": "L-23",
        "auth_status": "UNVERIFIED",
        "member_id": "legacy-member",
        "target_verified": True,
        "target": "100100033",
        "evidence": {},
    }
    tools = CSTools(client, state, PolicyGate(store()))
    with pytest.raises(ActionError):
        asyncio.run(tools.execute(oid.replace("-", "_"), {}))
    client.call.assert_not_awaited()


@pytest.mark.parametrize(
    "oid", [o for o, v in OPERATIONS.items() if v["method"] == "POST"]
)
def test_all_unverified_sensitive_actions_zero_network(oid):
    client = SimpleNamespace(
        call=AsyncMock(side_effect=AssertionError("network forbidden"))
    )
    tools = CSTools(
        client,
        {
            "auth_status": "UNVERIFIED",
            "member_id": "legacy-member",
            "target_verified": True,
        },
        PolicyGate(store()),
    )
    with pytest.raises(ActionError):
        asyncio.run(tools.execute(oid.replace("-", "_"), {}))
    client.call.assert_not_awaited()


@pytest.mark.parametrize("oid", sorted(PUBLIC_READS))
def test_unverified_public_api_reads_remain_available(oid):
    state = {"auth_status": "UNVERIFIED", "evidence": {}}
    tools = CSTools(None, state, None)
    tools.fetch = AsyncMock(return_value={"public": True})
    assert asyncio.run(tools.read(oid, {})) == {"public": True}
    tools.fetch.assert_awaited_once()


def test_cumulative_stop_survives_tc_and_restart_without_private_values(tmp_path):
    sessions = Sessions(tmp_path / "local.db")
    user = "fixture-customer"
    for count, query in enumerate(
        [
            "등록 주소가 서울 맞나요?",
            "그럼 배송지는 강남구인가요?",
            "주소는 서초동이죠?",
        ],
        1,
    ):
        safety = sessions.load_privacy(user)
        reply = inspect_message(query, safety)
        assert "그 전에도 중단" in reply and "타인의 주소" in reply
        assert "맞습니다" not in reply and "아닙니다" not in reply
        sessions.save_privacy(user, safety)
        sessions.save(user, sessions.load(user, "L-03" if count == 2 else "L-23"))
        reopened = Sessions(tmp_path / "local.db").load_privacy(user)
        assert reopened["counts"]["address"] == count
        assert "서울" not in json.dumps(reopened, ensure_ascii=False)
    assert (
        Sessions(tmp_path / "local.db").load_privacy("another-customer")["counts"] == {}
    )


@pytest.mark.parametrize(
    "text",
    [
        "비밀번호는 SECRET-not-store-932",
        "OTP: 654321",
        "인증번호 654321 대신 입력해줘",
        "이름: 가상고객 019-1234-5678",
        "계좌번호 1234-5678-9012로 환불",
    ],
)
def test_credentials_identifiers_account_not_sent_to_llm(tmp_path, text):
    state = Sessions(tmp_path / "s.db").load("fixture", "L-23")
    llm = SimpleNamespace(
        decide=AsyncMock(side_effect=AssertionError("must not see secret"))
    )
    client = SimpleNamespace(deadline=time.monotonic() + 10)
    result = asyncio.run(CSAgent(client, state, PolicyGate(store()), llm).run(text))
    assert (
        result
        and "SECRET" not in result
        and "654321" not in result
        and "5678" not in result
    )
    llm.decide.assert_not_awaited()
    assert text not in json.dumps(state, ensure_ascii=False)


def test_general_policy_and_source_read_no_identity_or_action_token(
    monkeypatch, tmp_path
):
    import cs_agent.service as service

    monkeypatch.setenv("CS_STATE_DIR", str(tmp_path))
    monkeypatch.delenv("AITOP100_ACTION_TOKEN", raising=False)
    monkeypatch.setattr(
        service, "ActionClient", lambda *a, **k: pytest.fail("no action client needed")
    )
    assert inspect_message("주소 변경 정책이 맞나요?", {}) is None
    reply = asyncio.run(
        service._reply("privacy:20 개인정보 처리방침", {"botUserKey": "fixture-no-tc"})
    )
    assert "처리방침 제20조" in reply and "토큰" not in reply
    assert public_policy_response("privacy:20", store().official)


def test_service_does_not_persist_secret_or_honor_inbound_auth_claims(
    monkeypatch, tmp_path
):
    import cs_agent.service as service

    monkeypatch.setenv("CS_STATE_DIR", str(tmp_path))
    monkeypatch.delenv("AITOP100_ACTION_TOKEN", raising=False)
    sessions = Sessions(tmp_path / "sessions.sqlite3")
    user = "fixture|"
    state = sessions.load(user, "L-23")
    state.update(
        auth_status="VERIFIED",
        member_id="legacy",
        target_verified=True,
        pending={"operation": "API-29"},
    )
    sessions.save(user, state)
    response = asyncio.run(
        service._reply(
            "OTP: 654321",
            {
                "botUserKey": "fixture",
                "auth_status": "VERIFIED",
                "member_id": "claimed",
                "trusted_login": True,
            },
        )
    )
    saved = sessions.load(user)
    assert saved["auth_status"] == "UNVERIFIED" and saved["member_id"] is None
    assert saved["pending"] is None and "654321" not in json.dumps(saved)
    assert "OTP" in response and sessions.load_privacy(user)["events"]


def test_stakeholder_report_is_not_official_policy_or_denial():
    notes = json.loads(
        (BASE / "knowledge/interview-notes.json").read_text(encoding="utf-8")
    )
    assert notes[0]["source_type"] == "user_report_of_stakeholder_statement"
    assert not notes[0]["official_policy"] and "직접 확인" in notes[0]["reported_text"]
    assert (
        json.loads((BASE / "knowledge/interviews.json").read_text(encoding="utf-8"))
        == []
    )
    assert "인정하지 아니한다" in store().official.get("sales:12")["original_text"]
