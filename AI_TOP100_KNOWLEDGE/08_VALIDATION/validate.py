"""Validate snapshot integrity, lookup behavior, source linkage and basic secret patterns."""
import hashlib
import importlib.util
import json
import re
from pathlib import Path

BASE = Path(__file__).resolve().parents[1]
docs = [json.loads(s) for s in (BASE / "06_SEARCH/documents.jsonl").read_text(encoding="utf-8").splitlines()]
index = json.loads((BASE / "06_SEARCH/search_index.json").read_text(encoding="utf-8"))
ids = {d["id"] for d in docs}
failures = []
if len(ids) != len(docs): failures.append("duplicate_search_ids")
for doc in docs:
    p = BASE / doc["source"]
    if not p.is_file() or hashlib.sha256(p.read_bytes()).hexdigest() != doc["source_hash"]:
        failures.append("source_hash:" + doc["id"])
for token, refs in index["postings"].items():
    if any(r not in ids for r in refs): failures.append("unknown_index_id:" + token)
module_spec = importlib.util.spec_from_file_location("snapshot_search", BASE / "06_SEARCH/search.py")
module = importlib.util.module_from_spec(module_spec)
module_spec.loader.exec_module(module)
checks = []
for query, expected in [("배송 계약 집하", "delivery:3"), ("L-03", "tc:L-03"), ("선약속 금지", "delegation:7"), ("개인정보 본인 인증", "sales:12")]:
    result = module.search(query, 10)
    found = expected in [r["id"] for r in result]
    checks.append({"query":query,"expected_in_top_10":expected,"passed":found,"top_ids":[r["id"] for r in result]})
    if not found: failures.append("retrieval:" + query)
patterns = [re.compile(rb"sk-(?:proj-)?[A-Za-z0-9_-]{25,}"), re.compile(rb"aitop100_[A-Za-z0-9_-]{20,}"), re.compile(rb"gh[pousr]_[A-Za-z0-9]{30,}"), re.compile(rb"sk-ant-[A-Za-z0-9_-]{20,}")]
scanned = 0
for path in BASE.rglob("*"):
    if path.is_file() and path.suffix.lower() in {".json", ".jsonl", ".txt", ".md", ".html", ".py", ".toml"}:
        scanned += 1
        if any(p.search(path.read_bytes()) for p in patterns): failures.append("possible_secret:" + path.relative_to(BASE).as_posix())
result = {"source_hash_validation":"PASS" if not any(x.startswith("source_hash:") for x in failures) else "FAIL", "source_links_checked":len(docs), "index_integrity":"PASS" if not any(x.startswith("unknown_index") for x in failures) else "FAIL", "retrieval_tests":checks, "secret_pattern_scan":{"files":scanned,"result":"FAIL" if any(x.startswith("possible_secret:") for x in failures) else "PASS", "limitation":"text-pattern scan only; binary/image contents not inspected for secrets"}, "failures":failures}
(BASE / "08_VALIDATION/search_validation.json").write_text(json.dumps(result,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
print(json.dumps(result,ensure_ascii=False))
raise SystemExit(bool(failures))
