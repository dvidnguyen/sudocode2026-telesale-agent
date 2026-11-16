"""Entities for the team ASR ground truth come from the source text by code."""

import json

from core.speech.entities import extract_entities
from core.speech.itn import itn
from simulator.audio.ground_truth import ASR_DIR, DEV_DIR, gt_text, sku_by_term, turn_entities

# Turns whose entities ITN cannot get back from a perfect transcript.
# S152-T004 "thanh toán cê ô đê không mất phí": spoken, "cê ô đê không" is also the promo code COD-0, which
# ground truth does not count as a payment; the source text ("COD không mất phí") is not ambiguous.
# M2 audio (2026-11-16):
# - S230 "máy hâm phát": Fatz is read "phát", an ordinary word, so ITN cannot tell it is a product (as S146 before).
# - S245 "cê ô đê không …": same COD vs COD-0 ambiguity as S152.
# - S233/S234 "AirPure X/Y": ground truth takes the SKU from the written "X/Y" (X only); ITN hears X and Y
#   (nothing lost, one extra value, so the lost list is empty).
# - S250 "máy thứ hai hai triệu …": ITN joins the ordinal "hai" into the amount (22.445.000) — ITN bug, to fix in core.speech.
# - S297 "khoảng ba tới năm giờ": ITN does not read an hour range — ITN gap, to fix in core.speech.
KNOWN_ITN_MISSES: dict[str, dict] = {
    "S152-T004": {"payment": "COD"}, "S245-T002": {"payment": "COD"},
    "S230-T001": {"sku": "SKU-MB-MON"}, "S230-T002": {"sku": "SKU-MB-MON"}, "S230-T004": {"sku": "SKU-MB-MON"},
    "S233-T002": {"sku": []}, "S234-T001": {"sku": []}, "S234-T002": {"sku": []}, "S234-T004": {"sku": []}, "S250-T004": {"price_vnd": 2445000}, "S297-T009": {"time": "05:00"},
}


def test_merged_normalizer_keeps_speech_itn_entities():
    """The full input pipeline (core.normalization, stages 1-5) gives the same entities as core.speech ITN,
    and never sends this accented spoken text to the seq2seq model."""
    from core.normalization.config import NormalizationConfig
    from core.normalization.model import ModelNormalizationResult
    from core.normalization.normalizer import TextNormalizer

    class Echo:
        model_name = "echo"

        def normalize(self, text):
            return ModelNormalizationResult(text=text, success=True, model_used=True)

    norm = TextNormalizer(NormalizationConfig(), model=Echo())
    gt = json.loads((ASR_DIR / "ground_truth.json").read_text(encoding="utf-8"))
    skus = sku_by_term()
    for d in gt["dialogues"][:12]:
        call_date = json.loads(next(DEV_DIR.glob(f"*/{d['id']}.json")).read_text(encoding="utf-8"))["call_date"]
        for t in d["turns"]:
            res = norm.normalize(t["text"])
            assert res.status == "success"
            assert extract_entities(res.normalized_text, call_date, skus) == \
                extract_entities(itn(t["text"]), call_date, skus), t["turn_id"]


def test_itn_recovers_ground_truth_entities_from_spoken_text():
    """Upper bound for ASR entity accuracy: with a perfect transcript, ITN gets every entity back."""
    gt = json.loads((ASR_DIR / "ground_truth.json").read_text(encoding="utf-8"))
    skus, misses = sku_by_term(), {}
    for d in gt["dialogues"]:
        call_date = json.loads(next(DEV_DIR.glob(f"*/{d['id']}.json")).read_text(encoding="utf-8"))["call_date"]
        for t in d["turns"]:
            got = extract_entities(itn(t["text"]), call_date, skus)
            for key, want in t["entities"].items():
                have = got.get(key)
                if have != want:
                    lost = [v for v in (want if isinstance(want, list) else [want])
                            if v not in (have if isinstance(have, list) else [have])]
                    misses.setdefault(t["turn_id"], {})[key] = lost[0] if len(lost) == 1 else lost
    assert misses == KNOWN_ITN_MISSES


def test_sku_only_for_unambiguous_names():
    skus = sku_by_term()
    assert skus["AirPure Y"] == "SKU-AP-Y"
    assert skus["Joie Pact"] == "SKU-MB-STR1"
    assert "AirPure" not in skus and "Xiaomi" not in skus


def test_turn_entities_from_agent_confirmation():
    text = ("Dạ em đọc lại đơn AirPure Y: 1 máy giá 5.200.000đ, thanh toán COD, mã OD600001, "
            "giao ngày 20/10/2026, em gọi lại lúc 10 giờ sáng ạ.")
    ents = turn_entities(text, "nam", "2026-10-17", sku_by_term())
    assert ents == {"sku": "SKU-AP-Y", "price_vnd": 5200000, "payment": "COD", "order_id": "OD600001",
                    "date": "2026-10-20", "time": "10:00"}


def test_several_values_become_a_list_and_cod0_is_not_payment():
    ents = turn_entities("Máy 5.490.000đ, quạt 590.000đ, có COD-0, gọi 0929486628", "bac", "2026-10-15", {})
    assert ents == {"price_vnd": [5490000, 590000], "phone": "0929486628"}


def test_date_without_year_takes_call_year():
    assert turn_entities("mai 16/10 nhé", "bac", "2026-10-15", {}) == {"date": "2026-10-16"}


def test_date_range_has_no_single_date_entity():
    assert "date" not in turn_entities("giao 23–27/10 nhé", "bac", "2026-10-15", {})


def test_gt_text_is_lowercase():
    assert gt_text("Dạ E pia Y ạ.") == "dạ e pia y ạ."
