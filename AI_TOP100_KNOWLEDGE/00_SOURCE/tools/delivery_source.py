"""Extract contract articles and appendices with page provenance."""

import re

from pypdf import PdfReader

URL = "https://t1.kakaocdn.net/aitop100/aitop100/dist/l2R00nTdGBHA3FP2QVxKfg.pdf"


def append_delivery(entries, base, make_entry, cite):
    pages = [
        page.extract_text()
        for page in PdfReader(base / "originals/delivery-contract.pdf").pages
    ]
    assert len(pages) == 3
    (base / "delivery-contract-pages.txt").write_text(
        "\n\n".join(f"[PDF page {i}]\n{text}" for i, text in enumerate(pages, 1)),
        encoding="utf-8",
    )
    for page_no, page in enumerate(pages[:2], 1):
        matches = list(re.finditer(r"(?m)^(제(\d+)조\([^\n]+\))\s*\n", page))
        for i, match in enumerate(matches):
            end = matches[i + 1].start() if i + 1 < len(matches) else len(page)
            body = page[match.end() : end]
            body = re.sub(
                r"(?m)^제\d+장[^\n]*\n|^택배 운송 위탁 계약서 \d+ / 3\s*$", "", body
            )
            body = re.sub(r"\s+", " ", body).strip()
            number = int(match[2])
            entries.append(
                make_entry(
                    f"delivery:{number}",
                    "policy",
                    match[1],
                    body,
                    cite("delivery", f"제{number}조", pages=[page_no]),
                    (
                        "배송 계약 및 관련 사실 확인",
                        "집하 스캔·대상 주문·인증 확인; 자동 접수 허가 아님",
                    ),
                )
            )
    assert [e["id"] for e in entries if e["id"].startswith("delivery:")] == [
        f"delivery:{i}" for i in range(1, 13)
    ]
    page = pages[2]
    for name, start, stop in [
        ("table1", "별표 1 — 조문 색인", "별표 2 —"),
        ("table2", "별표 2 — 출고지 배정 및 구간", "부칙"),
        ("annex", "부칙", "갑 · 교동마을"),
    ]:
        text = page.split(start, 1)[1].split(stop, 1)[0]
        entries.append(
            make_entry(
                f"delivery:{name}",
                "policy",
                start,
                re.sub(r"\s+", " ", text).strip(),
                cite("delivery", start, pages=[3]),
                ("배송 배정 및 시행 시점", "개인 연락처는 통지 대상이 아님; 원본 대조"),
            )
        )
