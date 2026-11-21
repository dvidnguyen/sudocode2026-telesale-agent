import json
import os
import subprocess
import sys

import pytest

from core.backoffice.improve.feedback.collect import collect_feedback
from core.memory.episodic.store import EpisodeStore


async def test_feedback_cli_and_database(pool, tmp_path):
    store = EpisodeStore(pool)
    await store.open("S001", "C001", "hotline", "2026-01-10")
    await store.close("S001", "synthetic", "hen_goi_lai")
    pii = "Nguyen Van A 0901234567 123456789012 12 duong ABC"
    mapping = [{"scenario_id": "SAMPLE-01", "call": "call_1", "session_id": "S001"}]
    report = {"system": {"repeat_question_rate": {"value": 20, "examples": [{"scenario": "SAMPLE-01", "call": "call_1", "turn": 1, "slot": "room_area_m2", "type": "open", "text": pii}]}, "task_success_rate": {"value": None}, "hallucination_rate": {"value": None}, "guardrail_violations": {"total": 0}}}
    result = await collect_feedback(pool, mapping, report, run_id="run", id_key=b"k" * 32, synthetic_authorized=True)
    assert result["calls"][0]["outcome"] == "hen_goi_lai"
    assert result["calls"][0]["evidence"][0]["kind"] == "repeat_question"
    with pytest.raises(ValueError):
        await collect_feedback(pool, [dict(mapping[0], call="call_2")], report, run_id="run", id_key=b"k" * 32, synthetic_authorized=True)
    mapping_file, report_file, out = (tmp_path / name for name in ("mapping.json", "report.json", "out.json"))
    mapping_file.write_text(json.dumps(mapping), encoding="utf-8")
    report_file.write_text(json.dumps(report), encoding="utf-8")
    args = [sys.executable, "-m", "core.backoffice.improve.feedback", "--report", str(report_file), "--mapping", str(mapping_file), "--run-id", "run", "--out", str(out), "--synthetic-authorized"]
    env = dict(os.environ, HARNESS_POSTGRES_URI=pool.conninfo, FEEDBACK_HMAC_KEY="k" * 32)
    def run(command=args, environment=env):
        return subprocess.run(command, env=environment, capture_output=True, text=True, timeout=30)
    proc = run()
    assert proc.returncode == 0, proc.stderr
    contents = out.read_text(encoding="utf-8")
    artifact = json.loads(contents)
    assert artifact["calls"][0]["outcome"] == "hen_goi_lai"
    assert artifact["calls"][0]["evidence"][0]["kind"] == "repeat_question"
    assert all(secret not in contents + proc.stdout + proc.stderr for secret in ("Nguyen Van A", "0901234567", "123456789012", "12 duong ABC"))
    assert run().returncode != 0 and out.read_text(encoding="utf-8") == contents
    out.unlink()
    mapping_file.write_text(json.dumps([dict(mapping[0], call="call_2")]), encoding="utf-8")
    assert run().returncode != 0 and not out.exists()
    mapping_file.write_text(json.dumps(mapping), encoding="utf-8")
    assert run(args[:-1]).returncode != 0 and not out.exists()
    assert run(environment=dict(env, FEEDBACK_HMAC_KEY="")).returncode != 0 and not out.exists()
    report_file.write_text("invalid " + pii, encoding="utf-8")
    bad = run()
    assert bad.returncode != 0 and not out.exists()
    assert all(secret not in bad.stdout + bad.stderr for secret in ("Nguyen Van A", "0901234567", "123456789012", "12 duong ABC"))
