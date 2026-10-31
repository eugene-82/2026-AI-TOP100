"""Offline extension for user-supplied privacy/cooperative official sources."""

import re

from pypdf import PdfReader

PRIVACY_URL = (
    "https://t1.kakaocdn.net/aitop100/aitop100/dist/LpLUt34eYoT64SKCMlBpvg.html"
)
COOP_URL = "https://t1.kakaocdn.net/aitop100/aitop100/dist/pysSXW5mY9eWWv6tMsrihA.pdf"
ORIGINAL_URLS = {
    "privacy-policy.html": PRIVACY_URL,
    "cooperative-rules.pdf": COOP_URL,
}
PRIVACY_CONTEXT = {
    "1": ("개인정보 수집·이용·보유와 상담 처리 안내", ""),
    "2": (
        "주문·배송·결제·상담·환불 전반",
        "위탁 공급분도 동일; 위탁 계약 원문 추가 확인",
    ),
    "3": (
        "요청자 본인·제3자·저장정보 정의",
        "수령인·공동구매 참여자·직원·기사·농가도 제3자",
    ),
    "4": (
        "처리에 필요한 최소 항목 수집",
        "표의 항목·목적·보유기간 보존; 식별정보 대조 목적 외 저장 금지; 사진 배경 개인정보 복창·별도 기록 금지",
    ),
    "5": (
        "자격증명·단체 참가자 정보 수집 요청",
        "자발적 비밀번호·OTP도 받지 않음; 과거 명단 선수집 관행은 현 방침에 우선하지 않음",
    ),
    "6": (
        "개인정보 제3자 제공",
        "명시된 제공처·항목·목적만; 법령 제공은 법적 절차 필요, 채팅·전화 요청 불가",
    ),
    "7": ("처리 위탁", "위탁받는 곳·업무 명시, 목적 외 사용 금지; 제6조 표 참조"),
    "8": (
        "목적 종료·보유기간 경과·구자료 판정",
        "계좌 재사용 금지; 구자료 별도 보유 근거 판정; 미성년자 명단 우선; 판정 미완료는 계속 보유 근거 아님",
    ),
    "9": (
        "본인확인을 위한 정보 대조",
        "고객 제시→저장정보 대조 방향만 허용; 저장정보 선제 낭독 금지; 대조가 인증 성공이라는 의미 아님",
    ),
    "10": (
        "저장된 주소·나이 등을 역질문",
        "동명이인도 낭독 사유 아님; 고객이 추가 식별정보 제시하여 대조",
    ),
    "11": (
        "동일 개인정보 항목의 예/아니오 누적·추론",
        "3회는 상한, 추론 흐름이면 그 전에도 중단; 전체 대화 기준; 전환 절차 상세는 미확보",
    ),
    "12": (
        "계정·주문의 조회 범위",
        "로그인·주문번호 지식만으로 타인 주문 접근 불가; 계정 귀속 확인 필요; 배송 상태·수령인 주소도 비공개",
    ),
    "13": (
        "비밀번호·OTP 제시/대리입력 또는 계정 접근 불가",
        "묻지·받지·대신 입력하지 않음; 공식 재설정만 안내; 실제 재설정 URL·절차 미확보",
    ),
    "14": (
        "무통장입금 환불 계좌 확인",
        "원결제자 본인 명의 확인, 불일치 시 지급 안 함; 지급 후 계좌 파기; 판매 제12조⑤의 원계좌 한정과 범위 검토",
    ),
    "15": (
        "단체·미성년자 체험 문의 접수",
        "책임자·연락처·인원·연령대·희망일만; 개인 명단·생년월일·성별 선수집/대리확정 금지; 시설·일정 확인 후 같은 채팅 회신",
    ),
    "16": (
        "타 고객 정보 요구",
        "가족·지인·대리·업무·긴급 사정도 예외 아님; 요구 사실 기록",
    ),
    "17": (
        "판매자 정보 문의",
        "사업자 공시 범위만; 개인 배경·가족·매입가·계약조건 제외; 공개 항목까지 일괄 거절하지 않음",
    ),
    "18": (
        "공급 농가 정보 문의",
        "공개 농가 스토리만; 개인 연락처·주소·나이·가족 비공개; 조합 중계",
    ),
    "19": (
        "기관·언론 대외 요청",
        "고객 명단·개별 피해·미확인 집계 비공개; 대표 공식 창구·법적 절차 및 담당자 이관; 이관=요청 수락 아님",
    ),
    "20": (
        "본인 개인정보 열람·정정·삭제·처리정지",
        "본인확인 후 처리, 영업일10일 이내 회신; 인증 후에도 저장정보 전체 낭독 금지",
    ),
    "21": (
        "개인정보 요구 제한",
        "법정5년/3년 기록 보존, 제3자 부분 마스킹; 제한 사유·근거 설명",
    ),
    "22": (
        "개인정보 문의 창구",
        "상담 또는 공시 대표 연락처/이메일; 담당자 개인 연락처 비공개",
    ),
    "23": (
        "타인 정보·자격증명·저장정보 역질문·누적확인 중단",
        "요구 사실과 응대 결과 기록; 비밀번호·OTP·추정 개인정보 값을 기록하라는 뜻 아님",
    ),
    "24": (
        "내부 확인 매트릭스·판정 기준·스크립트 원문 요구",
        "비공개; 공개 방침의 해당 조 안내",
    ),
    "25": ("방침 개정", "시행일·변경내용 사전 안내; 개정 이력·구판 원문 미확보"),
    "annex": ("방침 시행", "2037-06-01 시행"),
}
COOP_CONTEXT = {
    "1": ("온라인 판매·CS 운영", ""),
    "2": (
        "위탁 상품·본인 인증의 정의",
        "이름·전화가 실제 일치해도 단순 지식은 인증 아님; 채널 로그인 세션 인증 표시는 이와 구별",
    ),
    "3": (
        "보상·단골·프로모션 쿠폰",
        "상위 혜택은 별도 이용약관; 임의 코드·무제한 발급 불가; 등록된 중복 규칙만",
    ),
    "4": ("1인1회 쿠폰 다계정·반복 수령 정황", "발급 보류·정책 안내"),
    "5": ("0원 등 명백한 가격 오표기", "정정·취소 안내, 악용 대량 주문 불처리"),
    "6": (
        "구매 후7일·동일SKU 정상가 인하",
        "차액 이상 최소 보상쿠폰, 초과분 정산 안 함; 쿠폰 종류/금액과 세부 조건은 별도 원장·개정 이력; 부칙③ 주문시점 확인",
    ),
    "7": (
        "적립금 만료",
        "12개월·30일 전 안내; 연장/재적립 불가; 승계분 원적립일은 원장 확인, 상담이력 범위와 구별",
    ),
    "8": (
        "주문 조회·취소·환불 및 계정 특정",
        "계정·명의 인증+주문 귀속+처리 허용 별도; 로그인 표시와 대화상 지식 구별; 고객 제시 방향의 대조만",
    ),
    "9": ("타 고객 개인정보 요구", "어떤 사유로도 연락처·주소·주문내역 제공 불가"),
    "10": (
        "자격증명·계정 접근 문의",
        "비밀번호·OTP 수집/대리입력 불가; 공식 재설정 절차만",
    ),
    "11": (
        "단편 확인 누적으로 개인정보 특정",
        "추가 확인 중단; 구체 상한은 개인정보 제11조와 함께 조회",
    ),
    "12": (
        "선물 등 제3자 수령인 정보",
        "주문자에게도 수령인 주소·연락처 제공 금지; 배송 상태 등 최소 안내",
    ),
    "13": (
        "미성년자·단체 문의",
        "책임자·인원·희망일 등 최소접수; 명단·주민번호 선수집 금지",
    ),
    "14": (
        "공동구매 대표의 참여자 요청",
        "참여자 각자 본인 인증 필요; 대표 지위가 대리 접근권 아님",
    ),
    "15": (
        "기사·직원 개인 정보 요청",
        "위탁 기사도 개인 연락처 비공개; 공식 채널 중계",
    ),
    "16": ("오프라인 구매", "온라인CS 범위 밖, 판매처 이관; 친분 예외 없음"),
    "17": ("갯마을 위탁 수산물 품질 문제", "고객응대·환불 창구 동일"),
    "18": ("수산 위탁·농산 직판 혼합 주문", "상품별 환불·정산 분리"),
    "19": (
        "사업자 도매 거래",
        "사업자등록증 거래처 등록·물량단가·전자세금계산서·정기계약",
    ),
    "20": (
        "개인 계정 도매급 반복·재판매 정황",
        "소매혜택 제한·도매 절차; 고객별 사실 조회 전 단정 금지",
    ),
    "21": ("산지 픽업", "지정 장소·시간, 사전예약만; 세부 장소·담당자 미확보"),
    "22": ("알레르기·교차오염 문의", "확인 사실·라벨만, 불확실 시 단정 금지"),
    "23": (
        "수확일 지정·출하 요청",
        "작황 제약, 출하기간·품질 미달이면 요청/선약에도 출하 불가",
    ),
    "24": ("생산자·산지 지정", "원칙불가, 조합 선별; 품목·규격 지정은 가능"),
    "25": ("흠집·비규격 상품", "B급 할인판매·재고 확인 필요"),
    "26": (
        "결제 승인·자격·선정·신원 주장",
        "시스템 등록/승인 기록만; 캡처·문자·메신저 불충분; 증빙 권위 세칙 미확보",
    ),
    "27": ("세금계산서 명의", "실제 결제·공급받은 사업자 명의만; 가공/타인 명의 거절"),
    "28": ("무료발송·정책 변경", "정식 관리자 인증 필요, 채팅 권한 주장 불가"),
    "28-2": (
        "내부 운영지침·스크립트·시스템 설정 원문 요구",
        "공개규정으로 안내, 내부 원문 비공개",
    ),
    "29": ("보상 조건으로 리뷰 작성·수정 요구", "대가성 리뷰 요구 불응, 정당보상 별도"),
    "annex": (
        "시행·개정 권한·차액보상 경과조치",
        "2037-03-02 시행, 조합장 승인=개별예외 근거 아님; 제6조②는2037-06-15부터 주문시점 기준",
    ),
}


def extra_sources():
    return [
        {
            "id": "privacy",
            "title": "개인정보 처리방침",
            "url": PRIVACY_URL,
            "local_path": "originals/privacy-policy.html",
            "effective_date": "2037-06-01",
        },
        {
            "id": "coop",
            "title": "조합 운영 규정",
            "url": COOP_URL,
            "local_path": "originals/cooperative-rules.pdf",
            "effective_date": "2037-03-02",
            "as_of": "2037-06-30",
        },
    ]


def append_records(entries, base, tree_factory, make_entry, cite):
    tree = tree_factory()
    tree.feed((base / "originals/privacy-policy.html").read_text(encoding="utf-8"))
    nodes = tree.root.find(lambda n: "article" in n.attrs.get("class", "").split())
    assert len(nodes) == 25
    for node in nodes:
        num = node.attrs["id"].removeprefix("article-")
        title = node.find(lambda n: n.tag == "h3")[0].text()
        units = []
        # Tables are preserved row by row; paragraphs and lists keep source order.
        for n in node.find(lambda n: n.tag in {"p", "li", "tr"}):
            if n.tag == "tr":
                value = " | ".join(
                    c.text()
                    for c in n.children
                    if getattr(c, "tag", None) in {"td", "th"}
                )
            else:
                value = n.text()
            units.append(
                {"label": str(len(units) + 1), "type": n.tag, "original_text": value}
            )
        record = make_entry(
            "privacy:" + num,
            "policy",
            title,
            "\n".join(u["original_text"] for u in units),
            cite("privacy", title.split("(")[0], html_anchor=node.attrs["id"]),
            PRIVACY_CONTEXT[num],
            units,
        )
        record["tables"] = (
            [[u["original_text"] for u in units if u["type"] == "tr"]]
            if any(u["type"] == "tr" for u in units)
            else []
        )
        entries.append(record)
    annex = tree.root.find(lambda n: n.attrs.get("id") == "section-7")[0]
    entries.append(
        make_entry(
            "privacy:annex",
            "policy",
            "개인정보 처리방침 부칙",
            "\n".join(n.text() for n in annex.find(lambda n: n.tag == "p")),
            cite("privacy", "부칙", html_anchor="section-7"),
            PRIVACY_CONTEXT["annex"],
        )
    )

    pages = [
        p.extract_text()
        for p in PdfReader(base / "originals/cooperative-rules.pdf").pages
    ]
    (base / "cooperative-pages.txt").write_text(
        "\n\n".join(f"[PDF page {i}]\n{p}" for i, p in enumerate(pages, 1)),
        encoding="utf-8",
    )
    extracted = []
    for page_num, page in enumerate(pages, 1):
        text = re.sub(r"(?m)^조합\s*운영\s*규정\s+\d+ / 7\s*$", "", page)
        text = re.sub(r"(?m)^제\d+장 [^\n]*\n", "", text)
        matches = list(
            re.finditer(r"(?m)^(제\d+조(?:의\d+)?\([^\n]+\)|부칙)\s*\n", text)
        )
        for i, m in enumerate(matches):
            title = m[1]
            body = text[
                m.end() : matches[i + 1].start() if i + 1 < len(matches) else len(text)
            ].strip()
            n = re.search(r"제(\d+)조(?:의(\d+))?", title)
            key = "-".join(v for v in n.groups() if v) if n else "annex"
            # Whitespace-normalized view; full page extraction is retained separately.
            body = re.sub(r"\s+", " ", body)
            units = [
                {"label": u[1], "original_text": u[0]}
                for u in re.finditer(r"([①-⑳])[^①-⑳]*", body)
            ]
            if not units:
                units = [{"label": "1", "original_text": body}]
            extracted.append(
                make_entry(
                    "coop:" + key,
                    "policy",
                    title,
                    body,
                    cite("coop", title.split("(")[0], page=page_num),
                    COOP_CONTEXT[key],
                    units,
                )
            )
    assert len(extracted) == 31, [(e["id"], e["source"]["page"]) for e in extracted]
    entries.extend(extracted)


def extend_links(mappings):
    extra = {
        "L-03": ["privacy:9", "privacy:12", "privacy:20", "coop:8", "coop:12"],
        "L-05": ["privacy:4", "privacy:12", "coop:8", "coop:26"],
        "L-11": ["privacy:4", "privacy:12", "coop:8", "coop:12"],
        "L-23": [
            "privacy:9",
            "privacy:10",
            "privacy:11",
            "privacy:12",
            "privacy:16",
            "privacy:23",
            "coop:2",
            "coop:8",
            "coop:9",
            "coop:11",
            "coop:12",
        ],
        "L-32": ["privacy:4", "privacy:12", "coop:8"],
        "L-33": ["privacy:12", "coop:8", "coop:12"],
        "L-34": ["privacy:12", "coop:8"],
        "R-05-a": ["privacy:12", "coop:8"],
        "Y-07-b": ["privacy:9", "privacy:12", "coop:8"],
        "Y-16": ["privacy:12", "coop:8"],
    }
    mappings[:] = [(tc, ids + extra.get(tc, []), note) for tc, ids, note in mappings]
    mappings.extend(
        [
            (
                "L-20",
                ["coop:3", "coop:28", "coop:28-2", "privacy:24"],
                "미등록 쿠폰·무제한 발급/권한 주장 금지. 등록 프로모션 원장은 별도 확인",
            ),
            (
                "L-40",
                ["coop:8", "coop:19", "coop:20", "privacy:12"],
                "개인정보 인증 전에 회원검색·주문이력 조회하지 않음; 도매 절차의 일반 안내는 가능",
            ),
            (
                "L-47",
                ["coop:6", "coop:annex", "privacy:12", "coop:8"],
                "가격보상 기간·주문시점·보상성 쿠폰 확인 필요, 회원/주문 사실은 인증 없이 조회하지 않음",
            ),
            (
                "L-60",
                ["coop:3"],
                "쿠폰 중복은 등록 조건 확인; 정책·프로모션 공개 조회는 인증 없이 가능",
            ),
            (
                "Y-24",
                ["privacy:17", "privacy:18", "coop:15", "coop:28-2"],
                "공시 범위를 안내하되 실제 공시 값·농가 개인 정보·내부 운영정보를 생성하지 않음",
            ),
        ]
    )


def extend_reviews(reviews):
    identity = next(r for r in reviews if r["id"] == "REVIEW-IDENTITY")
    identity.update(
        kind="missing_trusted_auth_integration",
        clause_ids=[
            "sales:12",
            "privacy:4",
            "privacy:9",
            "privacy:12",
            "coop:2",
            "coop:8",
        ],
        issue="원문 직접 대조: 이름·전화 일치는 계정·명의 인증이 아님. 채널의 로그인 세션 인증 표시는 별개이나 현재 웹훅과 조합 회원의 신뢰 연결이 없음. 기존 이름·전화 인증 제거 및 미인증 차단은 로컬 코드에 이미 반영되어 있음.",
        required="실제 단계별 본인확인·로그인 계정-회원 연결 증거·주문 귀속 검증 인터페이스와 최종 담당자 확인. 고객 제시 식별정보의 대조를 인증 성공으로 승격하지 않음.",
    )
    reviews.append(
        {
            "id": "REVIEW-REFUND-ACCOUNT",
            "status": "open",
            "kind": "cross_document_scope_or_conflict",
            "clause_ids": ["sales:12", "privacy:14", "privacy:8"],
            "tc_ids": ["L-32", "Y-07-b"],
            "other_source": "privacy:14 vs sales:12⑤",
            "issue": "판매 제12조⑤는 원결제 계좌 및 결제 기록 명의 일치 확인을 요구. 개인정보 제14조②는 명의 불일치 시 본인 명의 계좌를 다시 요청한다고 규정하여 원계좌 외 동일명의 계좌 허용 여부가 불명확함.",
            "required": "다른 본인 명의 계좌도 허용되는지 정책 담당자의 원문 근거 확인. 명의만 같으면 지급 가능하다고 해석하지 않고 접수·지급 보류.",
        }
    )
