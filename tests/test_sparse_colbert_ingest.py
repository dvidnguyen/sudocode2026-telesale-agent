import json

import pytest

from core.knowledge.sparse_colbert.impl import ingest


@pytest.fixture
def corpus(tmp_path, monkeypatch):
    policy = tmp_path / "BTC-Data-Vong1-TEAMS" / "policy"
    policy.mkdir(parents=True)
    approved = tmp_path / "knowledge" / "approved"
    output = tmp_path / "output" / "chunks.jsonl"
    report = tmp_path / "output" / "report.json"
    monkeypatch.setattr(ingest, "POLICY_DIR", policy)
    monkeypatch.setattr(ingest, "APPROVED_KNOWLEDGE_DIR", approved)
    monkeypatch.setattr(ingest, "OUTPUT_FILE", output)
    monkeypatch.setattr(ingest, "EVALUATION_REPORT_FILE", report)
    return policy, approved, output, report


def test_optional_approved_corpus_preserves_policy_chunks(corpus):
    policy, _, output, _ = corpus
    source = policy / "policy.md"
    original = "# Policy source\n\n## [POL-1] Policy title\nPolicy text\n"
    source.write_text(original, encoding="utf-8")

    ingest.main()

    assert [json.loads(line) for line in output.read_text(encoding="utf-8").splitlines()] == [
        {
            "chunk_id": "POL-1",
            "source_file": "policy.md",
            "source_note": "Policy source",
            "title": "Policy title",
            "text": "Policy text",
        }
    ]
    assert source.read_text(encoding="utf-8") == original


def test_approved_markdown_uses_same_parser_and_deterministic_order(corpus):
    policy, approved, output, _ = corpus
    (policy / "policy.md").write_text("## [POL-1] Policy\nPolicy text\n", encoding="utf-8")
    (approved / "nested").mkdir(parents=True)
    (approved / "z.md").write_text("# Team source\n## [TEAM-2] Second\nSecond text\n", encoding="utf-8")
    (approved / "nested" / "a.md").write_text("## [TEAM-1] First\nFirst text\n", encoding="utf-8")
    (approved / "ignored.txt").write_text("## [TEAM-3] Ignored\nText\n", encoding="utf-8")

    ingest.main()

    chunks = [json.loads(line) for line in output.read_text(encoding="utf-8").splitlines()]
    assert [chunk["chunk_id"] for chunk in chunks] == ["POL-1", "TEAM-1", "TEAM-2"]
    assert chunks[-1] == {
        "chunk_id": "TEAM-2",
        "source_file": "z.md",
        "source_note": "Team source",
        "title": "Second",
        "text": "Second text",
    }


@pytest.mark.parametrize("duplicate_in_policy", [False, True])
def test_duplicate_ids_rejected_before_writing(corpus, duplicate_in_policy):
    policy, approved, output, report = corpus
    policy_text = "## [POL-1] Policy\nPolicy text\n"
    if duplicate_in_policy:
        policy_text += "## [POL-1] Duplicate\nOther text\n"
    (policy / "policy.md").write_text(policy_text, encoding="utf-8")
    if not duplicate_in_policy:
        approved.mkdir(parents=True)
        (approved / "team.md").write_text("## [POL-1] Team\nTeam text\n", encoding="utf-8")
    output.parent.mkdir(parents=True)
    output.write_text("existing chunks", encoding="utf-8")
    report.write_text("existing report", encoding="utf-8")

    with pytest.raises(ValueError, match="Duplicate chunk IDs.*POL-1"):
        ingest.main()

    assert output.read_text(encoding="utf-8") == "existing chunks"
    assert report.read_text(encoding="utf-8") == "existing report"
