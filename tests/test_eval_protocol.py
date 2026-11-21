"""Eval protocol: set roles by content hash, the ledger, the instrument version and the human-label scorer."""

from __future__ import annotations

import json
from pathlib import Path

from eval import protocol
from eval.runners import observer_worksheet


def _set(folder: Path, text: str) -> Path:
    folder.mkdir(parents=True)
    (folder / "J001.json").write_text(text, encoding="utf-8")
    return folder


def test_a_copy_under_another_name_shares_role_and_history(tmp_path, monkeypatch):
    monkeypatch.setattr(protocol, "ROOT", tmp_path)
    monkeypatch.setattr(protocol, "PROTOCOL", tmp_path / "protocol.json")
    monkeypatch.setattr(protocol, "LEDGER", tmp_path / "ledger.jsonl")
    sets = tmp_path / "eval" / "testsets"
    _set(sets / "a", "{}")
    _set(sets / "b", "{}")  # same content as a
    _set(sets / "c", '{"x": 1}')
    (tmp_path / "protocol.json").write_text(json.dumps({"sets": {
        "a": {"role": "used", "reason": "tuned on it"}, "b": {"role": "report"}, "c": {"role": "report", "reason": "held out"}}}))
    known = protocol.known_sets()
    assert known[protocol.set_hash(sets / "a")]["role"] == "used"  # one used copy makes every copy used
    assert known[protocol.set_hash(sets / "c")]["role"] == "report"

    lines: list[str] = []
    args = dict(out="o", config="full", observer="x", instrument="v", model="m", judge="off", n_scenarios=1, log=lines.append)
    assert protocol.register(sets / "a", **args)["run_no"] == 1
    assert protocol.register(sets / "c", **args)["run_no"] == 1
    assert protocol.register(sets / "c", **args)["run_no"] == 2
    assert any("đã dùng để sửa" in line for line in lines) and any("đã chạy 1 lần" in line for line in lines)
    assert protocol.register(tmp_path, **args) is None  # not a registered set
    assert len((tmp_path / "ledger.jsonl").read_text().splitlines()) == 3


def test_the_instrument_version_is_a_hash_of_observe_py():
    from core.agent.observe import observe_version

    assert len(observe_version()) == 8 and observe_version() == observe_version()


def test_scoring_against_human_labels(tmp_path, capsys):
    sheet = {"observers": ["m1"], "turns": [
        {"id": "t1", "observers": {"m1": {"claims": [["delivery_days", "2"], ["return_days", "5"]], "questions": [], "facts_used": ["size"]}},
         "human": {"done": True, "claims": [["delivery_days", "2"], ["warranty_months", "12"]], "unmapped": ["lấy hàng 3-5 ngày"],
                   "facts_used": ["size"], "questions": []}},
        {"id": "t2", "observers": {"m1": {"claims": [], "questions": [], "facts_used": []}}, "human": {"done": False}}]}
    path = tmp_path / "s.json"
    path.write_text(json.dumps(sheet))
    observer_worksheet.score(path)
    out = capsys.readouterr().out
    assert "1/2 lượt" in out and "precision 0.50  recall 0.50" in out and "facts_used" in out
    assert "ngoài BTC): 1 ở 1 lượt" in out
