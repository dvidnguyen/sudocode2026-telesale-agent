"""Phase D: the labelling sheet and the scoring of the gap queue against human labels. No model, no database."""
from eval.runners.c5_gap_eval import (call_codes, draw, followup_rows, followup_score, kappa, labelled, score,
                                      sheet_rows, wilson)

TRANSCRIPTS = [{"session": "s1", "origin": "targeted", "turns": [
    {"turn": 1, "customer_text": "bán máy giặt không", "agent_text": "dạ không"},
    {"turn": 2, "customer_text": "phí ship sao", "agent_text": "dạ 25 nghìn"},
    {"turn": 3, "customer_text": "", "agent_text": "chào"}]}]


def row(code, turn, nhan, **over):
    return {"cuoc": code, "luot": str(turn), "khach": "k", "tro_ly": "t", "nhan": nhan, "loai": "", "nhom": "",
            "tro_ly_sai": "", "ghi_chu": "", **over}


def item(cid, turns, bucket="queued", *, group=None, tags=(), session="s1"):
    return {"id": cid, "session": session, "question": f"câu {cid}", "turns": turns, "bucket": bucket,
            "group": group or (cid if bucket == "queued" else None), "tags": list(tags)}


def test_the_sheet_shows_every_customer_turn_and_nothing_the_system_decided():
    rows = sheet_rows(TRANSCRIPTS)
    assert [(r["cuoc"], r["luot"]) for r in rows] == [("C01", 1), ("C01", 2)]
    assert all(r["nhan"] == r["loai"] == r["nhom"] == r["tro_ly_sai"] == "" for r in rows)
    assert set(rows[0]) == {"cuoc", "luot", "khach", "tro_ly", "nhan", "loai", "nhom", "tro_ly_sai", "ghi_chu"}
    assert call_codes(["a", "b"]) == call_codes(["b", "a"])


def test_the_draw_is_repeatable_and_reaches_the_number_of_calls():
    counts = {f"S{i}": 2 for i in range(20)}
    chosen = draw(counts, 9)
    assert chosen == draw(counts, 9) and len(chosen) == 5


def test_only_calls_labelled_on_every_row_are_scored():
    done, skipped = labelled([row("C01", 1, "t"), row("C01", 2, "K"), row("C02", 1, "T"), row("C02", 2, "")])
    assert set(done) == {("C01", 1), ("C01", 2)} and skipped == ["C02"] and done[("C01", 1)]["nhan"] == "T"


def test_missed_and_wrongly_raised_questions_are_counted():
    gold, _ = labelled([row("C01", 1, "T", loai="yte"), row("C01", 2, "T"), row("C01", 3, "K"), row("C01", 4, "T")])
    items = [item("a", [1]), item("b", [3]), item("c", [2], "ai_in_data", tags=["wrong_reply"]),
             item("d", [], "queued"), item("e", [1], session="other")]
    got = score(gold, items, {"s1": "C01"})
    assert (got["gaps"], got["found"], got["raised"], got["raised_right"]) == (3, 1, 2, 1)
    assert (got["health"], got["health_found"]) == (1, 1)
    assert got["missed"] == {("C01", 2): ["ai_in_data"], ("C01", 4): ["không ghi nhận"]}
    assert [x["cau_hoi"] for x in got["false_raises"]] == ["câu b"]
    assert [u["id"] for u in got["unplaced"]] == ["d"]
    assert score(gold, items, {"s1": "C01"}, {"d": 4})["found"] == 2
    assert score(gold, items, {"s1": "C01"}, {"d": 0})["raised"] == 3


def test_a_merged_wording_counts_as_found_and_grouping_is_checked_in_pairs():
    gold, _ = labelled([row("C01", 1, "T", nhom="a"), row("C01", 2, "T", nhom="a"), row("C01", 3, "T", nhom="b"),
                        row("C01", 4, "T", nhom="c")])
    items = [item("a", [1]), item("b", [2], "merged", group="a"), item("c", [3], "merged", group="a"),
             item("d", [4])]
    got = score(gold, items, {"s1": "C01"})
    assert got["found"] == 4 and got["grouping"] == {"dung": 1, "gop_sot": 0, "gop_sai": 2}


def test_two_lines_for_one_gap_are_reported():
    gold, _ = labelled([row("C01", 1, "T")])
    got = score(gold, [item("a", [1]), item("b", [1])], {"s1": "C01"})
    assert (got["raised_right"], got["extra_lines_for_one_gap"]) == (2, 1)


def test_a_merged_wording_without_a_turn_needs_no_placing():
    gold, _ = labelled([row("C01", 1, "T")])
    items = [item("a", [1]), item("b", [], "merged", group="a"), item("c", [1], "merged", group="a")]
    got = score(gold, items, {"s1": "C01"})
    assert got["unplaced"] == [] and (got["raised"], got["extra_lines_for_one_gap"]) == (2, 0)


def test_small_samples_come_with_a_wide_interval():
    assert wilson(0, 0).startswith("0/0")
    assert "5/5 = 100%" in wilson(5, 5) and "57% đến 100%" in wilson(5, 5)


def test_kappa_of_two_labellers():
    assert kappa([("T", "T"), ("K", "K")]) == 1
    assert kappa([("T", "K"), ("K", "T")]) == -1
    assert kappa([]) is None


def test_round_one_is_graded_without_knowing_which_reply_is_new():
    gold, _ = labelled([row("C01", 1, "T"), row("C01", 2, "K")])
    after = [{**TRANSCRIPTS[0], "turns": [{"turn": 1, "customer_text": "bán máy giặt không", "agent_text": "mới"}]}]
    rows, key = followup_rows(gold, TRANSCRIPTS, after, {"s1": "C01"})
    assert len(rows) == 1 and {rows[0]["tra_loi_A"], rows[0]["tra_loi_B"]} == {"dạ không", "mới"}
    new_column = key["C01-1"]
    assert rows[0][f"tra_loi_{new_column}"] == "mới"
    old_column = "B" if new_column == "A" else "A"
    graded = [{**rows[0], "luot": "1", f"{new_column}_dung": "C", f"{old_column}_dung": "K"}]
    assert followup_score(graded, key) == {"n": 1, "before": 0, "after": 1, "better": 1, "worse": 0}
