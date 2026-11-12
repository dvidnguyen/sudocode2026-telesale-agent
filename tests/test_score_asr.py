"""ASR scoring helpers: dialect canonicalization and subsets."""

from eval.runners.score_asr import SELECT, canon, subset_of


def test_canon_maps_dialect_number_words_only():
    assert canon("năm trăm ngàn, một trăm lẻ năm") == "năm trăm nghìn, một trăm linh năm"
    assert canon("số lẻ, nghìn") == "số lẻ, nghìn"  # "lẻ" outside "trăm lẻ" is an ordinary word


def test_subsets_keep_hard_cases_and_selection_apart():
    assert subset_of(SELECT[0], "J001") == "select"
    assert subset_of("S121", "J051") == "hard"
    assert subset_of("S050", "J025") == "heldout"
