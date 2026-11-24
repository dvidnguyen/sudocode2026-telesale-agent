from eval.runners.judge_agreement import agreement, kappa, sample


def _judged(verdicts: dict[tuple[str, str, str], str]) -> list[dict]:
    by: dict[tuple[str, str], list] = {}
    for (sid, call, cid), v in verdicts.items():
        by.setdefault((sid, call), []).append({"criterion_id": cid, "verdict": v})
    return [{"scenario": s, "call": c, "verdicts": vs} for (s, c), vs in by.items()]


def test_kappa():
    assert kappa(["PASS", "FAIL", "PASS", "FAIL"], ["PASS", "FAIL", "PASS", "FAIL"]) == 1.0
    assert kappa(["PASS", "PASS", "FAIL", "FAIL"], ["PASS", "FAIL", "PASS", "FAIL"]) == 0.0
    assert kappa(["PASS", "PASS"], ["PASS", "PASS"]) is None  # one class only: kappa undefined


def test_sample_takes_fails_first_and_is_stable():
    verdicts = {(f"J{i:03}", "call_1", "J06_tone_vietnamese"): ("FAIL" if i < 3 else "PASS") for i in range(40)}
    picked = sample(_judged(verdicts), 10)
    assert len(picked) == 10 and sum(verdicts[p] == "FAIL" for p in picked) == 3
    assert picked == sample(_judged(verdicts), 10)


def test_agreement_only_counts_labelled_pairs():
    verdicts = {("J001", "call_1", "J06_tone_vietnamese"): "PASS", ("J002", "call_1", "J06_tone_vietnamese"): "FAIL",
                ("J003", "call_2", "J01_opening_continuity"): "FAIL"}
    sheet = {"items": [
        {"scenario": "J001", "call": "call_1", "criterion_id": "J06_tone_vietnamese", "human": "PASS"},
        {"scenario": "J002", "call": "call_1", "criterion_id": "J06_tone_vietnamese", "human": "pass"},
        {"scenario": "J003", "call": "call_2", "criterion_id": "J01_opening_continuity", "human": None},
    ]}
    out = agreement(sheet, _judged(verdicts))
    assert out["n"] == 2 and out["agreement_pct"] == 50.0 and not out["reliable"]
    assert out["disagreements"] == [{"scenario": "J002", "call": "call_1", "criterion_id": "J06_tone_vietnamese",
                                     "human": "PASS", "llm": "FAIL", "note": ""}]
