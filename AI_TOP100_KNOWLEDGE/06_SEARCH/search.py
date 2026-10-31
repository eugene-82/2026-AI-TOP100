"""Offline, read-only retrieval; results are references and never permissions."""
import argparse
import json
import re
from pathlib import Path

HERE = Path(__file__).resolve().parent


def search(query, limit=5):
    documents = [json.loads(line) for line in (HERE / "documents.jsonl").read_text(encoding="utf-8").splitlines()]
    records = {r["id"]: r for r in documents}
    postings = json.loads((HERE / "search_index.json").read_text(encoding="utf-8"))["postings"]
    words = re.findall(r"[가-힣a-z0-9_-]+", query.lower())
    tokens = set(words + [w[i:i+2] for w in words if re.search(r"[가-힣]", w) for i in range(len(w)-1)])
    scores = {}
    for token in tokens:
        ids = postings.get(token, [])
        for rid in ids:
            weight = 3 if token in words else 1
            dtype = records[rid].get("document_type")
            if dtype == "user_reported_interview":
                weight *= 0.7
            elif dtype in ("official_record", "public_test_case_fixture"):
                weight *= 0.85
            scores[rid] = scores.get(rid, 0) + weight / max(len(ids), 1)
    return [records[rid] for rid in sorted(scores, key=lambda rid: (-scores[rid], rid))[:limit]]


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("query")
    parser.add_argument("--limit", type=int, default=5)
    args = parser.parse_args()
    print(json.dumps(search(args.query, args.limit), ensure_ascii=False, indent=2))
