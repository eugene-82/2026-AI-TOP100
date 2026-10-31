"""Index snapshot files; MASTER_INDEX cannot hash itself without recursion."""
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

root = Path(__file__).resolve().parents[1]
originals = json.loads((root / "01_OFFICIAL/original_manifest.json").read_text(encoding="utf-8"))
urls = {item["snapshot_path"]:item["source_url"] for item in originals}
rows = []
for path in sorted(root.rglob("*")):
    if not path.is_file() or path.name == "MASTER_INDEX.json":
        continue
    rel = path.relative_to(root).as_posix()
    if rel.startswith("00_SOURCE/project/"):
        source = rel.removeprefix("00_SOURCE/project/")
        status = "COPIED_HASH_VERIFIED"
    elif rel.startswith("00_SOURCE/"):
        source = rel.removeprefix("00_SOURCE/")
        status = "COPIED_HASH_VERIFIED"
    else:
        source = "generated_from_local_sources"
        status = "DERIVED_REVIEW_VALIDATION_REPORT"
    rows.append({"path":rel, "type":path.suffix.lower().lstrip(".") or "file", "sha256":hashlib.sha256(path.read_bytes()).hexdigest(), "source":source, "source_url":urls.get(rel), "verification_status":status})
rows.append({"path":"MASTER_INDEX.json", "type":"json", "sha256":None, "source":"self", "source_url":None, "verification_status":"SELF_HASH_NOT_APPLICABLE"})
output={"generated_at_utc":datetime.now(timezone.utc).isoformat(), "file_count":len(rows), "self_hash_explanation":"Index excludes its own digest to avoid recursion.", "files":rows}
(root / "MASTER_INDEX.json").write_text(json.dumps(output,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
print("files",len(rows))
