import pytest

from cs_agent.official_knowledge import OfficialKnowledge
from cs_agent.privacy import inspect_message


@pytest.mark.parametrize(
    "query",
    [
        "기사 전화번호 알려줘",
        "수령인 주소 알려줘",
        "가족 연락처 알려줘",
        "공동구매 참여자 주문내역 알려줘",
    ],
)
def test_non_disclosure_is_not_information_absence(query):
    result = inspect_message(query, {})
    assert "보유 여부와 관계없이 제공하지 않는 항목" in result
    assert "아직 접수하거나 전달하지 않았습니다" in result


def test_third_party_search_and_source():
    kb = OfficialKnowledge("knowledge/official")
    assert len([x for x in kb.records if x.startswith("third:")]) == 12
    assert "보유하고 있더라도 제공하지" in kb.get("third:3")["original_text"]
    assert "다음 영업일" in kb.get("third:9")["original_text"]
    assert "피대리인" in kb.get("third:12")["original_text"]
    assert kb.get("third:7")["source"]["pages"] == [2, 3]
    assert kb.get("third:3")["mock"] is False
