import asyncio
import json
import shutil
import stat
import time
from pathlib import Path
from types import SimpleNamespace
from zipfile import ZipFile, ZipInfo

import pytest

from cs_agent.agent import CSAgent
from cs_agent.client import ActionError
from cs_agent.official_knowledge import OfficialKnowledge
from cs_agent.policy import KnowledgeStore, PolicyGate, digest
from cs_agent.policy_ingest import safe_extract, sha256
from cs_agent.state import Sessions
from cs_agent.tools import CSTools
from village_demo.contracts import Call, Decision

BASE = Path(__file__).resolve().parents[1] / "knowledge/official"


def test_complete_sources_and_policy_exception():
    kb = OfficialKnowledge(BASE)
    assert len(kb.records) == 161
    record = kb.search("곰팡이 섭취 후 이상 보관")[0]
    assert record["id"] == "sales:5"
    assert "③" in record["original_text"] and "우선" in record["original_text"]
    assert len(record["units"]) == 3
    assert "제5조" in record["citation"] and "#article-5" in record["citation"]
    assert record["source"]["sha256"] == sha256(BASE / record["source"]["local_path"])
    record["mock"] = True
    assert kb.get("sales:5")["mock"] is False


def test_dated_facts_unknown_values_and_review_flags():
    kb = OfficialKnowledge(BASE)
    assert kb.get("journal:2037-06-21")["values"]["crop"] == "—"
    record = kb.get("journal:2037-06-06")
    assert record["as_of"] == "2037-06-30"
    assert record["values"]["logistics"].startswith("결항 지속")
    assert record["source"]["range"] == "A13:F13"
    assert "기준일 이후" in record["temporal_warning"]
    assert kb.get("sales:12")["reviews"][0]["id"] == "REVIEW-IDENTITY"
    assert kb.get("sales:7")["reviews"][0]["id"] == "REVIEW-SWEETNESS"
    assert "①" in kb.get("sales:annex")["original_text"]
    assert "제20조" in kb.get("sales:annex")["original_text"]


def test_tc_links_refer_to_real_sources_and_not_permits():
    kb = OfficialKnowledge(BASE)
    links = json.loads((BASE / "tc-policy-links.json").read_text(encoding="utf-8"))
    assert len(links) == 15
    assert {x["tc_id"] for x in links} >= {
        "L-11",
        "L-32",
        "L-33",
        "L-34",
        "R-05-a",
        "Y-07-b",
        "Y-16",
    }
    for link in links:
        for clause in link["clause_ids"]:
            assert link["tc_id"] in kb.get(clause)["tc_ids"]
    store = KnowledgeStore(BASE.parent / "interviews.json")
    assert not store.entries and not store.policies("L-11", "API-29")
    request = {"body": {"order_no": "100100001", "amount": 34900}}
    session = {
        "tc_id": "L-11",
        "member_id": "fixture",
        "auth_status": "VERIFIED",
        "target_verified": True,
        "evidence": {},
        "confirmed_digest": digest("L-11", "API-29", request),
    }
    with pytest.raises(ActionError, match="POLICY_MISSING_OR_CONFLICT"):
        PolicyGate(store).issue(session, "API-29", request)


@pytest.mark.parametrize(
    "name",
    [
        "../escape.pdf",
        "a/../../escape.pdf",
        "/escape.pdf",
        "C:/escape.pdf",
        "a\\escape.pdf",
        "CON.pdf",
        "okay.pdf:stream",
        "x.exe",
    ],
)
def test_unsafe_zip_never_writes(tmp_path, name):
    archive = tmp_path / "source.zip"
    with ZipFile(archive, "w") as zipped:
        zipped.writestr("valid.pdf", b"example")
        zipped.writestr(name, b"example")
    if "\\" in name:
        # On Windows ZipInfo normalizes separators during fixture creation.
        archive.write_bytes(
            archive.read_bytes().replace(
                name.replace("\\", "/").encode(), name.encode()
            )
        )
    with pytest.raises(ValueError):
        safe_extract(archive, tmp_path / "out")
    assert not (tmp_path / "out").exists()


def test_zip_symlink_case_collision_and_expansion_limits(tmp_path):
    archive = tmp_path / "source.zip"
    link = ZipInfo("linked.pdf")
    link.external_attr = (stat.S_IFLNK | 0o777) << 16
    with ZipFile(archive, "w") as zipped:
        zipped.writestr(link, "../outside")
    with pytest.raises(ValueError):
        safe_extract(archive, tmp_path / "out")
    with ZipFile(archive, "w") as zipped:
        zipped.writestr("Doc.pdf", "one")
        zipped.writestr("doc.pdf", "two")
    with pytest.raises(ValueError):
        safe_extract(archive, tmp_path / "out")
    with ZipFile(archive, "w", compression=8) as zipped:
        zipped.writestr("bomb.pdf", b"x" * 100_000)
    with pytest.raises(ValueError):
        safe_extract(archive, tmp_path / "out")


def test_tamper_and_mock_rejected(tmp_path):
    dest = tmp_path / "official"
    shutil.copytree(BASE, dest)
    clauses = dest / "clauses.json"
    rows = json.loads(clauses.read_text(encoding="utf-8"))
    rows[0]["mock"] = True
    clauses.write_text(json.dumps(rows), encoding="utf-8")
    with pytest.raises(ValueError, match="hash mismatch"):
        OfficialKnowledge(dest)
    manifest = json.loads((dest / "manifest.json").read_text(encoding="utf-8"))
    manifest["artifact_sha256"]["clauses.json"] = sha256(clauses)
    (dest / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    with pytest.raises(ValueError, match="mock/action permits"):
        OfficialKnowledge(dest)


def test_readonly_tools_available_before_identity_and_graph_context(tmp_path):
    session = Sessions(tmp_path / "state.db").load("fixture-user", "L-11")
    gate = PolicyGate(KnowledgeStore(BASE.parent / "interviews.json"))
    client = SimpleNamespace(deadline=time.monotonic() + 10)

    class ScriptedLLM:
        n = 0

        async def decide(self, state):
            self.n += 1
            assert {"search_policy", "get_policy_clause"} <= {
                t["name"] for t in self.tool_definitions
            }
            assert "API_29" not in {t["name"] for t in self.tool_definitions}
            assert state["observations"][0]["official_references"][0]["id"] == "sales:5"
            if self.n == 1:
                return Decision(
                    calls=[
                        Call(
                            name="get_policy_clause", arguments={"clause_id": "sales:5"}
                        )
                    ]
                )
            assert (
                state["observations"][1]["result"]["reference"]["source"]["html_anchor"]
                == "article-5"
            )
            return Decision(
                calls=[
                    Call(
                        name="respond",
                        arguments={
                            "text": "판매·환불 규정 제5조에 따라 섭취 여부와 증상을 먼저 확인하겠습니다."
                        },
                    )
                ]
            )

    async def run():
        tools = CSTools(client, session, gate)
        result = await tools.execute(
            "search_policy", {"query": "곰팡이 섭취 후 이상 보관", "limit": 1}
        )
        assert result["references"][0]["id"] == "sales:5"
        assert session["member_id"] is None
        for args in [
            {"query": "", "limit": 1},
            {"query": "환불", "limit": 99},
            {"query": "환불", "mock": True},
        ]:
            with pytest.raises(ActionError, match="INVALID_POLICY_QUERY"):
                await tools.execute("search_policy", args)
        with pytest.raises(ActionError, match="POLICY_CLAUSE_NOT_FOUND"):
            await tools.execute("get_policy_clause", {"clause_id": "missing"})
        response = await CSAgent(client, session, gate, ScriptedLLM()).run(
            "곰팡이 섭취 후 이상 보관"
        )
        assert "제5조" in response
        assert session["pending"] is None

    asyncio.run(run())
