import json

import pytest

from core.knowledge_gap import _db, propose, publish, review


def test_reviewed_gap_creates_retrieval_regression(tmp_path):
    db = _db(tmp_path / "gaps.db")
    artifact = {"calls": [{"session_ref": "a" * 64, "scenario_ref": "b" * 64}]}
    propose(db, artifact, "G1", "a" * 64, "Chính sách đổi size là gì?")
    with pytest.raises(ValueError):
        publish(db, "G1", tmp_path)
    review(db, "G1", "knowledge_gap", "Thiếu thông tin", "reviewer", "Chính sách đã được duyệt.", "Nguồn được duyệt")
    doc, case = publish(db, "G1", tmp_path)
    assert "## [TEAMGAP-G1]" in doc.read_text(encoding="utf-8")
    assert json.loads(case.read_text(encoding="utf-8"))["expected_chunk_id"] == "TEAMGAP-G1"
    with pytest.raises(FileExistsError):
        publish(db, "G1", tmp_path)
    db.close()


def test_non_gap_and_unredacted_text_cannot_be_published(tmp_path):
    db = _db(tmp_path / "gaps.db")
    artifact = {"calls": [{"session_ref": "a" * 64, "scenario_ref": "b" * 64}]}
    with pytest.raises(ValueError):
        propose(db, artifact, "G1", "a" * 64, "Số điện thoại 0901234567")
    propose(db, artifact, "G1", "a" * 64, "Chính sách đổi size?")
    review(db, "G1", "retrieval", "Tài liệu đã có", "reviewer")
    with pytest.raises(ValueError):
        publish(db, "G1", tmp_path)
    db.close()
