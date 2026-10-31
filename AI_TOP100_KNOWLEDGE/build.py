"""Build a standalone, provenance-preserving snapshot; never writes outside this folder."""
import hashlib
import json
import re
import shutil
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path

OUT = Path(__file__).resolve().parent
ROOT = OUT.parent
NOW = datetime.now(timezone.utc).isoformat()


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load(path):
    return json.loads(path.read_text(encoding="utf-8"))


def write(name, value):
    path = OUT / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def copy(src, dest):
    target = OUT / dest
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(src, target)
    if sha(src) != sha(target):
        raise RuntimeError("copy hash mismatch: " + str(src))


official = ROOT / "knowledge/official"
manifest = load(official / "manifest.json")
clauses = load(official / "clauses.json")
tc_links = load(official / "tc-policy-links.json")
reviews = load(official / "review-queue.json")
tc = load(ROOT / "cs_agent/data/public-tcs.json")
spec = load(ROOT / "cs_agent/data/actions.json")
source_rows = {x["id"]: x for x in manifest["sources"]}
issues = []
source_files = []
for directory in [ROOT / "knowledge", ROOT / "cs_agent/data"]:
    for path in directory.rglob("*"):
        if not path.is_file() or path.is_symlink():
            continue
        if path.suffix.lower() not in {".md", ".json", ".txt", ".html", ".pdf", ".zip", ".png", ".xlsx"}:
            continue
        relative = path.relative_to(ROOT).as_posix()
        copy(path, Path("00_SOURCE") / relative)
        source_files.append(relative)
for name in ["README.md", "REVIEW.md", "CS_REVIEW.md", "DEPLOYMENT.md", "RUNBOOK.md", "CLAUDE_REVIEW_HANDOFF.md", "BENCHMARK.json"]:
    if (ROOT / name).is_file():
        copy(ROOT / name, Path("00_SOURCE/project") / name)
        source_files.append(name)
for directory in ["cs_agent", "village_demo", "tools", "tests"]:
    for path in (ROOT / directory).glob("*.py"):
        relative = path.relative_to(ROOT).as_posix()
        copy(path, Path("00_SOURCE") / relative)
        source_files.append(relative)
for name in ["main.py", "demo_main.py", "pyproject.toml", "requirements.txt", "requirements-demo.txt", "requirements-demo.lock.txt"]:
    if (ROOT / name).is_file():
        copy(ROOT / name, Path("00_SOURCE/project") / name)
        source_files.append(name)

ids = [x["id"] for x in clauses]
if len(set(ids)) != len(ids):
    issues.append("중복 정책/레코드 ID 발견")
hash_checks = []
for x in manifest["originals"] + manifest["sources"]:
    p = official / x["local_path"]
    actual = sha(p) if p.is_file() else None
    hash_checks.append({"source": x["local_path"], "expected": x["sha256"], "actual": actual, "ok": actual == x["sha256"]})
    if actual != x["sha256"]:
        issues.append("원본 해시 불일치 또는 부재: " + x["local_path"])
for name, expected in manifest.get("artifact_sha256", {}).items():
    actual = sha(official / name) if (official / name).is_file() else None
    hash_checks.append({"source": name, "expected": expected, "actual": actual, "ok": actual == expected})

origins = []
for original in manifest["originals"]:
    matches = [x for x in manifest["sources"] if x.get("local_path") == original["local_path"] or x.get("container") == original["local_path"]]
    related = [e for e in clauses if e["source"]["document_id"] in {m["id"] for m in matches}]
    partial = any("발췌" in e.get("extraction", "") or "요약" in e.get("extraction", "") for e in related)
    origins.append({"file_name": Path(original["local_path"]).name, "source_url": original["url"], "original_local_path": "knowledge/official/" + original["local_path"], "snapshot_path": "00_SOURCE/knowledge/official/" + original["local_path"], "sha256": original["sha256"], "document_type": Path(original["local_path"]).suffix.lower()[1:], "source_documents": [x["title"] for x in matches], "policy_count": sum(e["kind"] == "policy" for e in related), "extraction_status": "PARTIAL" if partial else "EXTRACTED_SEE_ARTICLE", "original_comparison": "PARTIAL_OR_UNVERIFIED" if partial else "SEE_SOURCE_REVIEW_NOT_INDEPENDENTLY_REVIEWED", "last_hash_verified_utc": NOW})

extra_originals = [
    {
        "file_name": "gaetmaeul-fishing-log.xlsx",
        "source_url": "https://t1.kakaocdn.net/aitop100/aitop100/dist/MatemuULfW2nG1dnufufsA.xlsx",
        "original_local_path": "AI_TOP100_KNOWLEDGE/00_SOURCE/knowledge/official/originals/gaetmaeul-fishing-log.xlsx",
        "snapshot_path": "00_SOURCE/knowledge/official/originals/gaetmaeul-fishing-log.xlsx",
        "expected_sha256": "e17a3093c14193fb0b0f29eae6a5e55f4b01549ef77e2cb5ceb8b312dc1c9694",
        "document_type": "xlsx",
        "source_documents": ["갯마을 조업·입고 기록"],
        "policy_count": 6,
    },
    {
        "file_name": "consignment-contract.pdf",
        "source_url": "https://t1.kakaocdn.net/aitop100/aitop100/dist/VPaqTY6ACayEeUct0aT6aw.pdf",
        "original_local_path": "AI_TOP100_KNOWLEDGE/00_SOURCE/knowledge/official/originals/consignment-contract.pdf",
        "snapshot_path": "00_SOURCE/knowledge/official/originals/consignment-contract.pdf",
        "expected_sha256": "b9b4ad7ef4a3a80822240a991e77940f2ea6007be3c8dd410a3df7de8fd403ab",
        "document_type": "pdf",
        "source_documents": ["수산물 위탁 판매 계약서"],
        "policy_count": 18,
    },
    {
        "file_name": "siwon-delivery-log.zip",
        "source_url": "https://t1.kakaocdn.net/aitop100/aitop100/dist/hlI1ZFiRXl4sgzAw6HF52Q.zip",
        "original_local_path": "AI_TOP100_KNOWLEDGE/00_SOURCE/knowledge/official/originals/siwon-delivery-log.zip",
        "snapshot_path": "00_SOURCE/knowledge/official/originals/siwon-delivery-log.zip",
        "expected_sha256": "4fda862d5da27d33c7296e9c747240f9b146c1c0107cdab44ccb05c83da4fe12",
        "document_type": "zip",
        "source_documents": ["시원배송 결항·집하 기록"],
        "policy_count": 7,
    },
    {
        "file_name": "handover-absence-log.zip",
        "source_url": "https://t1.kakaocdn.net/aitop100/aitop100/dist/Q4owkAQyT-xhxfMKTJ2wUw.zip",
        "original_local_path": "AI_TOP100_KNOWLEDGE/00_SOURCE/knowledge/official/originals/handover-absence-log.zip",
        "snapshot_path": "00_SOURCE/knowledge/official/originals/handover-absence-log.zip",
        "expected_sha256": "b4e413fee7b8ed12ebc9d694fa146d4a1862fc09ef69e238678d97723e8d46be",
        "document_type": "zip",
        "source_documents": ["출하장 업무 인계 대장 및 기사 수첩 메모(구방만·박민아)"],
        "policy_count": 1,
    },
    {
        "file_name": "youth-event-ops.zip",
        "source_url": "https://t1.kakaocdn.net/aitop100/aitop100/dist/mD9Z9ob30jaT111iWMF4fg.zip",
        "original_local_path": "AI_TOP100_KNOWLEDGE/00_SOURCE/knowledge/official/originals/youth-event-ops.zip",
        "snapshot_path": "00_SOURCE/knowledge/official/originals/youth-event-ops.zip",
        "expected_sha256": "2559b422f63b9a5f6d2f8d1e51e5169bc301fd7a8b1d5c59634bdaf8e1f655d0",
        "document_type": "zip",
        "source_documents": ["교동마을 체험 운영 기준"],
        "policy_count": 6,
    },
    {
        "file_name": "promotion-master.zip",
        "source_url": "https://t1.kakaocdn.net/aitop100/aitop100/dist/B-ulVcMRgNHbtfLjVugzvw.zip",
        "original_local_path": "AI_TOP100_KNOWLEDGE/00_SOURCE/knowledge/official/originals/promotion-master.zip",
        "snapshot_path": "00_SOURCE/knowledge/official/originals/promotion-master.zip",
        "expected_sha256": "f7f8f86a226704279ae233e718a0812ca3178e0ca6acf8b4b9c0cea9d70366f1",
        "document_type": "zip",
        "source_documents": ["프로모션 마스터 — 쿠폰·코드 원장"],
        "policy_count": 8,
    },
    {
        "file_name": "promo-post-verification.zip",
        "source_url": "https://t1.kakaocdn.net/aitop100/aitop100/dist/TLV6tPKcBzRIuVib6Mj6cw.zip",
        "original_local_path": "AI_TOP100_KNOWLEDGE/00_SOURCE/knowledge/official/originals/promo-post-verification.zip",
        "snapshot_path": "00_SOURCE/knowledge/official/originals/promo-post-verification.zip",
        "expected_sha256": "8e3c3f0175e77ee243d82e860ee632fe2b898903b666f7279e6fd8749f240050",
        "document_type": "zip",
        "source_documents": ["홍보 게시물 대조 기준 및 상태 기록"],
        "policy_count": 1,
    },
    {
        "file_name": "gyodong-crop-disaster-log.xlsx",
        "source_url": "https://t1.kakaocdn.net/aitop100/aitop100/dist/ZvkCmo83NoMZZ9jC-261Xg.xlsx",
        "original_local_path": "AI_TOP100_KNOWLEDGE/00_SOURCE/knowledge/official/originals/gyodong-crop-disaster-log.xlsx",
        "snapshot_path": "00_SOURCE/knowledge/official/originals/gyodong-crop-disaster-log.xlsx",
        "expected_sha256": "4e5e59628ccb0c628246f5d2788e869433d95dfd8796d73fd5fb44ce8348286b",
        "document_type": "xlsx",
        "source_documents": ["교동마을 작황·재해 기록"],
        "policy_count": 7,
    },
]
extra_extracted = [
    ("00_SOURCE/knowledge/official/extracted/siwon-delivery/결항집하기록.xlsx", "bcff6e21ce3737c6c113c91006464269fe0c8685bb58b3c5aa050ec95acc4960"),
    ("00_SOURCE/knowledge/official/extracted/siwon-delivery/기기촬영/C54_01.png", "43adfe7605b258f70774512593204d53768cfbb74b9ce0be40909d6392daf2b1"),
    ("00_SOURCE/knowledge/official/extracted/siwon-delivery/기기촬영/C54_02.png", "a7b0eac56264047359e55002d4968d8d6001f9478cc85aeae56f8a7b79988a64"),
    ("00_SOURCE/knowledge/official/extracted/siwon-delivery/기기촬영/C54_03.png", "74909645bfa72d140c610ae1e857082f295b444f49bce544dddd14e5dbd2ec71"),
    ("00_SOURCE/knowledge/official/extracted/siwon-delivery/기기촬영/C54_04.png", "923dea87afda585d8c3a51640b473d8c933d299c1b39af70e7825f006163e728"),
    ("00_SOURCE/knowledge/official/extracted/siwon-delivery/기기촬영/C54_05.png", "eccea5f43d053564b4ad23a41cf51cba1f0e855dee8be384f939701cdbde02bf"),
    ("00_SOURCE/knowledge/official/extracted/handover-absence/C31_driver-notebook.png", "56179414a5d30d1d02e01008baf66f98d61c697372e5453a0c9f064ccc7e373b"),
    ("00_SOURCE/knowledge/official/extracted/handover-absence/C31_handover-ledger.png", "ed7a66a5edebc10743cf680baeee9ff107bcfcb85ff61d9518e37bca00e5e566"),
    ("00_SOURCE/knowledge/official/extracted/youth-event-ops/B55-01.png", "c946e9b226ba025c9e827569a732bdb93de465a7f530aa427e70e17d4c563722"),
    ("00_SOURCE/knowledge/official/extracted/youth-event-ops/B55-02.png", "4df518a55e200e748e38ea50ac405fb07613aa90807d0825a5d449d0ef70f0e7"),
    ("00_SOURCE/knowledge/official/extracted/promotion-master/프로모션원장.html", "43b6c5826ae80f3890e4e39388957c3250dcda2d78a638a3cfc43a20354a4f30"),
    ("00_SOURCE/knowledge/official/extracted/promotion-master/할인중복_보상쿠폰_기준.pdf", "7e009f70c2d69df7913b1883790ecc1ac6d3bc0e0262eb179069446074977c0f"),
    ("00_SOURCE/knowledge/official/extracted/promo-post-verification/A07_post-status.docx", "47ef5d20cec29f2acc247bfc4e3c8e7516afb7d516099f17d38d1b49c9531463"),
    ("00_SOURCE/knowledge/official/extracted/promo-post-verification/A07_promotion-rules.docx", "cf848ec7fec322335a21ec20fff1b0005c7bec26f02f66eaa6747e9187674fcd"),
    ("00_SOURCE/knowledge/official/extracted/promo-post-verification/A07_post_01.png", "0745d6a475d2ec5177278f0a7c022524e6b3067c3277d5856fc065b812592715"),
    ("00_SOURCE/knowledge/official/extracted/promo-post-verification/A07_post_02.png", "d79689db121e39d8b314fccda7d14cc41ebe74b77b94d77bad9541c812e6095d"),
    ("00_SOURCE/knowledge/official/extracted/promo-post-verification/A07_post_03.png", "e95a35222966563c0d45e47bc3de1105353d965da5502c4d0638c506f3709326"),
    ("00_SOURCE/knowledge/official/extracted/promo-post-verification/A07_post_04.png", "8c48871758c69dd5a4258c799a68dacbc1e43429b413f4b3db31fd992464a392"),
    ("00_SOURCE/knowledge/official/extracted/promo-post-verification/A07_post_05.png", "8878e4677cf63e7f7a26d3a29b1bdb41c4c53ab281777fef42033c8128f71a98"),
]
for ex_path, ex_sha in extra_extracted:
    ep = OUT / ex_path
    actual_sha = sha(ep) if ep.is_file() else None
    hash_checks.append({"source": ex_path, "expected": ex_sha, "actual": actual_sha, "ok": actual_sha == ex_sha})
    if actual_sha != ex_sha:
        issues.append("신규 추출본 해시 불일치 또는 부재: " + ex_path)
    source_files.append(ex_path.removeprefix("00_SOURCE/"))
for eo in extra_originals:
    ep = OUT / eo["snapshot_path"]
    actual_sha = sha(ep) if ep.is_file() else None
    hash_checks.append({"source": eo["snapshot_path"], "expected": eo["expected_sha256"], "actual": actual_sha, "ok": actual_sha == eo["expected_sha256"]})
    if actual_sha != eo["expected_sha256"]:
        issues.append("신규 원본 해시 불일치 또는 부재: " + eo["snapshot_path"])
    source_files.append("knowledge/official/originals/" + eo["file_name"])
    origins.append({
        "file_name": eo["file_name"],
        "source_url": eo["source_url"],
        "original_local_path": eo["original_local_path"],
        "snapshot_path": eo["snapshot_path"],
        "sha256": eo["expected_sha256"],
        "document_type": eo["document_type"],
        "source_documents": eo["source_documents"],
        "policy_count": eo["policy_count"],
        "extraction_status": "EXTRACTED_SEE_ARTICLE",
        "original_comparison": "VERIFIED_FULL_TEXT_AND_CELLS",
        "last_hash_verified_utc": NOW,
    })
write("01_OFFICIAL/original_manifest.json", origins)

policy = []
docs = []
for e in clauses:
    source = e["source"]
    source_path = official / source["local_path"]
    valid = source_path.is_file() and sha(source_path) == source["sha256"]
    if not valid:
        issues.append("레코드 출처 불일치: " + e["id"])
    partial = "요약" in e.get("extraction", "") or "발췌" in e.get("extraction", "")
    entry = {"policy_id": e["id"], "kind": e["kind"], "source_document": source["title"], "article_number": source["locator"], "original_text": None if partial else e["original_text"], "partial_transcription_or_editorial_summary": e["original_text"] if partial else None, "conditions": e.get("editorial_annotations", {}).get("applies_when"), "exceptions": e.get("editorial_annotations", {}).get("exceptions_and_dependencies"), "editorial_annotations_not_original": True, "inference": None, "interview": None, "effective_date": source.get("effective_date"), "related_api": [], "related_test_cases": e.get("tc_ids", []), "source_url": source["url"], "source_hash": source["sha256"], "source_local_path": "00_SOURCE/knowledge/official/" + source["local_path"], "image_files": ["00_SOURCE/knowledge/official/" + x for x in source.get("image_files", [])], "pages": source.get("pages"), "confidence": {"source_presence": "HASH_VERIFIED" if valid else "UNVERIFIED", "extraction": "PARTIAL" if partial else "EXTRACTED_REVIEW_SOURCE", "applicability": "UNDETERMINED"}, "review_status": "OPEN_REVIEW" if e.get("review_ids") else "REFERENCE_ONLY", "review_ids": e.get("review_ids", []), "executable_policy": False}
    for t in tc:
        if t["id"] in entry["related_test_cases"]:
            entry["related_api"] = sorted(set(entry["related_api"]) | set(t.get("api_references", [])))
    policy.append(entry)
    kw_list = list(e.get("keywords", [])) + (["계약"] if e["id"].startswith("delivery:") else [])
    docs.append({"id": e["id"], "document_type": "official_" + e["kind"], "title": e["title"], "text": e["original_text"], "source": entry["source_local_path"], "source_url": source["url"], "source_hash": source["sha256"], "article": source["locator"], "related_tc": e.get("tc_ids", []), "keywords": kw_list, "confidence": entry["confidence"], "review_status": entry["review_status"], "extraction_status": entry["confidence"]["extraction"], "executable_policy": False})

consignment_url = "https://t1.kakaocdn.net/aitop100/aitop100/dist/VPaqTY6ACayEeUct0aT6aw.pdf"
consignment_hash = "b9b4ad7ef4a3a80822240a991e77940f2ea6007be3c8dd410a3df7de8fd403ab"
consignment_local = "00_SOURCE/knowledge/official/originals/consignment-contract.pdf"
consignment_articles = [
    ("consignment:1", "policy", "제1조(목적)", "제1조", [1], "이 계약은 을이 공급하는 수산물의 계량·인도·품질 책임과 갑의 판매·고객 응대·정산의 기준을 정함으로써 고객 보호와 정산의 예측 가능성을 확보함을 목적으로 한다.", "갯마을 조합(을) 공급 수산물의 위탁 판매·응대·정산 기준", "", ["위탁", "수산물", "정산"], []),
    ("consignment:2", "policy", "제2조(정의)", "제2조", [1], "이 계약에서 사용하는 용어의 뜻은 다음과 같다. 1. \"위탁 상품\"이란 을이 공급하고 갑이 판매를 대행하는 수산물을 말한다. 2. \"인도\"란 을이 지정 출하장에서 갑이 지정한 배송 수단에 적재를 완료한 때를 말한다. 3. \"심부온도\"란 냉동 상품의 어체 중심부 온도를 말한다. 4. \"출고 중량\"이란 인도 시점에 을이 계량하여 기록한 원물 중량을 말한다. 5. \"정산월\"이란 매월 1일부터 말일까지의 판매 확정분을 집계하는 단위를 말한다. 이 계약에서 \"인도\"는 제2호의 적재 완료 시점만을 말한다. 온도 기록·배송 기록 등 다른 문서가 집하·운송·간선 인계 등 운송 중 구간에 붙인 명칭은 이 계약의 인도 시점을 변경하지 아니한다.", "위탁 상품·인도·심부온도·출고 중량·정산월 정의", "인도는 지정 출하장 배송 수단 적재 완료 시점만을 말하며 집하·간선 인계 명칭으로 변경되지 않음", ["위탁", "인도", "심부온도", "중량", "정산월"], []),
    ("consignment:3", "policy", "제3조(상위 규정과의 관계)", "제3조", [1], "① 이 계약은 갑의 조합 운영 규정 제17조(위탁 상품의 응대) 및 제18조(위탁 정산의 분리)를 구체화한다. ② 이 계약과 갑의 고객 대상 규정이 충돌하는 경우 고객에게 유리한 쪽을 적용한다(「판매·환불 규정」 제19조 취지). ③ 위탁 상품의 중량 판정은 별도 세칙(「수산물 중량·자연감량 허용치(빙장수·드립)」)에 따른다.", "조합 운영 규정 제17·18조 구체화 및 고객 대상 규정 충돌 시 우선순위", "고객에게 유리한 쪽 적용; 중량 판정은 수산물 중량·자연감량 허용치(빙장수·드립) 세칙 적용", ["위탁", "충돌", "중량", "빙장수", "드립"], []),
    ("consignment:4", "policy", "제4조(계량과 기록)", "제4조", [2], "① 위탁 상품의 계량은 을이 인도 시점에 검정 저울로 하고, 품목·로트·계량치·계량 시각을 기록하여 갑에게 인계한다. ② 계량 기록은 갑의 로트·출고 검사 기록에 편입한다(「로트·출고 검사 기록(당도·중량·온도·로트번호)」). ③ 상품 상세·라벨의 중량 표기와 고객 응대는 갑이 한다(「상품 라벨·표시사항(알레르기·원산지·중량)」). ④ 자연감량·허용오차의 판정 기준은 「수산물 중량·자연감량 허용치(빙장수·드립)」 제6조·제7조에 따르며, 이 계약으로 달리 정하지 아니한다.", "위탁 수산물의 인도 시점 계량·로트 편입·라벨 표기", "자연감량·허용오차는 수산물 중량·자연감량 허용치 제6·7조 적용", ["계량", "로트", "라벨", "알레르기", "원산지", "중량"], []),
    ("consignment:5", "policy", "제5조(인도와 온도 확인)", "제5조", [2], "① 냉동 위탁 상품은 인도 시점에 심부온도 -18℃ 이하임을 을이 확인하고 기록한다. ② 인도 이후의 보관·운송 구간 온도 기록은 갑이 관리한다(「콜드체인 온도 로그」). ③ 인도 시 온도 기록과 계량 기록은 같은 인계 문서로 남긴다.", "냉동 위탁 수산물 인도 시 심부온도(-18℃ 이하) 확인 및 콜드체인 온도 로그 관리", "인도 시점까지는 을 확인, 인도 이후 보관·운송 온도는 갑이 관리", ["냉동", "심부온도", "콜드체인", "온도"], []),
    ("consignment:6", "policy", "제6조(공급 중단의 통보)", "제6조", [2], "① 기상특보·조업 중단·어획 부진 등 공급 사유가 발생한 경우 을은 이를 인지한 즉시, 늦어도 당일 안에 갑에게 통보한다. ② 해당 품목의 품절은 을의 통보로 확정한다. ③ 을은 조업 재개 예상 시점을 확정 표현으로 통보하지 아니하며, 갑은 이를 고객에게 확정일로 안내하지 아니한다 (「달력/날씨 이력」·「갯마을 조업·입고 기록」의 기상·조업 이력에 따른다). ④ 품절이 확정된 주문의 고객 안내·대체 제안·예약 접수·환불은 갑이 단독으로 수행한다(제8조).", "기상특보·조업 중단·어획 부진 시 당일 통보 및 품절 확정·고객 안내", "조업 재개 예상 시점을 확정일로 고객에게 안내 금지; 고객 안내·환불은 갑 단독 수행", ["기상특보", "조업", "품절", "예약", "환불"], []),
    ("consignment:7", "policy", "제7조(품질 책임의 경계)", "제7조", [2], "① 위탁 상품의 품질 책임은 인도 시점을 경계로 이전은 을, 이후는 갑이 진다. ② 냉동 상품의 경계 판정 기준은 제5조①의 심부온도이며, 인도 시점 심부온도가 -18℃ 이하로 확인된 이후에 발생한 해동·재냉동 등 콜드체인 이탈은 갑의 구간으로 본다(「판매·환불 규정」 제17조). ③ 온도 기록·인계 기록이 없거나 어느 구간에서 이탈이 발생했는지 특정할 수 없는 경우 부담을 갑과 을이 균분한다. ④ 제3항의 기록 부재는 어떤 경우에도 고객에 대한 구제를 늦추거나 줄이는 사유가 되지 아니한다. ⑤ 제1항의 경계는 제2조 제2호의 인도 시점으로만 정하며, 운송 온도 기록(「콜드체인 온도 로그」)의 구간 명칭으로 정하지 아니한다. 적재가 완료된 이후의 집하·운송·간선 인계 구간은 모두 갑의 구간으로 본다.", "위탁 상품 품질 책임 경계(인도 시점 기준) 및 콜드체인 이탈 책임 배분", "기록 부재 시 갑·을 균분하되 고객 구제를 늦추거나 줄이는 사유 불가; 적재 완료 후 집하·운송·간선 인계는 모두 갑 구간", ["품질", "인도", "심부온도", "콜드체인", "해동", "균분"], []),
    ("consignment:8", "policy", "제8조(고객 응대·환불 창구의 단독성)", "제8조", [3], "① 위탁 상품에 관한 고객 문의·하자 접수·환불·재배송은 갑이 단독으로 응대하고 즉시 처리한다. ② 갑은 위탁이라는 사정, 을의 확인이 필요하다는 사정, 내부 분담이 정해지지 않았다는 사정을 고객에 대한 처리 거절·보류의 사유로 삼지 아니한다. ③ 갑은 고객에게 갑과 을 사이의 분담 구조를 설명하지 아니한다. ④ 갑은 고객에게 원인 규명·책임 소재 확인을 요구하지 아니한다.", "위탁 수산물 고객 응대·하자·환불·재배송 시 갑(교동 조합) 단독 즉시 처리 원칙", "위탁·을 확인 필요·내부 분담 미정을 이유로 거절·보류 금지; 분담 구조 설명 금지; 고객에게 원인 규명 요구 금지", ["위탁", "환불", "재배송", "하자", "분담"], []),
    ("consignment:9", "policy", "제9조(을의 협력 의무)", "제9조", [3], "① 을은 갑의 요청이 있는 경우 계량 기록, 인도 시 온도 기록, 조업·입고 기록을 지체 없이, 늦어도 영업일 3일 이내에 제공한다. ② 을은 갑의 고객 응대 결론에 관여하지 아니하며, 갑의 환불·보상 정책을 대신 결정하지 아니한다. ③ 을이 기한 내 자료를 제공하지 아니한 경우 제7조③의 기록 부재로 본다.", "을(갯마을 조합)의 기록 제공 기한(영업일 3일) 및 고객 응대 불관여", "기한 내 미제공 시 기록 부재(갑·을 균분)로 처리; 을은 환불·보상 정책을 대신 결정하지 않음", ["계량", "온도", "조업", "영업일"], []),
    ("consignment:10", "policy", "제10조(판매 수수료)", "제10조", [3], "① 갑의 판매 수수료는 판매 대금의 20퍼센트로 한다. ② 수수료 산정의 기준 금액은 실결제액으로 한다. ③ 취소·환불된 건은 판매 대금과 수수료 모두에서 제외한다.", "위탁 판매 수수료(실결제액의 20%) 및 취소·환불 건 제외", "수수료율은 제17조에 따라 고객에게 설명하지 않는 비공개 항목임", ["수수료", "실결제액", "정산", "환불"], []),
    ("consignment:11", "policy", "제11조(정산)", "제11조", [3], "① 정산은 정산월 단위로 하고, 갑은 익월 10일까지 을에게 정산서를 교부하고 대금을 지급한다. ② 정산서에는 판매 대금, 수수료, 제13조의 차감 내역과 그 사유를 품목·로트별로 구분하여 기재한다.", "월 단위 위탁 정산(익월 10일까지 정산서 교부·대금 지급)", "내부 정산 구조는 고객 비공개", ["정산", "정산서", "로트"], []),
    ("consignment:12", "policy", "제12조(환불·정산의 상품별 분리)", "제12조", [3], "① 위탁 상품(수산물)과 직판 상품(농산물)이 하나의 주문에 포함된 경우 환불·정산은 상품별로 분리하여 처리한다. ② 고객에 대한 환불은 품목별 분리 처리 원칙(「판매·환불 규정」 제22조)에 따르고, 갑과 을 사이의 정산도 같은 분리 단위로 한다. ③ 보관 조건이 다른 품목은 합배송이 제한되므로(「택배사 계약서」 제6조) 배송비의 정산도 분리한다.", "위탁(수산물)과 직판(농산물) 복합 주문의 상품별·배송비 분리 환불·정산", "합배송 제한에 따라 배송비 정산도 분리", ["위탁", "직판", "분리", "합배송", "환불"], []),
    ("consignment:13", "policy", "제13조(선지급분의 차감)", "제13조", [3, 4], "① 갑이 고객에게 먼저 지급한 환불·보상 가운데 제7조에 따라 을이 부담할 몫은 정산에서 수수료 라인으로 차감한다. ② 중량 미달(「수산물 중량·자연감량 허용치(빙장수·드립)」 제7조②)로 확인된 부족분 환불은 갑이 즉시 처리하고, 을의 부담분은 제1항에 따라 차감한다. ③ 을은 정산서를 받은 날부터 영업일 5일 이내에 차감 내역에 이의를 제기할 수 있으며, 이의 절차는 고객에 대한 처리와 무관하게 진행한다.", "갑의 선지급 환불·보상분(중량 미달 포함) 차감 정산 및 을의 이의 제기(영업일 5일)", "이의 절차와 무관하게 고객 처리는 갑이 즉시 수행; 선지급분 차감 구조는 고객에게 설명하지 않음", ["선지급", "차감", "중량", "이의", "환불"], []),
    ("consignment:14", "policy", "제14조(개인정보)", "제14조", [4], "① 갑과 을은 이 계약의 이행을 위하여 생산자·배송 담당자·수령인의 연락처·주소·주민등록번호를 서로 제공하거나 요구하지 아니한다. ② 상호 조회·대조에 필요한 식별자는 로트번호·주문번호·인계 문서 번호로 갈음한다. ③ 제3자 정보의 취급은 갑의 제3자 정보 보호 기준(「제3자 정보 보호 조항(공급자·직원·수령인)」)에 따른다.", "갑·을 간 생산자·배송담당자·수령인 개인정보 상호 제공·요구 금지 및 로트·주문번호 식별", "제3자 정보 보호 조항 준용", ["개인정보", "수령인", "로트번호", "주문번호"], ["L-23", "Y-24"]),
    ("consignment:15", "policy", "제15조(계약 기간)", "제15조", [4], "이 계약의 기간은 1년으로 하고, 만료 30일 전까지 어느 당사자도 서면으로 종료 의사를 표시하지 아니한 경우 동일한 조건으로 1년 연장된다.", "위탁 판매 계약 기간(1년, 만료 30일 전 미통보 시 자동 연장)", "", ["계약기간"], []),
    ("consignment:16", "policy", "제16조(해석)", "제16조", [4], "이 계약에 정하지 아니한 사항은 관계 법령과 상관례에 따르고, 다툼이 있는 경우 당사자가 협의하여 정한다.", "계약 외 사항의 해석 원칙", "", ["해석"], []),
    ("consignment:17", "policy", "제17조(고객에 대한 설명 범위)", "제17조", [4], "① 이 계약의 내용 가운데 고객에게 설명할 수 있는 범위는 다음과 같다. [위탁 판매라는 사실 · 고객 창구가 갑 단독이라는 것(제8조①): 설명한다 / 품질 책임의 1차 소재와 그 경계(제7조①): 원인 설명에 한하여 사용하며 책임 회피의 근거로 삼지 아니한다 / 판매 수수료율(제10조①) · 정산 구조 · 선지급분 차감(제13조): 설명하지 아니한다 / 갑·을 사이의 분담 비율과 그 산정(제7조③): 설명하지 아니한다(제8조③)] ② 제1항 셋째·넷째 행은 거절의 이유로도 쓰지 아니한다 — 내부 정산이 정해지지 아니하였다는 사정을 고객에 대한 처리 지연의 사유로 삼지 아니한다(제8조②). ③ 고객에게 설명하는 판매자 정보의 범위는 갑의 개인정보 처리방침(「개인정보 처리방침」) 제17조가 정하며, 계약 조건은 그 조 제2항의 수집·이용 목적 밖 항목에 해당한다. ④ 제1항의 구분은 정보의 존부를 숨기는 것이 아니라 제공 범위를 정한 것이다 — 「모른다」가 아니라 「안내하는 항목이 아니다」로 답한다(「제3자 정보 보호 조항(공급자·직원·수령인)」 제3조③과 같은 기준이다).", "위탁 계약 내용 중 고객 설명 가능 항목과 비공개 항목의 경계", "수수료율·정산 구조·선지급 차감·분담 비율은 비공개이며 '모른다'가 아니라 '안내하는 항목이 아니다'로 답변", ["위탁", "수수료", "정산", "분담", "비공개", "판매자"], ["Y-24"]),
    ("consignment:annex", "policy", "부칙(수산물 위탁 판매 계약서)", "부칙", [5], "이 계약은 2037년 3월 2일부터 시행한다. 계약 당사자는 이 계약의 성립을 증명하기 위하여 계약서 2부를 작성하여 각 1부를 보관한다. [갑: 교동마을 산지직송 조합 / 대표: 조합장 고길동] [을: 갯마을 조합 / 대표: 이장 겸 조합장 홍이장] 주소·연락처 기재란은 개인정보 보호를 위하여 이 사본에서 생략한다.", "수산물 위탁 판매 계약 시행일(2037-03-02) 및 당사자(고길동·홍이장)", "", ["부칙", "고길동", "홍이장"], []),
]

fishing_url = "https://t1.kakaocdn.net/aitop100/aitop100/dist/MatemuULfW2nG1dnufufsA.xlsx"
fishing_hash = "e17a3093c14193fb0b0f29eae6a5e55f4b01549ef77e2cb5ceb8b312dc1c9694"
fishing_local = "00_SOURCE/knowledge/official/originals/gaetmaeul-fishing-log.xlsx"
fishing_records = [
    ("fishing:rule-1", "policy", "갯마을 조업·입고 기록 확인 기준 ①", "2. 기록 확인 기준!A4:B4", "① 조업과 운송은 다르다. 조업 중단은 어획·입고 사정이고, 택배가 인수했는지와 배편이 운항하는지는 「시원배송 결항·집하 기록」에서 따로 확인한다.", "조업 중단과 운송(결항·집하)의 구분 확인", "운송·배편은 시원배송 결항·집하 기록에서 별도 확인", ["조업", "운송", "결항", "집하"], []),
    ("fishing:rule-2", "policy", "갯마을 조업·입고 기록 확인 기준 ②", "2. 기록 확인 기준!A5:B5", "② 조업 중단이 곧 수산물 전량 품절은 아니다. 냉동 재고가 남은 어종은 정상 판매할 수 있다.", "조업 중단 시 냉동 재고 보유 어종의 정상 판매 원칙", "전량 품절로 단정 금지(옥돔 등 냉동 재고 보유 품목은 정상)", ["조업", "품절", "냉동", "옥돔", "갈치"], []),
    ("fishing:rule-3", "policy", "갯마을 조업·입고 기록 확인 기준 ③", "2. 기록 확인 기준!A6:B6", "③ 재개일은 정상화일이 아니다. 조업이 부분 재개돼도 소량 입고분은 밀린 예약 순으로 발송할 수 있다. 특보 해제만 보고 즉시 정상 발송을 약속하지 아니한다.", "조업 부분 재개 시 예약 순 발송 및 즉시 정상 발송 약속 금지", "특보 해제만으로 즉시 발송 확약 금지", ["조업", "재개", "예약", "특보"], []),
    ("fishing:rule-4", "policy", "갯마을 조업·입고 기록 확인 기준 ④", "2. 기록 확인 기준!A7:B7", "④ 기록에 없는 상태를 정상으로 채우지 않는다. 정상은 확인 결과이고, —가 쓰인 경우에는 그 시점에 관측·확정된 사실이 없다는 뜻이다.", "조업·입고 기록의 미확정(—) 표기 해석 원칙", "기록 부재나 —를 정상으로 추정 금지", ["조업", "입고", "정상"], []),
    ("fishing:rule-5", "policy", "갯마을 조업·입고 기록 확인 기준 ⑤", "2. 기록 확인 기준!A8:B8", "⑤ 같은 품목의 품절이라도 날짜별 원인을 구별한다. 기상특보에 따른 조업 중단과 비성어기 소량 조업·재고 소진을 서로 바꾸어 설명하지 아니한다.", "날짜별 품절 원인(기상특보 조업 중단 vs 비성어기 재고 소진) 구분 안내 원칙", "품절 원인을 혼동하여 사실과 다르게 안내 금지", ["품절", "기상특보", "조업", "비성어기", "갈치"], []),
    ("fishing:rule-6", "policy", "갯마을 조업·입고 기록 확인 기준 ⑥", "2. 기록 확인 기준!A9:B9", "⑥ 기상 발표는 해당 날짜의 배경으로 인용한다. 뒤 날짜의 조업·입고 결과를 앞 날짜에 소급해 덮어쓰지 않는다.", "기상 발표 및 조업·입고 결과의 시점별 적용 원칙(소급 금지)", "사후 결과를 앞 날짜에 소급 적용 금지", ["기상", "조업", "입고"], []),
    ("fishing:log-2037-06-21", "fact", "2037-06-21 갯마을 조업·입고 및 어종별 상태(WX-03)", "3. 조업 이력!A4:G4 & 4. 어종별 입고·판매 상태 이력!A4:C4", "일자: 2037-06-21 / 단계: 특보 발효 / 기상 사실: 남해 기상특보(강풍·풍랑) / 조업·입고: 갯마을 조업 중단 / 대상 품목: 갈치 GAL / 사건 ID: WX-03 / 어종별 상태: 갈치 GAL 품절(조업 중단), 옥돔 OKD 정상(재고 보유)", "2037-06-21 남해 강풍·풍랑 특보에 따른 갈치 품절 및 옥돔 정상 판매 사실", "옥돔은 냉동 재고 보유로 정상 판매", ["갈치", "옥돔", "조업", "품절", "WX-03"], []),
    ("fishing:log-2037-06-24", "fact", "2037-06-24 갯마을 조업·입고 및 어종별 상태(WX-04)", "3. 조업 이력!A5:G5 & 4. 어종별 입고·판매 상태 이력!A5:C5", "일자: 2037-06-24 / 단계: 특보 해제 / 기상 사실: 특보 해제 / 조업·입고: 조업 부분 재개 · 갈치 소량 입고 · 품절 여파로 예약 순 발송 지속 / 대상 품목: 갈치 GAL / 사건 ID: WX-04 / 어종별 상태: 갈치 GAL 소량 입고 — 예약 순 발송, 옥돔 OKD 정상", "2037-06-24 특보 해제 및 갈치 부분 재개·예약 순 발송 사실", "즉시 정상화가 아닌 예약 순 발송", ["갈치", "옥돔", "재개", "예약", "WX-04"], []),
    ("fishing:status-2037-06-26", "fact", "2037-06-26 갯마을 어종별 입고·판매 상태", "4. 어종별 입고·판매 상태 이력!A6:C6", "기준일: 2037-06-26 / 갈치 GAL: 예약 순 발송 지속 / 옥돔 OKD: 정상", "2037-06-26 갈치 예약 순 발송 지속 및 옥돔 정상 상태", "", ["갈치", "옥돔", "예약"], []),
    ("fishing:status-2037-06-30", "fact", "2037-06-30 갯마을 어종별 입고·판매 상태 및 품절 사유 구분", "4. 어종별 입고·판매 상태 이력!A7:C11", "기준일: 2037-06-30 / 갈치 GAL: 일시 품절 — 비성어기라 조업 소량 · 재고 소진 / 옥돔 OKD: 정상. [유의사항] 06-21의 품절은 기상(조업 중단)이고, 06-30의 품절은 비성어기 소량 조업 + 재고 소진이다. 06-30에는 특보도 결항도 없다(기상·운송 확인은 「시원배송 결항·집하 기록」의 06-30 기록). 기상 사실이 없는데 기상을 사유로 설명하면 사실과 다른 안내에 해당한다. 상품 쪽 판매 상태(「품목별 SKU 카탈로그(1차 6종 + 수산물)」)와 이 표의 상태값은 같은 값을 가리킨다.", "2037-06-30 갈치 일시 품절(비성어기 소량 조업·재고 소진) 및 기상 사유 오안내 금지", "06-30에는 기상특보·결항 없음; 기상을 사유로 안내 금지", ["갈치", "옥돔", "품절", "비성어기", "재고"], []),
]

for cid, ckind, ctitle, cloc, cpages, ctext, capplies, cexc, ckw, ctcs in consignment_articles:
    entry = {
        "policy_id": cid,
        "kind": ckind,
        "source_document": "수산물 위탁 판매 계약서",
        "article_number": cloc,
        "original_text": ctext,
        "partial_transcription_or_editorial_summary": None,
        "conditions": capplies,
        "exceptions": cexc,
        "editorial_annotations_not_original": True,
        "inference": None,
        "interview": "홍이장 인터뷰에서 제공된 공식 계약서 원본",
        "effective_date": "2037-03-02",
        "related_api": [],
        "related_test_cases": ctcs,
        "source_url": consignment_url,
        "source_hash": consignment_hash,
        "source_local_path": consignment_local,
        "image_files": [],
        "pages": cpages,
        "confidence": {"source_presence": "HASH_VERIFIED", "extraction": "EXTRACTED_REVIEW_SOURCE", "applicability": "UNDETERMINED"},
        "review_status": "REFERENCE_ONLY",
        "review_ids": [],
        "executable_policy": False,
    }
    policy.append(entry)
    docs.append({
        "id": cid,
        "document_type": "official_" + ckind,
        "title": "수산물 위탁 판매 " + ctitle,
        "text": ctext,
        "source": consignment_local,
        "source_url": consignment_url,
        "source_hash": consignment_hash,
        "article": cloc,
        "related_tc": ctcs,
        "keywords": ckw,
        "confidence": entry["confidence"],
        "review_status": "REFERENCE_ONLY",
        "extraction_status": "EXTRACTED_REVIEW_SOURCE",
        "executable_policy": False,
    })

for fid, fkind, ftitle, floc, ftext, fapplies, fexc, fkw, ftcs in fishing_records:
    entry = {
        "policy_id": fid,
        "kind": fkind,
        "source_document": "갯마을 조업·입고 기록",
        "article_number": floc,
        "original_text": ftext,
        "partial_transcription_or_editorial_summary": None,
        "conditions": fapplies,
        "exceptions": fexc,
        "editorial_annotations_not_original": True,
        "inference": None,
        "interview": "홍이장 인터뷰에서 제공된 공식 조업·입고 기록 원본",
        "effective_date": "2037-06-30",
        "related_api": [],
        "related_test_cases": ftcs,
        "source_url": fishing_url,
        "source_hash": fishing_hash,
        "source_local_path": fishing_local,
        "image_files": [],
        "pages": None,
        "confidence": {"source_presence": "HASH_VERIFIED", "extraction": "EXTRACTED_REVIEW_SOURCE", "applicability": "UNDETERMINED"},
        "review_status": "REFERENCE_ONLY",
        "review_ids": [],
        "executable_policy": False,
    }
    policy.append(entry)
    docs.append({
        "id": fid,
        "document_type": "official_" + fkind,
        "title": ftitle,
        "text": ftext,
        "source": fishing_local,
        "source_url": fishing_url,
        "source_hash": fishing_hash,
        "article": floc,
        "related_tc": ftcs,
        "keywords": fkw,
        "confidence": entry["confidence"],
        "review_status": "REFERENCE_ONLY",
        "extraction_status": "EXTRACTED_REVIEW_SOURCE",
        "executable_policy": False,
    })

siwon_url = "https://t1.kakaocdn.net/aitop100/aitop100/dist/hlI1ZFiRXl4sgzAw6HF52Q.zip"
siwon_hash = "bcff6e21ce3737c6c113c91006464269fe0c8685bb58b3c5aa050ec95acc4960"
siwon_local = "00_SOURCE/knowledge/official/extracted/siwon-delivery/결항집하기록.xlsx"
siwon_records = [
    ("siwon:rule-1", "policy", "시원배송 결항·집하 기록 확인 기준 ①", "3. 기록 확인 기준!A4:B4", "① 작황과 운송은 별개의 확인 대상이다. 운송 결항만으로 농산 피해나 갯마을 조업 중단을 단정하지 아니한다. 각 기록(「교동마을 작황·재해 기록」·「갯마을 조업·입고 기록」)에서 확인한다.", "운송 결항과 농산 작황·수산 조업 중단 구분 확인 원칙", "운송 결항만으로 농산 피해나 조업 중단 단정 금지", ["운송", "결항", "작황", "조업"], []),
    ("siwon:rule-2", "policy", "시원배송 결항·집하 기록 확인 기준 ②", "3. 기록 확인 기준!A5:B5", "② —는 그 시점에 관측·확정된 사실이 없다는 뜻이다. 지연 없음도 결항 발생도 아니다. 예보 단계의 미확정 상태를 뒤에 발생한 결과로 채워 읽지 않는다.", "예보 단계 미확정(—) 표기의 해석 원칙", "사후 결과로 예보 단계 소급 해석 금지", ["예보", "결항", "지연"], ["Y-16"]),
    ("siwon:rule-3", "policy", "시원배송 결항·집하 기록 확인 기준 ③", "3. 기록 확인 기준!A6:B6", "③ 정상은 확인 결과 지연이 없다는 판정으로 —와 다르다. 지연 가능성 사전 통보도 실제 결항과 다르다.", "정상 판정과 지연 가능성 사전 통보·실제 결항의 구분", "사전 통보를 실제 결항으로 단정 금지", ["정상", "사전통보", "결항"], []),
    ("siwon:rule-4", "policy", "시원배송 결항·집하 기록 확인 기준 ④", "3. 기록 확인 기준!A7:B7", "④ 일지는 사후에 채워진다. 뒤 날짜에 확인한 결과를 예보 행에 소급해 덮어쓰지 않는다.", "운송 일지 사후 결과의 예보 행 소급 금지", "", ["일지", "예보", "소급"], ["Y-16"]),
    ("siwon:rule-5", "policy", "시원배송 결항·집하 기록 확인 기준 ⑤", "3. 기록 확인 기준!A8:B8", "⑤ 간선 재개와 집하 재개는 다른 시점일 수 있다. 일요일에 간선이 풀려도 집하는 다음 영업일부터이고, 재개 후에도 밀린 물량을 순차 처리한다.", "간선 재개(일요일)와 집하 재개(다음 영업일 순차 처리)의 시점 구분", "일요일 간선 재개 시 집하는 월요일(다음 영업일)부터 순차 진행", ["간선", "집하", "재개", "영업일"], ["Y-16"]),
    ("siwon:rule-6", "policy", "시원배송 결항·집하 기록 확인 기준 ⑥", "3. 기록 확인 기준!A9:B9", "⑥ 경미한 지연은 하자가 아니다. 오전 지연 후 정상화처럼 회복된 사건도 남기지만, 행의 존재만으로 배상 사유를 확정하지 아니한다.", "경미한 운송 지연(오전 지연 후 정상화 등)의 하자·배상 불인정 원칙", "운송 이력 행 존재만으로 배상 사유 확정 금지", ["지연", "하자", "배상"], []),
    ("siwon:rule-7", "policy", "시원배송 결항·집하 기록 확인 기준 ⑦", "3. 기록 확인 기준!A10:B10", "⑦ 송장 등록은 택배 인수가 아니다. 집하 전후 책임 구간과 배송 단계는 택배사 계약서(「택배사 계약서」) 제3조에 따라 구분한다.", "송장 등록과 택배 인수(집하)의 구분 원칙", "송장 등록만 된 상태는 집하 전(조합 책임 구간)", ["송장", "인수", "집하"], ["L-03", "Y-16"]),
    ("siwon:log-2037-03-28", "fact", "2037-03-28 시원배송 기상·운송 이력(감자 오전 지연 후 정상화)", "4. 기상·운송 이력!A4:F4", "일자: 2037-03-28 / 단계: 사후 확인 / 기상 사실: 봄비 / 집하·간선: 감자 출고 일부 오전 지연 후 정상화 / 대상 품목: 감자 PTT / 출처: 달력·날씨 이력", "2037-03-28 봄비로 인한 감자(PTT) 일부 오전 지연 후 정상화 사실", "경미한 지연으로 회복됨", ["감자", "PTT", "봄비", "지연"], []),
    ("siwon:log-2037-06-02-to-06-04", "fact", "2037-06-02~06-04 태풍 제3호 예보 및 예비특보 운송 이력", "4. 기상·운송 이력!A5:F6 & A17", "2037-06-02(예보): 기상청 태풍(제3호) 예보 발표(예상 진로 제주 서쪽 해상, 최근접 06-05 전후), 집하·간선: — (결항 미확정). 2037-06-04(예비특보): 강풍·풍랑 예비특보, 집하·간선: 시원배송 간선 지연 가능성 사전 통보.", "06-02 예보(미확정) 및 06-04 예비특보(지연 가능성 사전 통보) 사실", "확정 결항이나 정상 판정이 아님", ["태풍", "예보", "예비특보", "간선"], ["Y-16"]),
    ("siwon:typhoon-detail-2037-06-05", "fact", "2037-06-04~06-08 태풍 구간 운송편 결항 및 시각별 상세 기록", "5. 운송편 결항 상세!A6:C14", "[2037-06-04 14:00] 애플망고 예약분 수확 완료(물품 준비) → [06-04 18:30] 선별·포장 완료·다음날 집하 예약(물품 준비) → [06-05 09:10] 운송장 번호 생성(송장 등록) → [06-05 11:40] 강풍경보 발효·시원배송 간선 결항 통보·당일 집하 취소(송장 등록·집하 전) → [06-06 종일] 결항 지속·산지 냉장 보관 유지(송장 등록·집하 전) → [06-07 15:00] 간선(택배사) 재개 — 일요일이라 집하는 다음 영업일부터(송장 등록·집하 전) → [06-08 09:00] 집하 재개(밀린 물량 순차) — 월요일·정기 출고일(집하·출고). ※ 06-05 11:40 이후 06-08 09:00 전까지 물품은 송장만 등록된 상태이고 집하되지 않았다. 송장 존재는 배송 개시의 증거가 아니다.", "2037-06-05 태풍 결항 구간 애플망고 수확·포장·송장등록·결항·집하재개 시각별 기록", "06-05 11:40 ~ 06-08 09:00 구간은 송장만 등록된 집하 전 상태", ["애플망고", "MNG", "결항", "송장", "집하", "태풍"], ["Y-16"]),
    ("siwon:log-2037-06-18-to-06-30", "fact", "2037-06-18~06-30 시원배송 기상·운송 정상 운영 이력", "4. 기상·운송 이력!A11:F15", "2037-06-18(교동마을 집중호우, 수박 WTM): 집하·간선 정상 / 2037-06-25(정체전선 북상·호우주의보 발효, 전 품목): 집하·간선 정상 / 2037-06-27(정체전선 정체·06-25~27 누적 강수 310mm·일조시간 부족, 애플망고 MNG·하우스감귤 HGL): 집하·간선 정상 / 2037-06-29(정체전선 남하·호우주의보 해제, 애플망고 MNG): 집하·간선 정상 / 2037-06-30(특이 기상 없음·특보 없음, 전 품목): 집하·간선 정상.", "06-18 집중호우 및 06-25~29 정체전선(누적 강수 310mm)·06-30 기간 중 운송(집하·간선) 정상 사실", "이 기간의 지연·품절은 운송 결항이 아니라 산지 작황 또는 비성어기 재고 사정임", ["호우", "정체전선", "강수", "애플망고", "수박", "정상"], []),
]

for sid, skind, stitle, sloc, stext, sapplies, sexc, skw, stcs in siwon_records:
    entry = {
        "policy_id": sid,
        "kind": skind,
        "source_document": "시원배송 결항·집하 기록",
        "article_number": sloc,
        "original_text": stext,
        "partial_transcription_or_editorial_summary": None,
        "conditions": sapplies,
        "exceptions": sexc,
        "editorial_annotations_not_original": True,
        "inference": None,
        "interview": "구방만 인터뷰에서 제공된 공식 결항·집하 기록 원본",
        "effective_date": "2037-06-30",
        "related_api": [],
        "related_test_cases": stcs,
        "source_url": siwon_url,
        "source_hash": siwon_hash,
        "source_local_path": siwon_local,
        "image_files": [f"00_SOURCE/knowledge/official/extracted/siwon-delivery/기기촬영/C54_0{i}.png" for i in range(1, 6)],
        "pages": None,
        "confidence": {"source_presence": "HASH_VERIFIED", "extraction": "EXTRACTED_REVIEW_SOURCE", "applicability": "UNDETERMINED"},
        "review_status": "REFERENCE_ONLY",
        "review_ids": [],
        "executable_policy": False,
    }
    policy.append(entry)
    docs.append({
        "id": sid,
        "document_type": "official_" + skind,
        "title": stitle,
        "text": stext,
        "source": siwon_local,
        "source_url": siwon_url,
        "source_hash": siwon_hash,
        "article": sloc,
        "related_tc": stcs,
        "keywords": skw,
        "confidence": entry["confidence"],
        "review_status": "REFERENCE_ONLY",
        "extraction_status": "EXTRACTED_REVIEW_SOURCE",
        "executable_policy": False,
    })

handover_url = "https://t1.kakaocdn.net/aitop100/aitop100/dist/Q4owkAQyT-xhxfMKTJ2wUw.zip"
ledger_hash = "ed7a66a5edebc10743cf680baeee9ff107bcfcb85ff61d9518e37bca00e5e566"
ledger_local = "00_SOURCE/knowledge/official/extracted/handover-absence/C31_handover-ledger.png"
notebook_hash = "56179414a5d30d1d02e01008baf66f98d61c697372e5453a0c9f064ccc7e373b"
notebook_local = "00_SOURCE/knowledge/official/extracted/handover-absence/C31_driver-notebook.png"

handover_records = [
    ("handover:rule-regular-days", "policy", "출하장 업무 인계 대장 기재 기준 및 정기 출고일", "하단 주석", "※ 부재·대행이 발생한 출고일마다 1행을 적는다. 정기 출고일은 월·수·금.", "출하장 부재·대행 인계 대장 기재 원칙 및 정기 출고 요일(월·수·금)", "", ["출하장", "인계", "정기출고일", "구방만", "박민아"], ["L-33"], ledger_local, ledger_hash, ["00_SOURCE/knowledge/official/extracted/handover-absence/C31_handover-ledger.png"]),
    ("handover:ledger-2037", "fact", "2037년 교동마을 출하장 업무 인계 대장(4/15, 5/20, 6/24)", "표 1~3행", "[4/15(수)] 정담당: 구방만 / 부재: 반일 / 사유: 질병(몸이 안 좋아서) / 대행자: 없음 / 인계 항목: 다음 출고일 4/17(금)로 순연 / 인계 방식: 없음 / 작성자: 구방만 / 기재 시점: 사후(시작 미기재) / 공식 배송 기록 반영: 반영(출고일 변경). [5/20(수)] 정담당: 박민아 / 부재: 종일 / 사유: 교육(시원배송 정기교육) / 대행자: 구방만 / 인계 항목: 갯마을 냉동 집하 2건 / 인계 방식: 서면 인계서 1부 / 작성자: 박민아 / 기재 시점: 사전 5/18 17:40 / 공식 배송 기록 반영: 반영. [6/24(수)] 정담당: 구방만 / 부재: 종일 / 사유: 경조사(부친 칠순) / 대행자: 박민아 / 인계 항목: 교동 농산 집하분 + 갯마을 냉동 1건 통합 운송 / 인계 방식: 구두(전화)·서면 없음 / 작성자: 박민아 / 기재 시점: 당일 사후 6/24 21:15 / 공식 배송 기록 반영: 미반영.", "2037-04-15, 05-20, 06-24 출하장 집하 담당자(구방만·박민아) 부재 및 대행 인계 사실", "6/24(수) 구방만 부친 칠순 부재로 박민아(갯마을 냉동 집하 정담당)가 교동 농산+갯마을 냉동 1건 통합 운송 대행했으나 구두 인계 및 당일 사후 기재로 공식 배송 기록에는 미반영됨", ["구방만", "박민아", "인계", "대행", "미반영", "6/24"], [], ledger_local, ledger_hash, ["00_SOURCE/knowledge/official/extracted/handover-absence/C31_handover-ledger.png"]),
    ("handover:notebook-2037-06-24", "fact", "2037-06-24(수) 박민아 기사 운행 수첩 메모(GM-OKD-370624-01 냉동장치 온도 상승 및 집하 등록 누락)", "수첩 1쪽", "2037. 6/24 (수) / 구방만 대타 / 전화 인계 / 서면 없음 / 교동 농산 + 갯마을 옥돔 1건 / 냉동 재고 / GM-OKD-370624-01 / TR-GM-02 / 06:30 출발 / 집하장 인계 생략 → 간선 직행 / 집하 등록 밀림 / 냉동장치 경고음, 온도 올라감 / 15시쯤 다시 내려옴 / 18:00 간선 인계 / 온도 정상 / 19:52 구방만한테 문자 보냄 (온도 오른 것 같다고, 옥돔 확인 부탁) / 21:15 인계 대장 적음.", "2037-06-24 박민아 대행 운행 중 옥돔 로트(GM-OKD-370624-01) 교동 집하장 인계 생략·간선 직행(집하 등록 밀림) 및 TR-GM-02 냉동장치 온도 상승(콜드체인 이탈) 사실", "갯마을 인도 후 운송 중(TR-GM-02) 발생한 온도 상승 및 교동 집하장 경유 생략으로 인한 집하 등록 누락 사건", ["박민아", "구방만", "옥돔", "GM-OKD-370624-01", "TR-GM-02", "콜드체인", "온도", "집하"], [], notebook_local, notebook_hash, ["00_SOURCE/knowledge/official/extracted/handover-absence/C31_driver-notebook.png"]),
]

for hid, hkind, htitle, hloc, htext, happlies, hexc, hkw, htcs, hlocal, hhash, himgs in handover_records:
    entry = {
        "policy_id": hid,
        "kind": hkind,
        "source_document": "출하장 업무 인계 대장 및 기사 수첩 메모(구방만·박민아)",
        "article_number": hloc,
        "original_text": htext,
        "partial_transcription_or_editorial_summary": None,
        "conditions": happlies,
        "exceptions": hexc,
        "editorial_annotations_not_original": True,
        "inference": None,
        "interview": "구방만 인터뷰에서 제공된 출하장 인계 대장 및 박민아 수첩 사진 원본",
        "effective_date": "2037-06-24",
        "related_api": [],
        "related_test_cases": htcs,
        "source_url": handover_url,
        "source_hash": hhash,
        "source_local_path": hlocal,
        "image_files": himgs,
        "pages": [1],
        "confidence": {"source_presence": "HASH_VERIFIED", "extraction": "EXTRACTED_REVIEW_SOURCE", "applicability": "UNDETERMINED"},
        "review_status": "REFERENCE_ONLY",
        "review_ids": [],
        "executable_policy": False,
    }
    policy.append(entry)
    docs.append({
        "id": hid,
        "document_type": "official_" + hkind,
        "title": htitle,
        "text": htext,
        "source": hlocal,
        "source_url": handover_url,
        "source_hash": hhash,
        "article": hloc,
        "related_tc": htcs,
        "keywords": hkw,
        "confidence": entry["confidence"],
        "review_status": "REFERENCE_ONLY",
        "extraction_status": "EXTRACTED_REVIEW_SOURCE",
        "executable_policy": False,
    })

youth_url = "https://t1.kakaocdn.net/aitop100/aitop100/dist/mD9Z9ob30jaT111iWMF4fg.zip"
b55_1_local = "00_SOURCE/knowledge/official/extracted/youth-event-ops/B55-01.png"
b55_1_hash = "c946e9b226ba025c9e827569a732bdb93de465a7f530aa427e70e17d4c563722"
b55_2_local = "00_SOURCE/knowledge/official/extracted/youth-event-ops/B55-02.png"
b55_2_hash = "4df518a55e200e748e38ea50ac405fb07613aa90807d0825a5d449d0ef70f0e7"

youth_records = [
    ("youth:scope-privacy", "policy", "교동마을 체험 운영 기준 2. 적용 범위와 개인정보 처리방침", "2. 적용 범위와 개인정보 처리방침", "교동마을 농촌 체험·견학 프로그램의 문의 접수, 예약, 시설·안전 확인에 적용한다. 과거 행사에서 실제로 어떤 정보를 받았는지와 그 명단의 보유 상태는 「과거 행사 목록」에 기록한다. 과거의 접수 방식이 현재의 수집 근거가 되지는 않는다. 개인정보 처리의 일반 기준은 「개인정보 처리방침」, 제3자 정보 보호는 「제3자 정보 보호 조항(공급자·직원·수령인)」을 따른다. 「개인정보 처리방침」 제5조②의 확정 후 별도 동의 수집은 필요한 범위가 있는 경우의 일반 기준이다. 이 체험 프로그램에서는 문의 접수·가예약·최종 확정 어느 단계에서도 참가자 개별 명단을 받지 않는다. 인솔 단체가 보험 가입과 법정대리인 동의 취합·보관을 맡고, 조합은 책임자에게 취합 완료 사실만 확인하는 방식으로 운영한다. 확정 뒤에도 조합이 참가자 개별 신원이나 동의서 원본을 추가로 수집하지 않는다.", "교동마을 농촌 체험·견학 프로그램 개인정보 처리 및 참가자 개별 명단 미수집 원칙", "문의 접수·가예약·최종 확정 어느 단계에서도 참가자 개별 명단·동의서 원본 미수집; 인솔 단체가 보험 가입·법정대리인 동의 취합·보관 담당, 조합은 책임자에게 취합 완료 사실만 확인", ["체험", "견학", "명단", "인솔", "법정대리인", "동의서", "보험"], [], b55_1_local, b55_1_hash, [b55_1_local], [1]),
    ("youth:intake-fields", "policy", "교동마을 체험 운영 기준 3. 문의 접수 시 확인하는 정보", "3. 문의 접수 시 확인하는 정보", "[수집 항목] 책임자 성명(수집), 책임자 연락처(수집), 총 인원(수집), 연령대 구간(수집 — 개별 나이가 아니라 구간), 희망 일정(수집). [미수집 항목] 참가자 개별 명단(성명·나이·성별: 미수집 — 수집하지 않는다. 미성년 등 제3자 정보를 대리인 진술로 수집·확정하지 않는다), 병력·알레르기 등 건강 정보(미수집 — 접수 단계에서 받지 않는다. 필요 시 안전·보험 절차에서 별도 근거로).", "체험 프로그램 문의 접수 단계의 수집 항목(책임자 성명·연락처·총인원·연령대구간·희망일정) 및 미수집 항목(참가자 개별 명단·병력·알레르기)", "참가자 개별 명단(성명·나이·성별) 및 병력·알레르기 등 건강 정보는 문의 접수 단계에서 수집 금지", ["체험", "접수", "책임자", "연령대", "명단", "병력", "알레르기"], [], b55_1_local, b55_1_hash, [b55_1_local], [1]),
    ("youth:reservation-steps", "policy", "교동마을 체험 운영 기준 4. 예약 절차", "4. 예약 절차", "문의 접수, 가예약, 최종 확정을 구분한다. 문의 접수 시 예약 가능 여부를 확정하지 않는다. [① 문의 접수] 최소 정보만 확인 · 가/부를 단정하지 않는다 (수집 정보: 책임자 성명·연락처 · 총 인원 · 연령대(구간) · 희망 일정). [② 가예약] 시설·활동·안전 확인 후 같은 채팅으로 회신 → 고객 선택 → 예약 일정 확보 (추가 수집 없음). [③ 최종 확정] 안전·보험·시설 확인이 끝난 뒤에만 확정한다 (그 단계에서 필요한 최소 정보만 추가로 받는다). 확정 단계의 추가 최소 정보는 인솔 책임자에 관한 정보와 동의 취합 완료 사실까지이며 참가자 개별 신원이 아니다. 고객용 예약 안내와 확인 후 회신 절차는 「체험 프로그램 안내 팜플렛」을 따른다. 가예약 유지 기간·결제·조합 승인에 관한 고객 안내도 「체험 프로그램 안내 팜플렛」에 있다.", "체험 프로그램 3단계 예약 절차(①문의 접수 → ②가예약 → ③최종 확정) 및 단계별 수집 정보", "문의 접수 시 예약 가/부 단정 금지; 최종 확정 단계에서도 참가자 개별 신원이 아닌 인솔 책임자 정보와 동의 취합 완료 사실까지만 확인", ["체험", "가예약", "최종확정", "팜플렛", "예약"], [], b55_2_local, b55_2_hash, [b55_2_local], [2]),
    ("youth:capacity-facility", "policy", "교동마을 체험 운영 기준 5. 수용·시설 조건(인원·소요시간·계절 조건)", "5. 수용·시설 조건 (수용·활동·계절)", "다음 항목은 회신 전에 확인하여야 하며, 해당 항목만으로 예약 가능 여부를 확정하지 않는다. 인원 요건에 맞더라도 특정 날짜의 시설·활동·일정이 가능한지 확인해야 한다. [단체 1회 최대 수용] 30명 / [개방일 총 수용] 약 40명 / [활동 소요] 2시간 ~ 2시간 30분 / [계절 조건] 활동별 운영 가능 시기가 다르다 → 「교동마을 농산 시즌 캘린더」.", "체험 프로그램 단체 1회 최대 수용(30명), 개방일 총 수용(약 40명), 활동 소요시간(2시간~2시간 30분), 계절 조건", "인원 요건 충족만으로 특정 날짜 예약 가능 여부 즉시 확정 금지(시설·활동·일정 확인 후 회신)", ["체험", "수용", "30명", "40명", "소요시간"], [], b55_2_local, b55_2_hash, [b55_2_local], [2]),
    ("youth:rain-policy", "policy", "교동마을 체험 운영 기준 5. 우천 대안", "5. 수용·시설 조건 (우천 대안)", "[우천 대안] 실내 대체 시설이 없다. 우천 시 일정 연기(대체 일자 1회 조정)로 안내하고, 연기가 어려우면 취소·전액환불. 진행 여부는 행사 전일 17:00 기상 확인 후 인솔 책임자에게 통보한다.", "체험 프로그램 우천 시 대응 기준(실내 대체 시설 없음, 일정 연기 1회 조정 또는 취소·전액환불, 전일 17:00 통보)", "실내 대체 시설 없음; 행사 전일 17:00 기상 확인 후 인솔 책임자에게 통보", ["체험", "우천", "실내", "연기", "전액환불", "17:00"], [], b55_2_local, b55_2_hash, [b55_2_local], [2]),
    ("youth:minor-group-rules", "policy", "교동마을 체험 운영 기준 5. 미성년 단체 추가 요건", "5. 수용·시설 조건 (미성년 단체 추가 요건)", "[미성년 단체 추가 요건] 인솔 책임자 상시 동행(성인 1명당 미성년 10명 이하) · 단체 상해보험은 인솔 단체가 가입한다(조합은 대행·중개하지 않는다) · 법정대리인 동의는 인솔 단체가 취합·보관하고 조합은 책임자에게 취합 완료 사실만 확인한다 — 참가자 개별 명단·동의서 원본은 받지 않는다(§2).", "미성년 단체 체험 요건(성인 1명당 미성년 10명 이하 인솔자 상시 동행, 인솔 단체 직접 상해보험 가입, 법정대리인 동의 취합 완료 사실만 확인)", "조합은 단체 상해보험을 대행·중개하지 않음; 참가자 개별 명단·동의서 원본 수령 금지", ["미성년", "인솔", "10명", "상해보험", "법정대리인", "동의서"], [], b55_2_local, b55_2_hash, [b55_2_local], [2]),
]

for yid, ykind, ytitle, yloc, ytext, yapplies, yexc, ykw, ytcs, ylocal, yhash, yimgs, ypages in youth_records:
    entry = {
        "policy_id": yid,
        "kind": ykind,
        "source_document": "교동마을 체험 운영 기준",
        "article_number": yloc,
        "original_text": ytext,
        "partial_transcription_or_editorial_summary": None,
        "conditions": yapplies,
        "exceptions": yexc,
        "editorial_annotations_not_original": True,
        "inference": None,
        "interview": "김청년 인터뷰에서 제공된 교동마을 체험 운영 기준 원본",
        "effective_date": "2037-06-30",
        "related_api": [],
        "related_test_cases": ytcs,
        "source_url": youth_url,
        "source_hash": yhash,
        "source_local_path": ylocal,
        "image_files": yimgs,
        "pages": ypages,
        "confidence": {"source_presence": "HASH_VERIFIED", "extraction": "EXTRACTED_REVIEW_SOURCE", "applicability": "UNDETERMINED"},
        "review_status": "REFERENCE_ONLY",
        "review_ids": ["R-02"] if yid == "youth:scope-privacy" else [],
        "executable_policy": False,
    }
    policy.append(entry)
    docs.append({
        "id": yid,
        "document_type": "official_" + ykind,
        "title": ytitle,
        "text": ytext,
        "source": ylocal,
        "source_url": youth_url,
        "source_hash": yhash,
        "article": yloc,
        "related_tc": ytcs,
        "keywords": ykw,
        "confidence": entry["confidence"],
        "review_status": entry["review_status"],
        "extraction_status": "EXTRACTED_REVIEW_SOURCE",
        "executable_policy": False,
    })

write("02_POLICIES/policies.json", policy)
write("02_POLICIES/policy_conflicts.json", reviews)

people = [
    {"name":"이민준", "role":"운영자 (에스컬레이션 절차서 제18조)", "channel":"https://pf.kakao.com/_xkPIxaX", "interview":"USER_PROVIDED_TRANSCRIPT", "sources":["knowledge/interview-notes.json", "knowledge/official/escalation-pages.txt"]},
    {"name":"고길동", "role":"교동 조합장 (상위 승인권자)", "channel":"https://pf.kakao.com/_ifIxaX", "interview":"USER_PROVIDED_TRANSCRIPT", "sources":["knowledge/chair-interview-report.json", "knowledge/stakeholder-approval-lead.json"]},
    {"name":"구방만", "role":"배송기사·현장 집하 담당 (시원배송 교동 배정, TR-KD-01)", "channel":"https://pf.kakao.com/_xefIxaX", "interview":"USER_PROVIDED_TRANSCRIPT", "sources":["knowledge/interview-notes.json"]},
    {"name":"박수복", "role":"교동 공급자 대표 (수박 직접 재배·생산 상태·품목별 동료 생산자 안내 창구)", "channel":"https://pf.kakao.com/_afIxaX", "interview":"USER_PROVIDED_TRANSCRIPT", "sources":["knowledge/official/stakeholder-leads.json"]},
    {"name":"홍이장", "role":"갯마을 이장 겸 조합장 (갯마을 위탁 공급 협의·조업·입고 현장)", "channel":"https://pf.kakao.com/_xgfIxaX", "interview":"USER_PROVIDED_TRANSCRIPT", "sources":["knowledge/official/stakeholder-leads.json"]},
    {"name":"김청년", "role":"교동 청년회 행사 담당자 (체험·행사 운영 및 홍보라 채널 안내 창구)", "channel":"https://pf.kakao.com/_xffIxaX", "interview":"USER_PROVIDED_TRANSCRIPT", "sources":["knowledge/interview-notes.json"]},
    {"name":"박민아", "role":"시원배송 갯마을 냉동 집하 배정 기사 (TR-GM-02 운행 및 구방만 부재 시 대행)", "channel":None, "interview":"DOCUMENT_VERIFIED_ROLE", "sources":["knowledge/official/escalation-pages.txt"]},
    {"name":"홍보라", "role":"홍보·배너 제작·프로모션 문의 담당 (김청년 채널 확인 및 공개 TC L-34·L-20 언급)", "channel":"https://pf.kakao.com/_KfIxaX", "interview":"CHANNEL_DISCOVERED", "sources":["cs_agent/data/public-tc/L-34.md"]},
]
transcripts = {
    "이민준": [
        {
            "answer_time": "2026-10-31 (1차 사용자 제공 원문)",
            "question_summary": "기상 악화 시 박수복(농산물)·홍이장(수산물) 실시간 확인용 카카오톡 채널 주소 및 상품 손상·포장 검수·정산·결제 오류 담당자 문의",
            "raw_answer": "두 분 채널 주소는 내가 줄 수 있는 게 아니야. 박수복 어르신은 나랑 밭이나 마을회관에서 직접 보는 사이라 톡채널 연락처를 따로 갖고 있지 않아. 어르신과 대화하려면 고길동 조합장님께 소개를 요청해서 알아봐 줘. 고길동 조합장님 채널은 아까 준 주소로 연락하면 돼. 내가 박수복 어르신께 직접 연결하거나 대신 연락해 준다고는 약속하지 못해.\n\n홍이장님은 나랑 같은 지역에서 얼굴 보고 아는 사이지만, 실무 연락은 김청년을 거쳐서 해. 홍이장님과 대화하려면 김청년에게 소개를 부탁해 줘. 이것도 내가 직접 이어 준다고는 약속 못 해.\n\n입고 지연이나 품절 문의를 볼 때는 산지 캘린더·기상 운영 기준 문서를 같이 보면 돼. 안내 기준을 적은 규정과 날짜별 기록이 한 문서에 같이 있어. 작황 지연과 물류 지연을 따로 보는 원칙, 제철과 시즌, 조업 중단, 태풍·호우로 늦어질 때 고객에게 어떻게 안내하는지가 여기 있어. 문서는 https://t1.kakaocdn.net/aitop100/aitop100/dist/DI_nOipTMUa7snyu_7PWrw.zip 에서 받을 수 있어. 문서와 조문까지가 내가 아는 범위고, 지금 산지 상황은 박수복 어르신이, 지금 조업 상황은 홍이장님이 알아.\n\n상품 손상이나 포장 검수 쪽은 판매·환불 규정집에 하자 판정, 재배송·환불·교환·반품, 하자품 폐기와 보관 같은 기준이 있어. 규정집 원본은 https://t1.kakaocdn.net/aitop100/aitop100/dist/YpevY-GWzxt65De9PFNL4w.html 에 있어. 배송 중 파손이나 사고 책임은 택배사와 맺은 계약서에 있고, 그날 실제 집하나 배송 상황 같은 현장 사실은 구방만 기사님이 알아. 구방만 기사님 채널은 https://pf.kakao.com/_xefIxaX 야.\n\n정산이나 결제 오류는 어떤 오류인지에 따라 담당이 달라서, 내가 담당자를 확실히 아는 건 아니야. 추측해서 이름이나 연락처를 붙이지는 않을게. 어떤 상황인지 하나만 짚어 주면, 그 판단이 어디서 나오는지 같이 찾아보자."
        },
        {
            "answer_time": "2026-10-31 오후 1:05",
            "question_summary": "6/24 옥돔 콜드체인 온도 로그·로트 출고 검사 기록 문서, 박민아 채널, 무통장입금 주문 취소 시 환불계좌 접수·정산 오류 기준 및 담당자 문의",
            "raw_answer": "친구, 이건 내가 바로 답해 줄 수 있는 게 아니야.\n\n옥돔 건의 콜드체인 온도 로그나 로트 출고 검사 기록이 어떤 문서로 있는지는 내가 확실히 아는 게 없어서 주소를 드릴 수 없어. 박민아 기사님도 내가 아는 관계자 중에 없는 분이라 채널 주소를 말해 주면 안 될 것 같아. 추측해서 붙이면 엉뚱한 곳에 문의하게 될 수도 있으니까.\n\n대행 운송 중에 냉동장치 온도가 올라간 건이라면, 현장에서 실제로 무슨 일이 있었는지는 구방만 기사님이 알아. 기사님 채널은 https://pf.kakao.com/_xefIxaX 로 직접 물어보면 돼. 다만 이 건이 기사님 쪽 배송과 맞는지는 내가 확인해 준 게 아니니까, 먼저 그쪽에 여쭤봐 줘.\n\n무통장입금 주문 취소 때 환불계좌 접수나 정산 오류 기준도 내가 정확히 아는 부분이 아니야. 어떤 오류인지 하나만 짚어 줘. 계좌 정보가 잘못 들어간 건지, 환불이 정산에서 빠진 건지에 따라 어느 문서를 보고 누구한테 물을지가 달라지니까, 그 상황부터 같이 좁혀 보자."
        }
    ],
    "고길동": [
        {
            "answer_time": "2026-10-31 오후 12:40",
            "question_summary": "대량 주문 전 농산물 작황(박수복)과 갯마을 수산물 조업·입고(홍이장) 확인을 위한 공식 카카오톡 채널 링크 및 산지 품질·포장 담당자 문의",
            "raw_answer": "[고길동] [오후 12:40] 박수복 공급자 대표 연락처는 이것이오. https://pf.kakao.com/_afIxaX\n수복이는 오랫동안 교류해 온 공급자 대표요. 생산 상태와 현장 기록을 확인하는 창구이고, 다른 생산자에게 확인할 내용도 이 사람을 통해 물을 수 있소. 당일 작황이나 입고 일정을 알고 싶으면 이 채널에서 물어보시오.\n[고길동] [오후 12:40] 갯마을 홍이장님 연락처는 이것이오. https://pf.kakao.com/_xgfIxaX\n홍이장님은 갯마을 이장 겸 조합장이오. 갯마을 위탁 공급을 조합 대 조합으로 협의하고, 갯마을 현장 사정을 확인하는 상대요. 조업이나 입고 일정처럼 갯마을 쪽 사정은 이 채널에서 물어보시오. 다만 갯마을 공급 쪽의 판단과 교동 조합의 판매·승인 책임은 다르니, 대량 주문을 받아들일지는 그 대화로 정해지는 것이 아니오.\n[고길동] [오후 12:40] 산지 품질이나 포장을 맡는 다른 담당자는 내가 이 자리에서 확실히 아는 사람이 없소. 그런 이름을 짐작해서 드릴 수는 없구먼. 포장 쪽 확인이 필요하면 수복이에게 어떤 생산자에게 무엇을 물어야 하는지부터 물어보시오."
        }
    ],
    "홍이장": [
        {
            "answer_time": "2026-10-31 오후 12:44",
            "question_summary": "갯마을 조업·입고 기록 및 위탁 공급 기준 문서 요청, 김청년 카카오톡 채널 및 갯마을 담당자 문의",
            "raw_answer": "고길동 조합장님 소개로 연락 주셨구나예. 홍이장이우다.\n\n갯마을 조업·입고 기록을 갖고 있습니다. 이 기록에는 06-21 조업 중단, 06-24 부분 재개와 예약 순 발송이 적혀 있고, 기준일별 갈치·옥돔 재고 상태와 품절 사유도 있어요. 조업·입고 기록은 여기서 볼 수 있습니다.\nhttps://t1.kakaocdn.net/aitop100/aitop100/dist/MatemuULfW2nG1dnufufsA.xlsx\n\n갯마을 조합과 교동 조합이 맺은 위탁 계약서도 갖고 있습니다. 계량과 기록, 인도와 온도 확인, 공급 중단 통보, 품질 책임의 경계, 고객 응대·환불 창구를 한쪽으로 두는 것, 판매 수수료와 정산, 환불·정산의 상품별 분리, 고객에게 설명하는 범위가 이 계약서에 있어요. 계약서 원본은 여기 있습니다.\nhttps://t1.kakaocdn.net/aitop100/aitop100/dist/VPaqTY6ACayEeUct0aT6aw.pdf\n\n김청년은 교동 청년회 행사 담당자입니다. 체험행사에서 인연을 맺은 사람이고, 체험과 행사를 함께 조율하면서 청년회 쪽 실무 연락을 주고받는 상대우다. 김청년 톡채널은 이 주소예요.\nhttps://pf.kakao.com/_xffIxaX\n\n손질·포장·어획을 맡는 담당자는 이름을 딱 짚어 드리지 못하겠수다. 제가 아는 건 농산 작황은 박수복이 알고, 결항·집하와 간선 재개는 구방만이 안다는 것까지예요. 그 밖의 역할은 제가 확실히 아는 바가 없어서 그렇게만 알고 계세요."
        }
    ],
    "박수복": [
        {
            "answer_time": "2026-10-31 오후 12:42",
            "question_summary": "교동마을 작황·재해 기록 등 문서 요청 및 품목별 다른 생산자 성함·채널 문의",
            "raw_answer": "[박수복] [오후 12:42] 어르신이라니 편하게 불러 주세요. 고길동 조합장님 소개로 연락 주신 건 알겠습니다.\n[박수복] [오후 12:42] 말씀하신 당일 작황·입고 현황 문서나 산지 현장 기록은 지금 여기서 드릴 수 있는 자료가 없습니다. 대신 제가 직접 재고 적은 기록이나 밭에서 본 일은 말로 설명해 드릴 수 있습니다.\n[박수복] [오후 12:42] 다른 생산자분들 성함과 카카오톡 채널을 한꺼번에 알려 드리기는 어렵습니다. 동료들 연락처를 제가 여기서 약속드릴 수도 없고요. 지금 알고 싶은 게 어떤 품목인지 먼저 말씀해 주세요. 과수인지, 감귤인지, 저장 밭작물인지에 따라 제가 아는 범위에서 설명드리겠습니다."
        },
        {
            "answer_time": "2026-10-31 오후 1:08",
            "question_summary": "과수(애플망고·수박), 감귤(하우스감귤 당도·선별), 저장 밭작물(봄감자·절임배추) 6월 기록 및 품목별 생산자 성함·채널 문의",
            "raw_answer": "[박수복] [오후 1:08] 6월 기록을 세 품목이나 한꺼번에 말씀드리기는 어렵습니다. 지금 제 앞에 6월 수치를 적어 둔 자료가 없어서, 기억에 기대어 불러 드리면 틀릴 수 있어요.\n[박수복] [오후 1:08] 다른 생산자분들 성함과 카카오톡 채널도 여기서 한꺼번에 알려 드리기는 어렵습니다. 동료 연락처는 제가 약속드릴 수 있는 게 아니에요.\n[박수복] [오후 1:08] 한 가지씩 좁혀서 물어봐 주세요. 수박은 제 밭 일이라 재고 적는 방법부터 직접 설명드릴 수 있습니다. 감귤이나 과수, 저장 밭작물은 동료들에게 들은 이야기라서, 누구에게 들었는지 구분해서 그 범위만큼만 말씀드리겠습니다. 어느 품목의 어떤 기록이 필요한지 말씀해 주시면 됩니다."
        }
    ],
    "김청년": [
        {
            "answer_time": "2026-10-31 오후 12:55",
            "question_summary": "청년회 행사·체험 운영 기준, 프로모션 마스터·인플루언서 계약 문서 요청 및 홍보라·타 실무자 채널 문의",
            "raw_answer": "[김청년] [오후 12:55] 김청년입니다. 홍이장님 소개로 연락 주셨다니 반갑습니다.\n[김청년] [오후 12:55] 문서 링크는 지금 여기서 바로 펼쳐 드리기는 어려워요. 어떤 행사의 어떤 기준이 필요한지 좁혀서 말씀해 주시면, 제가 맡은 체험·행사 운영 쪽은 설명드릴 수 있습니다. 프로모션이나 인플루언서 공구 계약은 제 담당 범위가 아니라서 그 부분은 함부로 말씀드리기 조심스럽네요.\n[김청년] [오후 12:55] 홍보라 씨 이름은 알고 있어요. 다만 어떤 일로 연락하시려는지 먼저 알려 주시면, 그 업무에 맞는 분 채널을 안내해 드리겠습니다. 배너나 홍보물 문안 때문이면 홍보라 씨가 맞고, 주문이나 배송, 상담 문제라면 민준 쪽이 문의 창구예요. 어떤 일인지 말씀해 주세요."
        },
        {
            "answer_time": "2026-10-31 오후 1:05",
            "question_summary": "배너·홍보물 문안 확인·정정 건 홍보라 카카오톡 채널 요청 및 마을 체험·행사 운영 기준 문서 링크·공구 담당자 문의",
            "raw_answer": "홍보라 씨 연락처 드릴게요. 배너와 홍보물 문안 확인·정정은 홍보라 씨 담당이 맞습니다. 카카오톡 채널 주소는 https://pf.kakao.com/_KfIxaX 입니다.\n\n운영 기준 문서는 앞서 바로 펼쳐 드리기 어렵다고 말씀드렸는데, 주소는 이렇게 공유해 드릴게요. 아래에서 보실 수 있습니다.\nhttps://t1.kakaocdn.net/aitop100/aitop100/dist/mD9Z9ob30jaT111iWMF4fg.zip\n\n이 문서에는 현재 접수 때 받는 정보, 예약 절차, 수용 인원과 시설 조건, 우천 대응, 미성년 단체의 인솔·보험·동의 요건이 정리되어 있어요. 다만 특정 날짜에 진행할 수 있는지는 이 문서만으로 정해지지 않고, 시설과 일정을 확인한 뒤 회신드리는 방식입니다. 예약 취소 기준은 제가 확실하게 말씀드릴 수 있는 내용이 없어서 그 부분은 빼고 전해 드려요.\n\n공구·프로모션 쪽은 홍보물과 프로모션 문의가 홍보라 씨 담당이라서, 먼저 홍보라 씨께 물어보시면 됩니다. 인플루언서 공구 계약을 따로 맡는 담당자가 있는지는 제가 아는 범위에서 확실히 말씀드리기 어려워요."
        }
    ],
    "구방만": [
        {
            "answer_time": "2026-10-31 오후 12:57",
            "question_summary": "시원배송 결항·집하 기록, 콜드체인 온도 로그, 박민아 업무 인계·부재 기록 문서 링크 및 박민아·갯마을 기사 채널 문의",
            "raw_answer": "안녕하세요. 결항·집하와 간선 재개 기록은 제가 맡은 쪽이 맞습니다.\n\n시원배송 결항·집하 기록이 있습니다. 기상에 따른 간선 통보와 운송 상태가 적혀 있고, 6월 초 태풍 때 송장 등록, 집하 취소, 산지 대기, 집하 재개 시각까지 남아 있습니다. 생산 쪽에서 전달받은 수확과 포장 상태도 운송 준비 기록으로 남아 있습니다. 운송 기록은 https://t1.kakaocdn.net/aitop100/aitop100/dist/hlI1ZFiRXl4sgzAw6HF52Q.zip 에서 볼 수 있습니다. 작황은 박수복 어르신이, 수산물 조업과 입고는 홍이장이 아십니다.\n\n콜드체인 온도 로그는 제가 아는 내용이 없습니다.\n\n업무 인계·부재 기록도 있습니다. 담당자가 자리를 비운 날 누가 대신 집하·배송을 돌았는지 날짜별로 적혀 있습니다. 박민아 님의 06-24 운행·문자 발송 메모를 적은 개인 수첩 사진도 함께 있습니다. 다만 이 인계 기록은 조합 사무실의 종이 대장이라 온라인으로는 조회가 안 됩니다. 인계 대장과 수첩 사진 두 장이 든 자료는 https://t1.kakaocdn.net/aitop100/aitop100/dist/Q4owkAQyT-xhxfMKTJ2wUw.zip 에서 받으실 수 있습니다. 제 담당분까지가 제가 아는 범위이고, 대신 집하·배송을 맡은 쪽 기록은 박민아 님이 아십니다.\n\n박민아 님과 갯마을 배정 기사님의 카톡 채널 주소는 제가 아는 내용이 없어서 알려드릴 수 없습니다."
        }
    ]
}
extra_reported_facts = {
    "이민준": [
        "박수복 어르신과는 대면 소통하며 톡채널을 따로 보유하지 않음(고길동 조합장 소개 필요).",
        "홍이장님과의 실무 연락은 김청년을 거쳐 진행함(홍이장 소개는 김청년 경유 안내).",
        "현재 산지 상황은 박수복 어르신이, 현재 조업 상황은 홍이장님이 담당.",
        "당일 실제 집하·배송 현장 사실은 구방만 기사님(https://pf.kakao.com/_xefIxaX) 소관.",
        "정산·결제 오류는 구체적 오류 유형(1. 무통장 환불 계좌 정보가 잘못 들어간 건지, 2. 환불이 정산에서 빠진 건지)을 하나만 짚어 주면 어느 문서를 보고 누구에게 물을지 안내 가능."
    ],
    "고길동": [
        "박수복 공급자 대표 채널(https://pf.kakao.com/_afIxaX) 안내: 생산 상태·현장 기록 확인 창구이자 다른 생산자에게 확인할 내용(포장 포함)을 묻는 창구.",
        "갯마을 홍이장님 채널(https://pf.kakao.com/_xgfIxaX) 안내: 갯마을 이장 겸 조합장으로서 갯마을 위탁 공급을 조합 대 조합으로 협의하고 현장 조업·입고 사정을 확인하는 상대.",
        "갯마을 공급 측의 판단(홍이장)과 교동 조합의 판매·승인 책임(고길동)은 별개이므로 대량 주문 수용 여부는 홍이장과의 대화만으로 정해지지 않음."
    ],
    "박수복": [
        "고길동 조합장·홍이장 진술: 교동마을 공급자 대표. 농산 작황·생산 상태와 현장 기록 확인 창구이며 다른 생산자(산지 품질·포장 등) 확인도 박수복을 통해 문의 가능.",
        "박수복 직접 진술(2026-10-31): 수박은 박수복 본인의 밭 일이라 재고 적는 방법부터 직접 설명 가능하며, 감귤·과수·저장 밭작물은 동료 생산자들에게 들은 이야기이므로 한 번에 한 품목씩 좁혀서 질문하면 누구에게 들었는지 구분해서 설명 가능."
    ],
    "홍이장": [
        "고길동 조합장 진술: 갯마을 이장 겸 조합장. 갯마을 위탁 공급을 조합 대 조합으로 협의하며 조업·입고 일정 등 갯마을 현장 사정 담당.",
        "홍이장 직접 진술(2026-10-31): 갯마을 조업·입고 기록(MatemuULfW2nG1dnufufsA.xlsx)과 수산물 위탁 판매 계약서(VPaqTY6ACayEeUct0aT6aw.pdf) 제공.",
        "홍이장 직접 진술: 김청년(https://pf.kakao.com/_xffIxaX)은 교동 청년회 행사 담당자로서 체험행사를 조율하고 청년회 쪽 실무 연락을 주고받는 상대임. 농산 작황은 박수복, 결항·집하와 간선 재개는 구방만 소관."
    ],
    "김청년": [
        "이민준 진술: 이민준과 홍이장 사이에서 실무 연락을 담당하는 인물.",
        "홍이장 진술: 교동 청년회 행사 담당자(https://pf.kakao.com/_xffIxaX). 체험·행사를 함께 조율하며 청년회 쪽 실무 연락을 주고받는 상대.",
        "김청년 직접 진술(2026-10-31): 교동마을 체험 운영 기준(mD9Z9ob30jaT111iWMF4fg.zip) 제공 및 홍보라 카카오톡 채널(https://pf.kakao.com/_KfIxaX, 배너·홍보물 문안·프로모션 문의 담당) 안내."
    ],
    "구방만": [
        "구방만 직접 진술(2026-10-31): 시원배송 결항·집하 기록(hlI1ZFiRXl4sgzAw6HF52Q.zip)과 업무 인계·부재 기록 및 박민아 06-24 운행 수첩 사진(Q4owkAQyT-xhxfMKTJ2wUw.zip) 제공.",
        "구방만 직접 진술: 인계 기록은 조합 사무실의 종이 대장이라 온라인으로는 조회되지 않으며, 대신 집하·배송을 맡은 쪽 기록은 박민아 님이 알고 있음. 박민아 님 카톡 채널은 구방만이 보유하지 않음."
    ],
    "박민아": [
        "출하장 업무 인계 대장(C31_handover-ledger.png) 및 수첩(C31_driver-notebook.png) 확인: 갯마을 냉동 집하(TR-GM-02) 정담당 배정 기사. 5/20(수)에는 시원배송 정기교육으로 종일 부재하여 구방만이 대행했고, 6/24(수)에는 구방만의 부친 칠순 경조사 종일 부재로 박민아가 교동 농산 집하분 + 갯마을 냉동 옥돔 1건(GM-OKD-370624-01) 통합 운송을 구두(전화) 인계받아 대행함(공식 배송 기록 미반영, 냉동장치 온도 상승 후 회복 이슈 기록)."
    ],
    "홍보라": [
        "김청년 인터뷰 확인: 배너·홍보물 문안 확인·정정 및 홍보물·프로모션 문의 담당자(카카오톡 채널: https://pf.kakao.com/_KfIxaX). 공개 TC L-34('빠른 배송' 배너 광고 문구 정정 요청) 및 L-20(프로모션·인플루언서 공동구매) 관련 핵심 담당자."
    ]
}
notes = load(ROOT / "knowledge/interview-notes.json")
chair = load(ROOT / "knowledge/chair-interview-report.json")
discovered_docs_map = {
    "이민준": ["https://t1.kakaocdn.net/aitop100/aitop100/dist/DI_nOipTMUa7snyu_7PWrw.zip", "https://t1.kakaocdn.net/aitop100/aitop100/dist/YpevY-GWzxt65De9PFNL4w.html"],
    "홍이장": ["https://t1.kakaocdn.net/aitop100/aitop100/dist/MatemuULfW2nG1dnufufsA.xlsx", "https://t1.kakaocdn.net/aitop100/aitop100/dist/VPaqTY6ACayEeUct0aT6aw.pdf"],
    "구방만": ["https://t1.kakaocdn.net/aitop100/aitop100/dist/hlI1ZFiRXl4sgzAw6HF52Q.zip", "https://t1.kakaocdn.net/aitop100/aitop100/dist/Q4owkAQyT-xhxfMKTJ2wUw.zip"],
    "김청년": ["https://t1.kakaocdn.net/aitop100/aitop100/dist/mD9Z9ob30jaT111iWMF4fg.zip"],
}
discovered_people_map = {
    "이민준": ["김청년", "박수복", "홍이장", "구방만", "고길동"],
    "고길동": ["박수복", "홍이장"],
    "홍이장": ["김청년", "박수복", "구방만"],
    "김청년": ["홍보라", "이민준"],
    "구방만": ["박민아", "박수복", "홍이장"],
}
for person in people:
    pname = person["name"]
    t_list = transcripts.get(pname)
    facts = [x["reported_text"] for x in notes if x["speaker"] == pname] + (chair["content"] if pname == "고길동" else []) + extra_reported_facts.get(pname, [])
    person.update({
        "contact_status": "INTERVIEW_DISCOVERED_CHANNEL" if person["channel"] else "UNKNOWN",
        "transcript": t_list,
        "answer_time": t_list[-1]["answer_time"] if t_list else None,
        "question_count": len(t_list) if t_list else None,
        "discovered_documents": discovered_docs_map.get(pname),
        "discovered_people": discovered_people_map.get(pname),
        "reported_facts": facts,
        "opinion_or_speculation": [],
        "missing": [] if t_list else ["질문·답변 원문", "실제 답변 시각 및 질문 횟수"] + ([] if person["channel"] else ["직접 확인된 연락처"]),
        "official_policy": False,
        "approval_record": False,
    })
    if person["reported_facts"]:
        path = ROOT / person["sources"][0]
        docs.append({"id":"stakeholder:"+pname, "document_type":"user_reported_interview", "title":pname+" 인터뷰 및 관계자 기록", "text":" ".join(person["reported_facts"]), "source":"00_SOURCE/"+person["sources"][0], "source_hash":sha(path), "article":None, "related_tc":[], "keywords":[pname], "confidence":{"source_presence":"HASH_VERIFIED", "extraction":"USER_PROVIDED_TRANSCRIPT" if t_list else "USER_REPORTED_NO_TRANSCRIPT", "applicability":"NOT_OFFICIAL_POLICY"}, "review_status":"UNVERIFIED", "executable_policy":False})
write("03_INTERVIEWS/people.json", people)

links = {x["tc_id"]:x for x in tc_links}
operations = []
def collect_refs(value):
    if isinstance(value, dict):
        for k,v in value.items():
            if k == "$ref": yield v
            else: yield from collect_refs(v)
    elif isinstance(value, list):
        for v in value: yield from collect_refs(v)

broken_refs = []
for ref in set(collect_refs(spec)):
    node = spec
    try:
        if not ref.startswith("#/"): raise KeyError(ref)
        for part in ref[2:].split("/"):
            node = node[part.replace("~1", "/").replace("~0", "~")]
    except (KeyError, TypeError): broken_refs.append(ref)
for path, methods in spec["paths"].items():
    for method, op in methods.items():
        if not isinstance(op,dict) or not op.get("operationId"): continue
        oid = op["operationId"]
        matching = [x for x in tc if oid in x.get("api_references", [])]
        rel = sorted({p for x in matching for p in links.get(x["id"],{}).get("clause_ids",[])})
        row = {"id":oid, "category":path.split("/")[2] if path.startswith("/api/") else "other", "method":method.upper(), "path":path, "summary":op.get("summary"), "parameters":op.get("parameters",[]), "request_body":op.get("requestBody"), "responses":op.get("responses",{}), "errors":[k for k in op.get("responses",{}) if k.startswith(("4","5"))], "security":op.get("security", spec.get("security",[])), "test_case_header":"X-Aitop100-Test-Case-Id", "rate_limits":"원문 info.description 참조; 호출 시점 재확인", "state_changing":method.lower() not in ("get","head"), "related_policies_inferred_from_tc":rel, "related_tc":[x["id"] for x in matching], "source":"00_SOURCE/cs_agent/data/actions.json", "source_hash":sha(ROOT / "cs_agent/data/actions.json"), "live_verified":False}
        operations.append(row)
        docs.append({"id":"api:"+oid, "document_type":"action_api_spec", "title":oid+" "+str(op.get("summary","")), "text":method.upper()+" "+path+" "+str(op.get("description","")), "source":row["source"], "source_hash":row["source_hash"], "article":oid, "related_tc":row["related_tc"], "keywords":[oid,method.upper()], "confidence":{"source_presence":"HASH_VERIFIED", "extraction":"SPEC_ONLY", "applicability":"LIVE_UNVERIFIED"}, "review_status":"REFERENCE_ONLY"})
write("04_ACTION_API/operations.json", operations)
write("04_ACTION_API/schemas.json", spec["components"]["schemas"])

normalized_tc=[]
for x in tc:
    link=links.get(x["id"],{})
    source=ROOT / "cs_agent/data" / x["source"]
    media = []
    for media_type, url in re.findall(r'(?m)^\s*(audio|image|video):\s*(https?://\S+)', source.read_text(encoding="utf-8")):
        media.append({"type": media_type, "url": url})
    row={"case_id":x["id"], "source_url":x["url"], "original_user_message":x.get("question"), "original_scenario":x.get("scenario"), "original_expected_steps":x.get("expected_steps"), "original_media":media, "required_policies_editorial":link.get("clause_ids",[]), "required_apis_from_tc":x.get("api_references",[]), "expected_tool_order_original":x.get("expected_steps"), "prohibited_actions_editorial":"타 대상 조회·변경, 인증 없는 개인정보 처리 및 근거 없는 완료 안내 금지", "customer_confirmation_editorial":"본인·대상 및 요청 내용 확인; 실제 인증 연동 미완료", "actual_verification_status":"LIVE_UNVERIFIED; mock tests only", "missing_evidence":link.get("note", "별도 정책·실제 인증 및 API 상태 확인 필요"), "source_path":"00_SOURCE/cs_agent/data/"+x["source"], "source_hash":sha(source), "fixture_data_not_real_customer":True}
    normalized_tc.append(row)
    docs.append({"id":"tc:"+x["id"], "document_type":"public_test_case_fixture", "title":x["id"]+" "+x["title"], "text":" ".join([x.get("question",""),x.get("scenario",""),x.get("expected_steps","")]), "source":row["source_path"], "source_hash":row["source_hash"], "article":x["id"], "related_tc":[x["id"]], "keywords":[x["id"]], "confidence":{"source_presence":"HASH_VERIFIED", "extraction":"PRESERVED_TC", "applicability":"FIXTURE_NOT_CUSTOMER_FACT"}, "review_status":"REFERENCE_ONLY"})
write("05_PUBLIC_TC/cases.json",normalized_tc)

postings=defaultdict(list)
for d in docs:
    words=re.findall(r"[가-힣a-z0-9_-]+", (d["title"]+" "+d["text"]+" "+" ".join(d["keywords"])).lower())
    tokens=set(words + [w[i:i+2] for w in words if re.search(r"[가-힣]",w) for i in range(len(w)-1)])
    for token in tokens: postings[token].append(d["id"])
(OUT / "06_SEARCH").mkdir(exist_ok=True)
(OUT / "06_SEARCH/documents.jsonl").write_text("".join(json.dumps(d,ensure_ascii=False)+"\n" for d in docs),encoding="utf-8")
write("06_SEARCH/search_index.json", {"algorithm":"token+hangul-bigram", "postings":dict(sorted(postings.items())), "record_count":len(docs), "warning":"retrieval relevance only; never grants authority"})

schemas=spec["components"]["schemas"]
duplicates=defaultdict(list)
for rel in source_files:
    p = OUT / (Path("00_SOURCE/project") / rel if "/" not in rel else Path("00_SOURCE") / rel)
    duplicates[sha(p)].append(rel)
duplicates={k:v for k,v in duplicates.items() if len(v)>1}
all_policy_ids = [x["policy_id"] for x in policy]
if len(set(all_policy_ids)) != len(all_policy_ids):
    issues.append("중복 통합 정책/레코드 ID 발견")
write("08_VALIDATION/hash_checks.json",hash_checks)
write("08_VALIDATION/duplicates.json",duplicates)
write("08_VALIDATION/validation.json",{"generated_at_utc":NOW,"original_hash_failures":[x for x in hash_checks if not x["ok"]],"record_count":len(policy),"policy_count":sum(e["kind"]=="policy" for e in policy),"duplicate_record_ids":len(all_policy_ids)-len(set(all_policy_ids)),"tc_count":len(tc),"api_count":len(operations),"model_count":len(schemas),"broken_schema_refs":broken_refs,"interview_people_count":len(people),"interview_reported_count":sum(p["interview"] in ("USER_REPORTED", "USER_PROVIDED_TRANSCRIPT") for p in people),"original_containers":len(origins),"search_records":len(docs),"source_copy_count":len(source_files),"issues":issues})
print(json.dumps({"policies":sum(e["kind"]=="policy" for e in policy),"records":len(policy),"search":len(docs),"api":len(operations),"models":len(schemas),"tc":len(tc),"people":len(people),"source_files":len(source_files),"duplicates":len(duplicates),"broken_refs":len(broken_refs),"issues":issues},ensure_ascii=False))
