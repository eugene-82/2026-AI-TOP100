"""Runtime knowledge base, kept separate from agent code.

Data sources (all optional, discovered under CS_KNOWLEDGE_DIRS):
  <dir>/02_POLICIES/policies.json   normalized official clauses (Gemini/ingest output)
  <dir>/03_INTERVIEWS/people.json   stakeholder interview transcripts
  <dir>/playbook.md                 operating playbook, injected into the system prompt
  <dir>/updates/*.md                drop-in documents, split on "## " headings
  <dir>/updates/*.json              drop-in records: [{"id","kind","title","text","source"}]

Files are re-scanned when their mtime changes, so knowledge updates need no redeploy.
"""

import json
import math
import os
import re
import threading
import time
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_DIRS = (ROOT / "AI_TOP100_KNOWLEDGE", ROOT / "knowledge")
RESCAN_SECONDS = 10.0


@dataclass
class Doc:
    id: str
    kind: str  # policy | fact | interview | update | guidance
    title: str
    text: str
    source: str
    terms: Counter = field(default_factory=Counter, repr=False)


def _terms(text):
    """Korean-friendly terms: word tokens plus Hangul character bigrams."""
    text = text.lower()
    words = re.findall(r"[0-9a-z][0-9a-z_-]+|[가-힣]+", text)
    out = Counter(w for w in words if len(w) > 1)
    for w in words:
        if re.match(r"[가-힣]", w) and len(w) > 2:
            out.update(w[i : i + 2] for i in range(len(w) - 1))
    return out


def _policy_docs(path):
    docs = []
    for rec in json.loads(path.read_text(encoding="utf8")):
        body = rec.get("original_text") or rec.get(
            "partial_transcription_or_editorial_summary"
        )
        if not body:
            continue
        extra = " ".join(
            str(rec.get(k) or "") for k in ("conditions", "exceptions")
        ).strip()
        docs.append(
            Doc(
                id=rec["policy_id"],
                kind=rec.get("kind", "policy"),
                title=f"{rec.get('source_document', '')} {rec.get('article_number', '')}".strip(),
                text=body + (f"\n[적용조건/예외 편집주석] {extra}" if extra else ""),
                source=rec.get("source_document", ""),
            )
        )
    return docs


def _interview_docs(path):
    docs = []
    for person in json.loads(path.read_text(encoding="utf8")):
        for i, turn in enumerate(person.get("transcript") or []):
            answer = turn.get("raw_answer") or turn.get("answer") or ""
            if not answer:
                continue
            docs.append(
                Doc(
                    id=f"interview:{person['name']}:{i + 1}",
                    kind="interview",
                    title=f"{person['name']} ({person.get('role', '')}) 인터뷰",
                    text=f"Q: {turn.get('question_summary', '')}\nA: {answer}",
                    source=f"관계자 인터뷰 · {person['name']}",
                )
            )
        facts = person.get("reported_facts") or []
        if facts:
            docs.append(
                Doc(
                    id=f"interview:{person['name']}:facts",
                    kind="interview",
                    title=f"{person['name']} 발언 요지",
                    text="\n".join(map(str, facts)),
                    source=f"관계자 인터뷰 · {person['name']}",
                )
            )
    return docs


def _markdown_docs(path):
    raw = path.read_text(encoding="utf8")
    meta = {}
    if raw.startswith("---"):
        head, _, raw = raw[3:].partition("\n---")
        for line in head.splitlines():
            if ":" in line:
                k, _, v = line.partition(":")
                meta[k.strip()] = v.strip()
    source = meta.get("source", path.name)
    kind = meta.get("kind", "update")
    docs = []
    for i, chunk in enumerate(re.split(r"\n(?=## )", raw)):
        chunk = chunk.strip()
        if not chunk or not chunk.startswith("## "):
            continue
        title, _, body = chunk[3:].partition("\n")
        docs.append(
            Doc(
                id=f"{path.stem}:{i}",
                kind=kind,
                title=f"{source} · {title.strip()}",
                text=body.strip(),
                source=source,
            )
        )
    return docs


def _json_docs(path):
    data = json.loads(path.read_text(encoding="utf8"))
    records = data.get("records", []) if isinstance(data, dict) else data
    docs = []
    for i, rec in enumerate(records):
        if not isinstance(rec, dict) or not rec.get("text"):
            continue
        docs.append(
            Doc(
                id=str(rec.get("id") or f"{path.stem}:{i}"),
                kind=str(rec.get("kind", "update")),
                title=str(rec.get("title", path.stem)),
                text=str(rec["text"]),
                source=str(rec.get("source", path.name)),
            )
        )
    return docs


class KnowledgeBase:
    def __init__(self, dirs=None):
        env = os.getenv("CS_KNOWLEDGE_DIRS")
        if dirs is None:
            dirs = [Path(p) for p in env.split(os.pathsep)] if env else DEFAULT_DIRS
        self.dirs = [Path(d) for d in dirs]
        self.docs: list[Doc] = []
        self.playbook = ""
        self.errors: list[str] = []
        self._signature = None
        self._checked = 0.0
        self._lock = threading.Lock()
        self._df = Counter()
        self.refresh(force=True)

    def _files(self):
        files = []
        for d in self.dirs:
            for rel in ("02_POLICIES/policies.json", "03_INTERVIEWS/people.json", "playbook.md"):
                if (d / rel).is_file():
                    files.append(d / rel)
            updates = d / "updates"
            if updates.is_dir():
                files += [
                    f for f in sorted(updates.glob("*.md")) + sorted(updates.glob("*.json"))
                    if not f.name.upper().startswith("README")
                ]
        return files

    def refresh(self, force=False):
        now = time.monotonic()
        if not force and now - self._checked < RESCAN_SECONDS:
            return False
        with self._lock:
            self._checked = now
            files = self._files()
            signature = tuple((str(f), f.stat().st_mtime_ns) for f in files)
            if signature == self._signature and not force:
                return False
            docs, playbook, errors = [], [], []
            for f in files:
                try:
                    if f.name == "policies.json":
                        docs += _policy_docs(f)
                    elif f.name == "people.json":
                        docs += _interview_docs(f)
                    elif f.name == "playbook.md":
                        text = re.sub(r"<!--.*?-->", "", f.read_text(encoding="utf8"), flags=re.S)
                        playbook.append(text.strip())
                    elif f.suffix == ".md":
                        docs += _markdown_docs(f)
                    elif f.suffix == ".json":
                        docs += _json_docs(f)
                except Exception as exc:  # a bad drop-in file must not take the agent down
                    errors.append(f"{f.name}: {type(exc).__name__}")
            for doc in docs:
                doc.terms = _terms(doc.title + " " + doc.text)
            df = Counter()
            for doc in docs:
                df.update(doc.terms.keys())
            self.docs, self.playbook, self.errors = docs, "\n\n".join(playbook), errors
            self._df = df
            self._signature = signature
            return True

    def search(self, query, limit=4, kinds=None):
        self.refresh()
        q = _terms(query)
        if not q:
            return []
        n = len(self.docs) or 1
        scored = []
        for doc in self.docs:
            if kinds and doc.kind not in kinds:
                continue
            score = 0.0
            length = sum(doc.terms.values()) or 1
            for term, qf in q.items():
                tf = doc.terms.get(term)
                if tf:
                    idf = math.log(1 + n / (1 + self._df[term]))
                    score += qf * idf * (tf * 2.2) / (tf + 1.2 * (0.25 + 0.75 * length / 120))
            if score > 0:
                scored.append((score, doc))
        scored.sort(key=lambda x: -x[0])
        return [doc for _, doc in scored[:limit]]

    def get(self, doc_id):
        self.refresh()
        return next((d for d in self.docs if d.id == doc_id), None)

    def stats(self):
        return {
            "documents": len(self.docs),
            "by_kind": dict(Counter(d.kind for d in self.docs)),
            "playbook_chars": len(self.playbook),
            "errors": self.errors,
        }


def snippet(doc, limit=420):
    text = re.sub(r"\s+", " ", doc.text).strip()
    if len(text) > limit:
        text = text[:limit] + "…"
    return {"id": doc.id, "kind": doc.kind, "title": doc.title, "text": text}


_shared = None


def shared():
    global _shared
    if _shared is None:
        _shared = KnowledgeBase()
    return _shared
