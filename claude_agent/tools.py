"""Tool definitions exposed to the model, flattened from the official OpenAPI inputs."""

from cs_agent.client import OPERATIONS
from cs_agent.models import INPUTS

from .guard import ALLOWED_POSTS, BLOCKED, MEMBER_GETS, MEMBER_POSTS

HINTS = {
    "API-01": "현재 판매가·판매상태 확인(가격 인하 차액 계산 등).",
    "API-03": "로트 당도(measured_brix)·등급·상태. 본인 배송 건의 로트만.",
    "API-04": "로트 조사 기록. 없으면 NOT_FOUND = 조사 열린 적 없음.",
    "API-06": "같은 로트 신고 건수(타 고객 내용은 비공개, 건수만).",
    "API-07": "주문 조회 + 인입 계정 귀속 확인. 고객이 말한 대상 주문번호에만.",
    "API-08": "인입 계정 회원의 주문 이력(member_id 자동).",
    "API-10": "배송 건 조회(shipment_id).",
    "API-11": "주문별 배송 기록. 빈 배열 = 배송 건 없음(집하 전).",
    "API-12": "인입 계정 회원 정보(member_id 자동).",
    "API-20": "프로모션 코드 조회. 미등록이면 NOT_FOUND.",
    "API-24": "배송지 변경 접수. new_address는 동·호수까지 포함한 상세주소.",
    "API-25": "출고 일정 변경 접수. requested_date=YYYY-MM-DD.",
    "API-27": "긴급 출고(독촉) 접수.",
    "API-28": "재배송/재출고 접수(shipment_id).",
    "API-29": "환불 신청. amount는 원 단위 정수, 결제금액 이내.",
    "API-32": "현금영수증 발행 접수(approval_no=결제 승인번호).",
    "API-33": "쿠폰 발급 접수(member_id 자동). 원장 등록 코드·보상 쿠폰(CARE*)만.",
    "API-35": "담당자 이관/정식 배상 접수. lane=LANE1_BOT|LANE2_HANDOFF|LANE3_CLAIM. reason에 [대상코드/우선순위] 주문번호·확인 사실·요청 사항.",
}
AUTO_MEMBER = MEMBER_GETS | MEMBER_POSTS


def _flat_schema(oid):
    schema = INPUTS[oid].model_json_schema()
    defs = schema.get("$defs", {})
    props, required = {}, []
    for name, spec in schema.get("properties", {}).items():
        if name == "body":
            ref = spec.get("$ref") or next(
                (x["$ref"] for x in spec.get("anyOf", []) if "$ref" in x), None
            )
            body = defs[ref.split("/")[-1]] if ref else {}
            for bname, bspec in body.get("properties", {}).items():
                props[bname] = {k: v for k, v in bspec.items() if k != "title"}
            required += body.get("required", [])
            continue
        if oid in AUTO_MEMBER and name == "member_id":
            continue
        props[name] = {k: v for k, v in spec.items() if k != "title"}
        if name in schema.get("required", []):
            required.append(name)
    return {"type": "object", "properties": props, "required": required, "additionalProperties": False}


def tool_specs():
    specs = []
    for oid, op in OPERATIONS.items():
        if oid in BLOCKED or (op["method"] == "POST" and oid not in ALLOWED_POSTS):
            continue
        kind = "조회" if op["method"] == "GET" else "접수(POST, 실제 기록됨)"
        params = _flat_schema(oid)
        if op["method"] == "POST" and oid != "API-35":
            params["properties"]["policy_refs"] = {
                "type": "array",
                "items": {"type": "string"},
                "description": "근거 규정 문서 id(예: sales:5, coop:6, promotion-master:5). 서버가 지식 베이스에서 존재를 검증.",
            }
            params["required"].append("policy_refs")
        specs.append(
            {
                "name": oid.replace("-", "_"),
                "description": f"[{oid} {kind}] {op['summary']}. {HINTS.get(oid, '')}".strip(),
                "parameters": params,
            }
        )
    specs.append(
        {
            "name": "search_knowledge",
            "description": "규정·정책 원문, 프로모션 원장, 관계자 인터뷰, 운영 기록 검색. 근거가 더 필요할 때만.",
            "parameters": {
                "type": "object",
                "properties": {"query": {"type": "string"}, "limit": {"type": "integer", "minimum": 1, "maximum": 6}},
                "required": ["query"],
                "additionalProperties": False,
            },
        }
    )
    return specs


def tool_to_operation(name):
    oid = name.replace("_", "-")
    return oid if oid in OPERATIONS else None
