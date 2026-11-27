import numpy as np

from core.voice.stream.metrics import turn_metrics
from core.voice.stream.recorder import CallRecorder, read_stereo, recording_enabled


def test_latency_percentiles_and_late():
    caller = [(0.0, 2.0), (5.0, 7.0), (10.0, 12.0)]
    agent = [(2.5, 4.0), (7.4, 9.0), (14.0, 15.0)]  # gaps 0.5, 0.4, 2.0
    m = turn_metrics(caller, agent)
    assert m["responses"] == 3
    assert m["latency_p50_s"] == 0.5
    assert m["late"] == 1 and m["premature"] == 0 and m["talk_over"] == 0


def test_premature_when_caller_resumes_right_after_agent_starts():
    caller = [(0.0, 2.0), (3.0, 4.5)]  # paused 1 s mid-turn, agent jumped in at 2.7
    agent = [(2.7, 3.5)]
    m = turn_metrics(caller, agent)
    assert m["premature"] == 1 and m["talk_over"] == 0


def test_talk_over_and_cough_filter():
    caller = [(0.0, 3.0), (6.0, 6.1)]  # the 0.1 s burst is a cough
    agent = [(2.0, 4.0), (5.9, 7.0)]
    m = turn_metrics(caller, agent)
    assert m["talk_over"] == 1
    assert m["premature"] == 0


def test_agent_pieces_join_into_one_turn():
    m = turn_metrics([(0.0, 1.0)], [(1.5, 2.0), (2.3, 3.0), (3.5, 4.0)])
    assert m["agent_turns"] == 1 and m["responses"] == 1


def test_recorder_round_trip(tmp_path):
    r = CallRecorder()
    r.add_caller(np.full(16000, 0.1, np.float32))
    r.add_agent((np.full(12000, 0.2, np.float32) * 32767).astype("<i2").tobytes(), 24000, at_s=0.5)
    r.event("end_of_turn", 0.4, last_voiced=0.3)
    wav, log = r.save(tmp_path, "call")
    caller, agent = read_stereo(wav)
    assert len(caller) == len(agent) == 16000
    assert abs(caller[100] - 0.1) < 1e-3 and abs(agent[100]) < 1e-6 and abs(agent[12000] - 0.2) < 1e-2
    assert '"end_of_turn"' in log.read_text()
    assert not recording_enabled({}) and recording_enabled({"VOICE_RECORD": "true"})
