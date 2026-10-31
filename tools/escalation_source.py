"""Extract numbered sections from the preserved escalation PDF."""

import re

from pypdf import PdfReader

URL = "https://t1.kakaocdn.net/aitop100/aitop100/dist/EU_lxPp3nt1-UPJexhhZvg.pdf"


def append_escalation(entries, base, make_entry, cite):
    pages = [
        p.extract_text()
        for p in PdfReader(base / "originals/escalation-procedure.pdf").pages
    ]
    (base / "escalation-pages.txt").write_text(
        "\n\n".join(f"[PDF page {n}]\n{text}" for n, text in enumerate(pages, 1)),
        encoding="utf-8",
    )
    chunks = []
    for page, text in enumerate(pages, 1):
        text = re.sub(r"(?m)^에스컬레이션\s*절차서\s+\d+ / 7\s*$", "", text)
        text = re.sub(r"(?m)^제\d+장[^\n]*\n", "", text)
        matches = list(re.finditer(r"(?m)^(제(\d+)조\([^\n]+\))\s*\n", text))
        if not matches and chunks:
            chunks[-1]["text"] += " " + re.sub(r"\s+", " ", text).strip()
            chunks[-1]["pages"].append(page)
        else:
            if matches and chunks and text[: matches[0].start()].strip():
                chunks[-1]["text"] += (
                    " " + re.sub(r"\s+", " ", text[: matches[0].start()]).strip()
                )
                chunks[-1]["pages"].append(page)
            for i, match in enumerate(matches):
                body = text[
                    match.end() : matches[i + 1].start()
                    if i + 1 < len(matches)
                    else len(text)
                ]
                chunks.append(
                    {
                        "number": int(match[2]),
                        "title": match[1],
                        "text": re.sub(r"\s+", " ", body).strip(),
                        "pages": [page],
                    }
                )
    assert [x["number"] for x in chunks] == list(range(1, 20))
    for c in chunks:
        entries.append(
            make_entry(
                f"escalation:{c['number']}",
                "policy",
                c["title"],
                c["text"],
                cite(
                    "escalation",
                    c["title"].split("(")[0],
                    pages=sorted(set(c["pages"])),
                ),
                (
                    "이관·승인 절차",
                    "회신 기한은 영업일 달력, 재량 정본은 권한 위임표 확인; 승인 기록 검증 미연동",
                ),
            )
        )
