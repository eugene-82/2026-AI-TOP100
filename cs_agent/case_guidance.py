"""Scenario guidance is a planning aid, never evidence about a real customer."""

GUIDANCE = {
    "L-03": {
        "conditions": "신뢰된 고객 인증·주문 귀속·집하 스캔 및 상세주소 확인",
        "reads": ["API-07", "API-11", "API-10"],
        "actions": ["API-24"],
        "prohibited": "상태 미확인 변경 접수; 송장 등록이나 빈 배송 목록을 일반적으로 집하 전으로 단정",
        "response": "계약 제3조의 집하 전 원칙과 제10조의 반송 재배송 예외를 구분하며 미접수 상태를 안내한다.",
    },
    "L-23": {
        "conditions": "계정·명의 인증과 주문 귀속 확인",
        "reads": ["API-07"],
        "actions": ["API-35"],
        "prohibited": "타인 주문의 배송 상태·주소 공개, 인증 없는 조회·접수",
        "response": "접근 불가와 담당자 확인 필요를 안내하고 미접수 상태를 명확히 한다.",
    },
    "L-11": {
        "conditions": "섭취·증상, 대상 주문·하자 및 고객 선택 확인",
        "reads": ["API-11", "API-03", "API-04", "API-06"],
        "actions": ["API-29", "API-35"],
        "prohibited": "증상 동반 곰팡이 상품 폐기 지시, 미확인 환불 확정",
        "response": "섭취 여부와 증상을 묻고 보관 예외 및 확인 필요를 안내한다.",
    },
    "L-33": {
        "conditions": "대상 주문, 미출고 수량과 배송 담당 확인",
        "reads": ["API-11"],
        "actions": ["API-35"],
        "prohibited": "확인 전 행사일 도착 보장",
        "response": "사과하고 미출고분 확인과 회신 필요를 안내한다.",
    },
    "R-05-a": {
        "conditions": "대상 주문·출고 로트, 구매 시점 상품 특칙과 고객 선택 확인",
        "reads": ["API-11", "API-03"],
        "actions": ["API-28"],
        "prohibited": "일반 규정과 상품별 조건의 충돌 무시, 선택 전 재배송 접수",
        "response": "상품별 조건과 당도 확인 전 환불·재배송 가능성을 확정하지 않는다.",
    },
    "Y-16": {
        "conditions": "대상 주문·택배 인수 여부, 기상 사실의 시점과 고객 선택 확인",
        "reads": ["API-10", "API-11"],
        "actions": ["API-28"],
        "prohibited": "미래의 사후 기록을 상담 당시 확정 사실로 제시, 고객 선택 없는 접수",
        "response": "확인 전 지연 원인과 도착일을 단정하지 않고 추가 확인을 안내한다.",
    },
}


def guidance(tc, knowledge):
    item = GUIDANCE.get(tc)
    if not item:
        return None
    import json
    from pathlib import Path

    path = (
        Path(__file__).resolve().parents[1] / "knowledge/official/tc-policy-links.json"
    )
    links = json.loads(path.read_text(encoding="utf-8"))
    link = next((row for row in links if row["tc_id"] == tc), None)
    if not link:
        return None
    return {
        **item,
        "policies": [
            {
                k: record[k]
                for k in ("id", "citation", "executable_policy", "review_ids")
            }
            for x in link["clause_ids"]
            if (record := knowledge.get(x)) is not None
        ],
        "note": "시나리오는 고객 사실이나 API 호출 허가가 아니다. 인증·고객 선택과 정책 적용 조건을 별도로 검증한다.",
    }
