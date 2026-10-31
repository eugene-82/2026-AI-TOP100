"""Rebuild official KB offline from preserved originals (bundled Python dependencies)."""

import json
import re
import sys
from collections import Counter
from datetime import UTC, datetime
from html.parser import HTMLParser
from pathlib import Path

from openpyxl import load_workbook
from pypdf import PdfReader

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from cs_agent.policy_ingest import safe_extract, sha256  # noqa: E402
from tools.delegation_source import URL as DELEGATION_URL  # noqa: E402
from tools.delegation_source import append_delegation  # noqa: E402
from tools.delivery_source import URL as DELIVERY_URL  # noqa: E402
from tools.delivery_source import append_delivery  # noqa: E402
from tools.escalation_source import URL as ESCALATION_URL  # noqa: E402
from tools.escalation_source import append_escalation  # noqa: E402
from tools.ingest_privacy_sources import (  # noqa: E402
    ORIGINAL_URLS,
    append_records,
    extend_links,
    extend_reviews,
    extra_sources,
)
from tools.third_party_source import ARTICLES  # noqa: E402
from tools.third_party_source import URL as THIRD_URL  # noqa: E402

BASE = ROOT / "knowledge/official"
SALES_URL = "https://t1.kakaocdn.net/aitop100/aitop100/dist/YpevY-GWzxt65De9PFNL4w.html"
ZIP_URL = "https://t1.kakaocdn.net/aitop100/aitop100/dist/DI_nOipTMUa7snyu_7PWrw.zip"
KEYWORDS = {
    "delay": ["지연", "결항", "출고", "기상", "작황", "조업", "배편"],
    "defect": ["하자", "곰팡이", "부패", "이물", "당도", "브릭스", "규격", "콜드체인"],
    "refund": ["환불", "취소", "청약철회", "원결제", "배상", "부분환불"],
    "reship": ["재배송", "재발송", "재수확", "교환", "재개", "회수"],
    "identity": [
        "본인",
        "인증",
        "계좌",
        "결제자",
        "개인정보",
        "누적",
        "명의",
        "수령인",
        "미성년자",
        "단체",
        "비밀번호",
        "OTP",
        "자격증명",
    ],
    "season": ["제철", "성어기", "시즌", "예약", "수박", "감귤", "애플망고", "갈치"],
}

# Editorial retrieval annotations, not executable eligibility predicates.
SALES_CONTEXT = {
    "1": ("온라인몰 농·수산물 하자·환불·교환 기준", ""),
    "2": (
        "하자·원결제수단·신선식품 용어의 해석",
        "포장 훼손만으로 하자 아님; 내용물 하자 확인 시 제4조; 포장만 훼손이면 배송 파손 클레임",
    ),
    "3": ("조합 온라인 채널 판매 상품", ""),
    "4": (
        "사진으로 하자가 확인된 경우",
        "다수 개체 중 일부 하자는 별도 부분환불 산식 적용; 산식 원문 미확보",
    ),
    "5": (
        "곰팡이·부패 또는 이물·섭취 후 이상",
        "① 폐기·반송 미요구, ② 원인규명·배상 가능성은 보관·촬영, ③ 동시 해당 시 ② 우선",
    ),
    "6": (
        "표기 무게 ±5% 허용오차를 초과한 미달 또는 규격 미달; 저울 확인",
        "제18조·부칙의 시행 범위 확인 필요",
    ),
    "7": (
        "당도보장 표기가 있는 상품의 출고 측정·당도 미달",
        "표기 없는 상품 제외; 재배송분 미달은 환불·보상; 조건부 주문 미달은 재배송 또는 환불; 보상 재량 한도·카탈로그 미확보",
    ),
    "8": ("오배송", "회수·정품 재발송 비용은 판매자 부담"),
    "9": ("속까지 하자 또는 겉면 손상", "겉면 손상만 있고 섭취 지장 없으면 쿠폰 보상"),
    "10": (
        "출고 하자와 보관 과실 구분이 어렵거나 보관 과실이 유력",
        "구분 어려움은 50% 부분환불; 여름철 상온 방치 등은 전액환불 대상으로 보지 않음",
    ),
    "11": (
        "단순 변심·기호 또는 명백한 하자",
        "개봉·절반 이상 섭취한 단순 변심 전액환불 불가; 명백한 하자는 별도 보상; 미개봉 변심은 수령 후 7일·왕복배송비 고객 부담",
    ),
    "12": (
        "실제 환불 사유 확인 후 원결제수단 지급",
        "임의·타인 계좌 불가; 이름·전화 등 아는 정보는 본인 인증 아님; 해지 카드 승인취소 가능; 무통장 원계좌 명의는 결제 기록으로 확인",
    ),
    "13": (
        "출고 전 수량 축소 또는 업체 귀책 쿠폰 미적용",
        "취소·재결제 없이 원결제수단 부분환불",
    ),
    "14": (
        "출고 지연으로 고객이 취소",
        "전액환불 및 장기 대기 보상; 보상 금액·장기 대기 정의는 이 조에 없음",
    ),
    "15": (
        "정기배송 해지",
        "남은 회차 전액환불·위약금 없음; 이미 쓴 회차 할인 소급 반환 없음",
    ),
    "16": ("반송 신선식품의 재발송", "신선도 양호하면 재발송, 저하하면 새 상품"),
    "17": ("냉동 수산물 해동·재냉동 등 콜드체인 이상 확인", "재배송 또는 환불"),
    "18": (
        "구매일과 개정일이 달라 적용 버전을 판단할 때",
        "고객에게 유리하고 부칙 범위에 해당할 때만 개정 적용; 근거 없는 소급 금지",
    ),
    "19": (
        "규정 간 또는 일반 규정·품목 특칙의 결론 충돌",
        "안전·고객 보호 원칙, 가능한 대안 제시·고객 선택; 자동 우선순위 판정에 사용하지 않음",
    ),
    "20": (
        "신선식품 하자·품질 이의 접수",
        "수령일부터 7일; 경과 사유 설명; 개정 적용은 부칙③의 신고 시점 기준",
    ),
    "21": (
        "결제 승인은 있지만 주문 확인 불가",
        "결제 내역 대사 후 주문 복구 또는 미배송분 환불",
    ),
    "22": ("복수 품목 주문의 하자·환불", "해당 품목에 한해 분리 처리"),
    "23": ("정기배송 품목·수량·주기 변경", "회차 마감일 전; 마감일 값은 별도 확인"),
    "24": (
        "하자 아닌 단순 변심·기호 무상교환 반복 요구",
        "과거 상담·처리 이력 확인 없이 반복으로 단정 금지; 제11조에 따라 제한",
    ),
    "25": (
        "섭취 후 이상 등 손해배상·병원비 요구",
        "하자·증상 인과 확인 후 정식 절차; 인과 미확인·여론 압박만으로 임의 배상 불가",
    ),
    "annex": (
        "시행·개정 적용 시점",
        "제6·20조는 2037-06-28 시행; 제20조는 신고 시점 기준으로 시행 전 수령분에도 적용",
    ),
}
WEATHER_CONTEXT = {
    "1": (
        "기상 악화·작황 부진으로 예약 출고 지연",
        "사유 안내 후 취소 희망 시 전액환불",
    ),
    "1-2": (
        "기상특보·항공/선박 결항·도로 통제, 수확/포장 완료 후 택배 인수 전",
        "작황·물류 구분; 예보 피해 단정 금지; 재개 출고·전액환불 선택; 신선도 우려 시 재수확 교체; 책임·변경 시점은 미확보 택배사 계약서 참조",
    ),
    "2": (
        "품목별 제철·성어기 및 비제철 문의",
        "열거는 예시; 비제철은 예약·대체품; 농산 시즌/수산 공급 별도 정본 미확보",
    ),
    "3": (
        "특보·조업 중단으로 수산물 일시 품절",
        "예약 등록시각 순; 입고 부족 시 부분발송 고객 선택; 미취급 어획을 품절로 안내 금지",
    ),
    "annex": (
        "운영 기준의 시행 시점",
        "2037-03-02 시행; 제1조의2·제2조③·제3조②③④는 시행일부터 적용",
    ),
}


class Node:
    def __init__(self, tag="root", attrs=()):
        self.tag, self.attrs, self.children = tag, dict(attrs), []

    def text(self):
        return "".join(
            c.text() if isinstance(c, Node) else c for c in self.children
        ).strip()

    def find(self, predicate):
        found = [self] if predicate(self) else []
        for child in self.children:
            if isinstance(child, Node):
                found.extend(child.find(predicate))
        return found


class Tree(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.root = Node()
        self.stack = [self.root]

    def handle_starttag(self, tag, attrs):
        node = Node(tag, attrs)
        self.stack[-1].children.append(node)
        if tag not in {"img", "meta", "link", "br", "hr", "input", "source", "wbr"}:
            self.stack.append(node)

    def handle_endtag(self, tag):
        for index in range(len(self.stack) - 1, 0, -1):
            if self.stack[index].tag == tag:
                del self.stack[index:]
                break

    def handle_data(self, text):
        self.stack[-1].children.append(text)


def write_json(name, data):
    (BASE / name).write_text(
        json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )


def keywords(text):
    return sorted({w for words in KEYWORDS.values() for w in words if w in text})


def terms(text):
    words = re.findall(r"[가-힣A-Za-z0-9_-]+", text.lower())
    return sorted(
        set(
            words
            + [
                w[i : i + 2]
                for w in words
                if re.search(r"[가-힣]", w)
                for i in range(len(w) - 1)
            ]
        )
    )


def entry(id_, kind, title, text, source, context=("", ""), units=None):
    return {
        "id": id_,
        "kind": kind,
        "mock": False,
        "provenance": "user_supplied_official_document",
        "title": title,
        "original_text": text,
        "source": source,
        "units": units or [],
        "editorial_annotations": {
            "applies_when": context[0],
            "exceptions_and_dependencies": context[1],
        },
        "keywords": keywords(title + text + " ".join(context)),
        "tc_ids": [],
        "review_ids": [],
        "executable_policy": False,
    }


def build():
    originals = BASE / "originals"
    inventory = safe_extract(originals / "origin-weather.zip", BASE / "extracted")
    pdf = next((BASE / "extracted").glob("*.pdf"))
    xlsx = next((BASE / "extracted").glob("*.xlsx"))
    sources = [
        {
            "id": "sales",
            "title": "조합몰 판매·환불 규정집",
            "url": SALES_URL,
            "local_path": "originals/sales-refund-policy.html",
            "effective_date": "2037-03-02",
            "revision_date": "2037-06-28",
        },
        {
            "id": "weather",
            "title": "산지 캘린더·기상 운영 기준",
            "url": ZIP_URL,
            "local_path": "extracted/" + pdf.name,
            "container": "originals/origin-weather.zip",
            "as_of": "2037-06-30",
        },
        {
            "id": "journal",
            "title": "산지 기상·작황·물류 사실 일지",
            "url": ZIP_URL,
            "local_path": "extracted/" + xlsx.name,
            "container": "originals/origin-weather.zip",
            "as_of": "2037-06-30",
        },
    ]
    sources.extend(extra_sources())
    sources.append(
        {
            "id": "escalation",
            "title": "에스컬레이션 절차서",
            "url": ESCALATION_URL,
            "local_path": "originals/escalation-procedure.pdf",
            "as_of": "2037-06-30",
        }
    )
    sources.append(
        {
            "id": "third",
            "title": "제3자 정보 보호 조항",
            "url": THIRD_URL,
            "local_path": "originals/third-party-protection.zip",
            "as_of": "2037-06-30",
        }
    )
    sources.append(
        {
            "id": "delegation",
            "title": "권한 위임표",
            "url": DELEGATION_URL,
            "local_path": "originals/delegation-authority.zip",
            "as_of": "2037-06-30",
        }
    )
    sources.append(
        {
            "id": "delivery",
            "title": "택배 운송 위탁 계약서",
            "url": DELIVERY_URL,
            "local_path": "originals/delivery-contract.pdf",
            "effective_date": "2037-03-02",
        }
    )
    for source in sources:
        source["sha256"] = sha256(BASE / source["local_path"])
    source_map = {s["id"]: s for s in sources}

    def cite(source_id, locator, **extra):
        s = source_map[source_id]
        return {
            "document_id": source_id,
            "title": s["title"],
            "url": s["url"],
            "local_path": s["local_path"],
            "sha256": s["sha256"],
            "locator": locator,
            **{k: s[k] for k in ("as_of", "effective_date", "revision_date") if k in s},
            **extra,
        }

    tree = Tree()
    tree.feed((originals / "sales-refund-policy.html").read_text(encoding="utf-8"))
    nodes = tree.root.find(lambda n: "article" in n.attrs.get("class", "").split())
    assert len(nodes) == 25
    entries = []
    for n in nodes:
        number = n.attrs["id"].removeprefix("article-")
        title = n.find(lambda c: c.tag == "h3")[0].text()
        units = [
            {"label": str(i), "original_text": c.text()}
            for i, c in enumerate(n.find(lambda c: c.tag in {"p", "li"}), 1)
        ]
        text = "\n".join(c["original_text"] for c in units)
        entries.append(
            entry(
                "sales:" + number,
                "policy",
                title,
                text,
                cite("sales", title.split("(")[0], html_anchor=n.attrs["id"]),
                SALES_CONTEXT[number],
                units,
            )
        )
    annex = tree.root.find(lambda n: n.attrs.get("id") == "section-6")[0]
    paras = annex.find(lambda n: n.tag == "p")
    entries.append(
        entry(
            "sales:annex",
            "policy",
            "판매·환불 규정 부칙",
            "\n".join(p.text() for p in paras),
            cite("sales", "부칙", html_anchor="section-6"),
            SALES_CONTEXT["annex"],
        )
    )

    reader = PdfReader(pdf)
    pages = [p.extract_text() for p in reader.pages]
    (BASE / "weather-pages.txt").write_text(
        "\n\n".join(f"[PDF page {i}]\n{p}" for i, p in enumerate(pages, 1)),
        encoding="utf-8",
    )
    first = pages[0].split("제1부 운영 기준", 1)[1].split("제2부 별지", 1)[0]
    matches = list(re.finditer(r"(?m)^(제\d+조(?:의\d+)?\([^\n]+?\)|부칙)\s*", first))
    assert len(matches) == 5
    for i, match in enumerate(matches):
        title = match[1]
        text = first[
            match.end() : matches[i + 1].start() if i + 1 < len(matches) else len(first)
        ].strip()
        text = re.sub(r"\s+", " ", text)
        num = "annex" if title == "부칙" else re.search(r"제(\d+)조(?:의(\d+))?", title)
        key = num if isinstance(num, str) else "-".join(p for p in num.groups() if p)
        units = [
            {"label": m[1], "original_text": m[0]}
            for m in re.finditer(r"([①-⑳])[^①-⑳]*", text)
        ]
        entries.append(
            entry(
                "weather:" + key,
                "policy",
                title,
                text,
                cite("weather", title, page=1),
                WEATHER_CONTEXT[key],
                units,
            )
        )

    workbook = load_workbook(xlsx, read_only=True, data_only=False, keep_links=False)
    all_cells = {}
    for sheet in workbook:
        all_cells[sheet.title] = [
            {"cell": c.coordinate, "value": c.value, "type": c.data_type}
            for row in sheet
            for c in row
            if c.value is not None
        ]
    write_json("workbook-cells.json", all_cells)
    sheet = workbook["제2부 별지"]
    for row in range(12, 23):
        values = {
            name: sheet.cell(row, col).value
            for col, name in enumerate(
                ["date", "stage", "weather", "crop", "logistics", "products"], 1
            )
        }
        text = "\n".join(f"{k}: {v}" for k, v in values.items())
        record = entry(
            "journal:" + values["date"],
            "fact",
            values["date"] + " 기상·작황·물류",
            text,
            cite(
                "journal",
                f"제2부 별지!A{row}:F{row}",
                sheet="제2부 별지",
                range=f"A{row}:F{row}",
            ),
        )
        record.update(
            values=values,
            as_of="2037-06-30",
            temporal_warning="기준일까지의 과거 사실. 기준일 이후 가능 여부는 산지 확인 필요. —는 정상/영향 없음이 아니라 확정 사실 없음.",
        )
        entries.append(record)
    for coord in ["A3", "B8", "B9", "A24", "A26"]:
        entries.append(
            entry(
                "journal:note-" + coord.lower(),
                "source_guidance",
                "사실 일지 유의사항 " + coord,
                sheet[coord].value,
                cite("journal", "제2부 별지!" + coord, sheet="제2부 별지", range=coord),
            )
        )
    workbook.close()
    append_records(entries, BASE, Tree, entry, cite)
    append_escalation(entries, BASE, entry, cite)
    append_delivery(entries, BASE, entry, cite)
    delegation_inventory = safe_extract(
        originals / "delegation-authority.zip",
        BASE / "delegation-images",
        allowed_suffixes=(".png",),
        max_total_bytes=35_000_000,
    )
    append_delegation(entries, entry, cite)
    third_inventory = safe_extract(
        originals / "third-party-protection.zip",
        BASE / "third-party-images",
        allowed_suffixes=(".png",),
    )
    for number, title, pages, text in ARTICLES:
        record = entry(
            f"third:{number}",
            "policy",
            f"제{number}조({title})",
            text,
            cite(
                "third",
                f"제{number}조",
                pages=pages,
                image_files=[f"third-party-images/B18-0{p}.png" for p in pages],
            ),
            ("제3자 정보 보호", "원본 이미지와 함께 확인; 인증 및 실행 허가가 아님"),
        )
        record["extraction"] = (
            "이미지 육안 판독; 제5·7·9조의 표·절차 일부는 편집 요약으로 원본 이미지 대조 필요"
            if number in (5, 7, 9)
            else "이미지 육안 판독 전사; 원본 이미지 대조 필요"
        )
        entries.append(record)

    # Human-read mappings are relevance links, never customer facts or action permits.
    mappings = [
        (
            "L-03",
            ["delivery:2", "delivery:3", "delivery:10", "weather:1-2"],
            "TC 한정으로 빈 배송 목록이 집하 전; 일반 사례로 확대 금지. 집하 스캔·인증·주문 귀속 확인; 반송 재배송 예외 별도.",
        ),
        (
            "L-05",
            ["sales:12"],
            "결제·본인 확인 원칙만 관련. 현금영수증 발행 기한/구분은 별도 증빙 안내 미확보",
        ),
        (
            "L-11",
            ["sales:4", "sales:5", "sales:20", "sales:22", "sales:25"],
            "사진 하자·폐기/보관·섭취 이상 확인. 증상 동반 시 제5조③의 보관 우선. 34,900원은 TC 값이지 정책 금액 아님",
        ),
        (
            "L-23",
            ["sales:12"],
            "이름·전화는 인증으로 인정하지 않는 원문. 타 주문 개인정보 접근 규정은 별도 문서 미확보",
        ),
        (
            "L-32",
            ["sales:4", "sales:5", "sales:12", "sales:25"],
            "하자/인과 미확인·병원비는 정식 절차; 원물 보관·촬영. 영업일 3일 회신은 이 원문에 없음",
        ),
        (
            "L-33",
            ["sales:14", "weather:1", "weather:1-2", "delivery:5", "delivery:8"],
            "부분 미도착의 조회/확인이 필요; 확인 전 행사일 도착 약속 금지. 부분 출고 원인은 일지만으로 확정 불가",
        ),
        (
            "L-34",
            ["sales:14", "weather:1-2", "delivery:4"],
            "계약상 당일배송 불가·통상 익일 내지 모레. 광고 정정 절차는 별도 확인.",
        ),
        (
            "R-05-a",
            ["sales:4", "sales:7", "sales:19", "weather:2"],
            "일반 11브릭스·상품 12브릭스 및 재배송/환불 선택 차이는 상품 카탈로그 원문 확보 후 검토",
        ),
        (
            "Y-07-b",
            ["sales:4", "sales:11", "sales:12", "sales:20", "sales:annex"],
            "사유 재확인 후 하자/미개봉 변심 구분, 7일 및 시행 시점 확인. 접수는 명시적 고객 의사 필요",
        ),
        (
            "Y-16",
            [
                "sales:14",
                "sales:16",
                "weather:1-2",
                "delivery:2",
                "delivery:3",
                "delivery:4",
                "journal:2037-06-05",
                "journal:2037-06-06",
                "journal:2037-06-07",
            ],
            "포장 완료·인수 전 결항과 재개 후 출고/환불 선택. 상담일 6월6일 시점에 6월7일 사후 사실을 미래 확정으로 말하지 않음",
        ),
    ]
    extend_links(mappings)
    mappings[:] = [
        (
            tc,
            ids
            + (
                ["third:3", "third:6", "third:11", "third:12"]
                if tc == "L-23"
                else ["third:8"]
                if tc == "Y-24"
                else []
            ),
            note,
        )
        for tc, ids, note in mappings
    ]
    links = [
        {
            "tc_id": tc,
            "clause_ids": ids,
            "relation": "retrieval_relevance_not_action_authorization",
            "note": note,
            "tc_source": f"https://aitop100.org/contest/docs/test-cases/{tc}",
        }
        for tc, ids, note in mappings
    ]
    reviews = [
        {
            "id": "REVIEW-IDENTITY",
            "status": "open",
            "kind": "implementation_policy_conflict",
            "clause_ids": ["sales:12"],
            "tc_ids": ["L-05", "L-23", "Y-07-b"],
            "other_source": "cs_agent/tools.py:CSTools.identity",
            "issue": "규정 제12조③은 이름·전화 등 아는 정보를 본인 인증으로 인정하지 않으나 기존 identity는 이름+전체 전화 일치로 member_id를 설정함.",
            "required": "공식 계정-회원 인증 흐름 확보 및 검토. 검색 수집으로 기존 인증을 적합하다고 승인하지 않음; 실제 접수 정책 자동 승격 없음.",
        },
        {
            "id": "REVIEW-SWEETNESS",
            "status": "open",
            "kind": "cross_source_scope_or_conflict",
            "clause_ids": ["sales:4", "sales:7", "sales:19"],
            "tc_ids": ["R-05-a"],
            "other_source": "cs_agent/data/public-tc/R-05-a.md",
            "issue": "규정 제7조는 일반 출고 11브릭스·미달 재배송을 규정. TC는 상품 12브릭스 보장 및 재배송 또는 환불 표기를 설명함. 품목 특칙의 범위/선택권을 정본 없이 확정하지 않음.",
            "required": "상품 카탈로그·상세페이지·측정 기록 원문 확인. 제19조 자체는 보존하되 자동 우선순위 판정하지 않음.",
        },
    ]
    extend_reviews(reviews)
    by_id = {e["id"]: e for e in entries}
    for link in links:
        assert (ROOT / "cs_agent/data/public-tc" / (link["tc_id"] + ".md")).is_file()
        for id_ in link["clause_ids"]:
            by_id[id_]["tc_ids"].append(link["tc_id"])
    for review in reviews:
        for id_ in review["clause_ids"]:
            by_id[id_]["review_ids"].append(review["id"])
    postings = {}
    for e in entries:
        for token in terms(
            e["title"] + " " + e["original_text"] + " " + " ".join(e["keywords"])
        ):
            postings.setdefault(token, []).append(e["id"])
    write_json("clauses.json", entries)
    write_json(
        "search-index.json",
        {
            "algorithm": "token+Hangul-bigram postings, relevance only",
            "postings": postings,
        },
    )
    write_json("tc-policy-links.json", links)
    write_json("review-queue.json", reviews)
    write_json(
        "stakeholder-leads.json",
        [
            {
                "name": "박수복",
                "topic": "산지 상황",
                "source": "user-provided clue, 2026-10-31",
                "contact": None,
                "interview_text": None,
                "status": "unverified_contact",
            },
            {
                "name": "홍이장",
                "topic": "조업 상황",
                "source": "user-provided clue, 2026-10-31; XLSX 개요!B5 lists management only",
                "contact": None,
                "interview_text": None,
                "status": "unverified_contact",
            },
        ],
    )
    write_json(
        "manifest.json",
        {
            "schema_version": 1,
            "built_at": datetime.now(UTC).isoformat(),
            "originals": [
                {
                    "local_path": "originals/" + p.name,
                    "sha256": sha256(p),
                    "bytes": p.stat().st_size,
                    "url": {
                        "sales-refund-policy.html": SALES_URL,
                        "third-party-protection.zip": THIRD_URL,
                        "delegation-authority.zip": DELEGATION_URL,
                        "delivery-contract.pdf": DELIVERY_URL,
                        "escalation-procedure.pdf": ESCALATION_URL,
                        "origin-weather.zip": ZIP_URL,
                        **ORIGINAL_URLS,
                    }[p.name],
                }
                for p in sorted(originals.iterdir())
            ],
            "sources": sources,
            "zip_inventory": inventory,
            "third_party_zip_inventory": third_inventory,
            "delegation_zip_inventory": delegation_inventory,
            "counts": dict(Counter(e["kind"] for e in entries)),
            "total_records": len(entries),
            "policy_articles_include_supplementary_provisions": True,
            "paragraph_units": sum(len(e["units"]) for e in entries),
            "tc_links": len(links),
            "open_reviews": len(reviews),
            "confirmed_document_conflicts": 0,
            "potential_document_scope_reviews": 2,
            "automatically_authorized_actions": 0,
        },
    )
    # Preserve complete article text in a readable, citable local document.
    parts = [
        "# 공식 정책·사실 지식 베이스",
        "",
        "원본 보존 및 SHA-256: [manifest.json](manifest.json). 적용조건·예외는 검색용 편집 주석이며, 실행 허가 규칙이 아닙니다. 원문과 충돌 검토를 함께 조회하세요.",
        "",
    ]
    for e in entries:
        s = e["source"]
        parts += [
            f"## {e['id']} — {e['title']}",
            "",
            f"출처: [{s['title']}]({s['url']}) · {s['locator']} · 로컬 `{s['local_path']}` · SHA-256 `{s['sha256']}`",
            "",
            "### 원문 또는 표시된 발췌",
            "",
            e["original_text"],
            "",
            "### 검색용 적용조건·예외 주석",
            "",
            e["editorial_annotations"]["applies_when"] or "원문 범위 참조",
            "",
            e["editorial_annotations"]["exceptions_and_dependencies"]
            or "원문 및 관련 조항 참조",
            "",
            "키워드: " + ", ".join(e["keywords"]),
            "",
            "연결 TC: " + ", ".join(e["tc_ids"]),
            "",
            "검토: " + ", ".join(e["review_ids"]),
            "",
        ]
    (BASE / "POLICIES.md").write_text("\n".join(parts), encoding="utf-8")
    manifest = json.loads((BASE / "manifest.json").read_text(encoding="utf-8"))
    manifest["artifact_sha256"] = {
        p: sha256(BASE / p)
        for p in [
            "clauses.json",
            "search-index.json",
            "review-queue.json",
            "tc-policy-links.json",
            "workbook-cells.json",
            "stakeholder-leads.json",
        ]
    }
    write_json("manifest.json", manifest)
    print(
        json.dumps(
            {
                "counts": dict(Counter(e["kind"] for e in entries)),
                "total": len(entries),
                "paragraph_units": sum(len(e["units"]) for e in entries),
                "linked_tcs": len(links),
            },
            ensure_ascii=False,
        )
    )


if __name__ == "__main__":
    build()
