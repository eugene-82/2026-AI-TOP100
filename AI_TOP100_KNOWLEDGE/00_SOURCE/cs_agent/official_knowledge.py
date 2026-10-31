"""Read-only, citable official KB. Kept separate from mock/interview/action permits."""

import json
import re
from pathlib import Path

from .policy_ingest import sha256


class OfficialKnowledge:
    def __init__(self, directory):
        self.root = Path(directory).resolve()
        self.records, self.postings, self.reviews = {}, {}, []
        if not self.root.exists():
            return
        manifest = self._read("manifest.json")
        for source in manifest["originals"] + manifest["sources"]:
            self._verify(source["local_path"], source["sha256"])
        for name, expected in manifest["artifact_sha256"].items():
            self._verify(name, expected)
        entries = self._read("clauses.json")
        for entry in entries:
            if (
                entry.get("mock") is not False
                or entry.get("executable_policy") is not False
            ):
                raise ValueError(
                    "Official knowledge cannot contain mock/action permits"
                )
            if entry["id"] in self.records:
                raise ValueError("Duplicate official clause ID")
            self.records[entry["id"]] = entry
        self.postings = self._read("search-index.json")["postings"]
        if any(
            id_ not in self.records for ids in self.postings.values() for id_ in ids
        ):
            raise ValueError("Unknown clause in official index")
        self.reviews = self._read("review-queue.json")

    def _path(self, name):
        path = (self.root / name).resolve()
        if not path.is_relative_to(self.root):
            raise ValueError("Knowledge path escapes official directory")
        return path

    def _read(self, name):
        return json.loads(self._path(name).read_text(encoding="utf-8"))

    def _verify(self, name, expected):
        if sha256(self._path(name)) != expected:
            raise ValueError("Official source/index hash mismatch: " + name)

    def get(self, clause_id):
        record = self.records.get(clause_id)
        if record is None:
            return None
        # Copy before returning, so a caller cannot turn references into permits.
        record = json.loads(json.dumps(record, ensure_ascii=False))
        source = record["source"]
        url = source["url"]
        if source.get("html_anchor"):
            url += "#" + source["html_anchor"]
        record["citation"] = (
            f"[{source['title']} {source['locator']}]({url}) [clause_id={clause_id}; sha256={source['sha256']}]"
        )
        record["reviews"] = [r for r in self.reviews if r["id"] in record["review_ids"]]
        record["usage"] = (
            "Reference only; do not decide unresolved conflicts or authorize actions. Original article includes its exceptions."
        )
        if record.get("extraction"):
            record["usage"] += (
                " Image transcription requires source comparison. Articles third:5, third:7 and third:9 contain edited summaries, not full verbatim transcription."
            )
        return record

    def search(self, query, limit=3, tc_id=None):
        if not isinstance(query, str) or not 1 <= len(query.strip()) <= 300:
            raise ValueError("Policy query must be 1..300 characters")
        if type(limit) is not int or not 1 <= limit <= 5:
            raise ValueError("Policy search limit must be 1..5")
        if query.strip() in self.records:
            return [self.get(query.strip())]
        words = re.findall(r"[가-힣A-Za-z0-9_-]+", query.lower())
        tokens = set(
            words
            + [
                w[i : i + 2]
                for w in words
                if re.search(r"[가-힣]", w)
                for i in range(len(w) - 1)
            ]
        )
        scores = {}
        for token in tokens:
            ids = self.postings.get(token, [])
            for id_ in ids:
                # Downweight very common bigrams; this is relevance, not confidence.
                scores[id_] = scores.get(id_, 0) + (3 if token in words else 1) / max(
                    len(ids), 1
                )
        for id_ in scores:
            if tc_id and tc_id in self.records[id_]["tc_ids"]:
                scores[id_] *= 1.5
        ids = sorted(scores, key=lambda id_: (-scores[id_], id_))[:limit]
        return [self.get(id_) for id_ in ids]


def main():
    import argparse

    parser = argparse.ArgumentParser(
        description="Search preserved official policy clauses"
    )
    parser.add_argument("query")
    parser.add_argument("--limit", type=int, default=3)
    args = parser.parse_args()
    kb = OfficialKnowledge(Path(__file__).resolve().parents[1] / "knowledge/official")
    print(json.dumps(kb.search(args.query, args.limit), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
