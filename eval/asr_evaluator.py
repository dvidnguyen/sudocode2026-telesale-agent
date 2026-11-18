"""ASR Evaluator Script.

Executes standardized evaluation on existing inference results for PhoWhisper-small
and Whisper-large-v3-turbo across 43 hotline dialogues.
Generates all standardized benchmark outputs:
1. normalization_config.json
2. wer_cer_results.json
3. entity_accuracy_results.json
4. per_audio_comparison.csv
5. entity_comparison.csv
6. Updates phowhisper_raw_results.json and whisper_turbo_raw_results.json with corrected entity accuracy.
"""

from __future__ import annotations

import csv
import json
import re
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from core.asr.evaluation_standards import (
    calculate_cer_details,
    calculate_wer_details,
    canon_dialect,
    evaluate_entity_slot,
    normalize_entity_value,
    normalize_full,
    normalize_money_amount,
    normalize_phone_number,
    normalize_raw,
)
from core.speech import normalize
from core.speech.entities import extract_entities
from core.speech.itn import itn
from simulator.audio.ground_truth import DEV_DIR, sku_by_term

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data" / "asr_team"
REPORT_DIR = ROOT / "reports" / "asr"
GT_PATH = DATA_DIR / "ground_truth.json"
BTC_REFERENCE_DATE = "2026-10-15"

ENGLISH_TERMS = [
    "airpure", "senko", "spectra", "xiaomi", "karofi", "facebook", "zalo",
    "unie", "osim", "philips", "sharp", "panasonic", "ts16", "s1", "n9",
    "xp6500", "plus", "gen", "pro", "mini"
]


def get_call_date(session_id: str) -> str:
    found = next(DEV_DIR.glob(f"*/{session_id}.json"), None)
    return json.loads(found.read_text(encoding="utf-8"))["call_date"] if found else BTC_REFERENCE_DATE


def generate_normalization_config() -> dict[str, Any]:
    return {
        "version": "2.0.0",
        "description": "Standardized text and entity normalization specifications for ASR benchmark.",
        "text_normalization": {
            "raw_text": {
                "description": "Minimal normalization for measuring raw acoustic/transcription output.",
                "steps": [
                    {"step": 1, "action": "Unicode normalization", "standard": "NFC"},
                    {"step": 2, "action": "Case folding", "standard": "lowercase"},
                    {"step": 3, "action": "Whitespace cleanup", "standard": "strip and collapse multiple whitespace"}
                ],
                "punctuation": "preserved",
                "numbers": "preserved as transcribed",
                "vietnamese_diacritics": "strictly preserved"
            },
            "normalized_text": {
                "description": "Comprehensive normalization pipeline for standard WER/CER speech evaluation.",
                "steps": [
                    {
                        "step": 1,
                        "action": "Spoken Text Normalization (TN)",
                        "engine": "core.speech.normalize(text, 'bac')",
                        "rules": [
                            "Numbers formatted with thousand separators (4.890.000) or plain digits converted to Northern spoken Vietnamese.",
                            "Dates (20/10/2026) converted to spoken Vietnamese.",
                            "Times (10:00) converted to spoken Vietnamese.",
                            "Units (m2) converted to 'mét vuông'."
                        ]
                    },
                    {
                        "step": 2,
                        "action": "Dialect canonicalization",
                        "rules": [
                            "ngàn -> nghìn ((?<!\\w)ngàn(?!\\w))",
                            "trăm lẻ -> trăm linh ((?<!\\w)trăm lẻ(?!\\w))"
                        ]
                    },
                    {
                        "step": 3,
                        "action": "Unicode NFC normalization",
                        "standard": "NFC"
                    },
                    {
                        "step": 4,
                        "action": "Case folding",
                        "standard": "lowercase"
                    },
                    {
                        "step": 5,
                        "action": "Punctuation stripping",
                        "rule": "re.sub(r'[^\\w\\s]', ' ', text)",
                        "note": "Replaces all punctuation with spaces to prevent words from coalescing."
                    },
                    {
                        "step": 6,
                        "action": "Whitespace collapsing",
                        "rule": "re.sub(r'\\s+', ' ', text).strip()"
                    }
                ],
                "vietnamese_diacritics": "strictly preserved",
                "spelling_correction": "none (no post-hoc correction or LLM modification applied)"
            }
        },
        "entity_normalization": {
            "phone": {
                "description": "Vietnamese mobile phone number normalization.",
                "rules": [
                    "Strip all non-digits: whitespace, dots, hyphens, parentheses.",
                    "Convert '+84' or '84' country prefix to leading '0'.",
                    "Validate exact 10 digits matching regex '^0\\d{9}$'.",
                    "No partial matches allowed; missing or extra digits result in zero credit."
                ]
            },
            "price_vnd": {
                "description": "VND monetary amount normalization.",
                "rules": [
                    "Strip thousand separators ('.', ',') and currency markers ('đ', 'VND', 'đồng').",
                    "Parse colloquial multipliers ('k' -> 1000, 'triệu' -> 1000000, 'nghìn'/'ngàn' -> 1000).",
                    "Cast to exact integer VND amount.",
                    "Compare by strict integer equality (int(actual) == int(expected)); no tolerance or digit guessing."
                ]
            },
            "order_id": {
                "description": "Order code normalization.",
                "rules": [
                    "Uppercase conversion and strip leading/trailing whitespace.",
                    "Strict format: 'OD' followed by 6 digits (e.g. 'OD600001')."
                ]
            },
            "sku": {
                "description": "Product SKU mapping.",
                "rules": [
                    "Resolved via domain catalog lexicon mapping in core.speech.entities.extract_entities.",
                    "Exact SKU code matching (e.g. 'SKU-AP-X', 'SKU-MB-PUMP2')."
                ]
            },
            "room_area_m2": {
                "description": "Room area in square meters.",
                "rules": [
                    "Strip 'm2' and 'mét vuông', cast integer area value."
                ]
            },
            "date": {
                "description": "Date normalization.",
                "rules": [
                    "Resolved to ISO-8601 'YYYY-MM-DD' using dialogue call_date context."
                ]
            },
            "time": {
                "description": "Time normalization.",
                "rules": [
                    "Resolved to 'HH:MM' 24-hour time format."
                ]
            },
            "payment": {
                "description": "Payment method normalization.",
                "rules": [
                    "Standardized uppercase string, primarily 'COD'."
                ]
            }
        },
        "evaluation_principles": {
            "identical_pipeline_for_both_models": True,
            "no_manual_transcript_edits": True,
            "no_llm_hallucination_repair": True,
            "unboxed_list_comparison": True
        }
    }


def evaluate_all():
    print("Loading Ground Truth...")
    gt_payload = json.loads(GT_PATH.read_text(encoding="utf-8"))
    gt_dialogues = {d["id"]: d for d in gt_payload["dialogues"]}
    skus = sku_by_term()

    print("Loading PhoWhisper raw results...")
    pw_raw_path = REPORT_DIR / "phowhisper_raw_results.json"
    pw_results = json.loads(pw_raw_path.read_text(encoding="utf-8"))

    print("Loading Whisper Turbo raw results...")
    tb_raw_path = REPORT_DIR / "whisper_turbo_raw_results.json"
    tb_results = json.loads(tb_raw_path.read_text(encoding="utf-8"))

    # Map by session_id
    pw_map = {item["session_id"]: item for item in pw_results}
    tb_map = {item["session_id"]: item for item in tb_results}

    models_data = [
        ("PhoWhisper-small", pw_map, pw_results, "phowhisper"),
        ("Whisper-large-v3-turbo", tb_map, tb_results, "whisper_turbo"),
    ]

    all_wer_cer_summary: dict[str, Any] = {}
    all_entity_summary: dict[str, Any] = {}
    per_audio_rows: list[dict[str, Any]] = []
    entity_rows: list[dict[str, Any]] = []

    model_audio_metrics: dict[str, dict[str, Any]] = {"phowhisper": {}, "whisper_turbo": {}}

    for model_name, model_map, raw_list, model_key in models_data:
        print(f"\n--- Evaluating {model_name} ---")

        # Global aggregators for WER & CER
        raw_w_s = raw_w_d = raw_w_i = raw_w_h = raw_w_n = 0
        raw_c_s = raw_c_d = raw_c_i = raw_c_h = raw_c_n = 0

        norm_w_s = norm_w_d = norm_w_i = norm_w_h = norm_w_n = 0
        norm_c_s = norm_c_d = norm_c_i = norm_c_h = norm_c_n = 0

        # Global aggregators for Entity Accuracy
        slot_total = 0
        slot_correct = 0
        slot_by_type: dict[str, dict[str, int]] = {}

        inst_total = 0
        inst_correct = 0
        inst_by_type: dict[str, dict[str, int]] = {}

        phone_eval_details = []
        money_eval_details = []

        for item in raw_list:
            sid = item["session_id"]
            gt = gt_dialogues[sid]
            raw_text = item["raw_transcript"]
            gt_text = gt["full_text"]
            call_date = get_call_date(sid)

            # 1. Raw WER / CER
            r_raw = normalize_raw(gt_text)
            h_raw = normalize_raw(raw_text)
            raw_wer_det = calculate_wer_details(r_raw, h_raw)
            raw_cer_det = calculate_cer_details(r_raw, h_raw, remove_spaces=True)

            raw_w_s += raw_wer_det["substitutions"]
            raw_w_d += raw_wer_det["deletions"]
            raw_w_i += raw_wer_det["insertions"]
            raw_w_h += raw_wer_det["hits"]
            raw_w_n += raw_wer_det["total_words"]

            raw_c_s += raw_cer_det["substitutions"]
            raw_c_d += raw_cer_det["deletions"]
            raw_c_i += raw_cer_det["insertions"]
            raw_c_h += raw_cer_det["hits"]
            raw_c_n += raw_cer_det["total_chars"]

            # 2. Normalized WER / CER
            r_norm = normalize_full(gt_text)
            h_norm = normalize_full(raw_text)
            norm_wer_det = calculate_wer_details(r_norm, h_norm)
            norm_cer_det = calculate_cer_details(r_norm, h_norm, remove_spaces=True)

            norm_w_s += norm_wer_det["substitutions"]
            norm_w_d += norm_wer_det["deletions"]
            norm_w_i += norm_wer_det["insertions"]
            norm_w_h += norm_wer_det["hits"]
            norm_w_n += norm_wer_det["total_words"]

            norm_c_s += norm_cer_det["substitutions"]
            norm_c_d += norm_cer_det["deletions"]
            norm_c_i += norm_cer_det["insertions"]
            norm_c_h += norm_cer_det["hits"]
            norm_c_n += norm_cer_det["total_chars"]

            # 3. Entity Extraction and Evaluation (UNBOXED)
            raw_itn = itn(raw_text)
            extracted = extract_entities(raw_itn, call_date, skus)
            gt_ents = gt.get("entities", {})

            session_slot_matches = 0
            session_total_slots = len(gt_ents)
            session_entity_details = {}

            for k, expected_v in gt_ents.items():
                actual_v = extracted.get(k)
                slot_eval = evaluate_entity_slot(k, expected_v, actual_v)

                slot_total += 1
                s_stat = slot_by_type.setdefault(k, {"correct": 0, "total": 0})
                s_stat["total"] += 1

                inst_total += slot_eval["instance_total"]
                inst_correct += slot_eval["instance_matches"]
                i_stat = inst_by_type.setdefault(k, {"correct": 0, "total": 0})
                i_stat["total"] += slot_eval["instance_total"]
                i_stat["correct"] += slot_eval["instance_matches"]

                if slot_eval["slot_match"]:
                    slot_correct += 1
                    s_stat["correct"] += 1
                    session_slot_matches += 1

                # Save unboxed details
                session_entity_details[k] = {
                    "expected": slot_eval["expected"],
                    "actual": slot_eval["actual"],
                    "match": slot_eval["slot_match"],
                    "instance_matches": slot_eval["instance_matches"],
                    "instance_total": slot_eval["instance_total"],
                }

                if k == "phone":
                    phone_eval_details.append({
                        "session_id": sid,
                        "expected": slot_eval["expected"],
                        "actual": slot_eval["actual"],
                        "match": slot_eval["slot_match"],
                    })
                elif k == "price_vnd":
                    money_eval_details.append({
                        "session_id": sid,
                        "expected": slot_eval["expected"],
                        "actual": slot_eval["actual"],
                        "match": slot_eval["slot_match"],
                        "instance_matches": slot_eval["instance_matches"],
                        "instance_total": slot_eval["instance_total"],
                    })

            # Update item in-place for raw_results.json
            item["wer"] = norm_wer_det["wer"]
            item["cer"] = norm_cer_det["cer"]
            item["raw_wer"] = raw_wer_det["wer"]
            item["raw_cer"] = raw_cer_det["cer"]
            item["normalized_wer"] = norm_wer_det["wer"]
            item["normalized_cer"] = norm_cer_det["cer"]
            item["raw_wer_details"] = raw_wer_det
            item["raw_cer_details"] = raw_cer_det
            item["norm_wer_details"] = norm_wer_det
            item["norm_cer_details"] = norm_cer_det
            item["entity_matches"] = session_slot_matches
            item["total_entities"] = session_total_slots
            item["entity_accuracy"] = round(100.0 * session_slot_matches / session_total_slots, 2) if session_total_slots > 0 else 100.0
            item["entity_details"] = session_entity_details

            model_audio_metrics[model_key][sid] = {
                "raw_wer": raw_wer_det["wer"],
                "raw_cer": raw_cer_det["cer"],
                "norm_wer": norm_wer_det["wer"],
                "norm_cer": norm_cer_det["cer"],
                "raw_wer_details": raw_wer_det,
                "raw_cer_details": raw_cer_det,
                "norm_wer_details": norm_wer_det,
                "norm_cer_details": norm_cer_det,
                "slot_matches": session_slot_matches,
                "slot_total": session_total_slots,
                "slot_accuracy": round(100.0 * session_slot_matches / session_total_slots, 2) if session_total_slots > 0 else 100.0,
                "entity_details": session_entity_details,
            }

        # Model-level summary
        overall_raw_wer = round(100.0 * (raw_w_s + raw_w_d + raw_w_i) / raw_w_n, 2)
        overall_raw_cer = round(100.0 * (raw_c_s + raw_c_d + raw_c_i) / raw_c_n, 2)
        overall_norm_wer = round(100.0 * (norm_w_s + norm_w_d + norm_w_i) / norm_w_n, 2)
        overall_norm_cer = round(100.0 * (norm_c_s + norm_c_d + norm_c_i) / norm_c_n, 2)

        all_wer_cer_summary[model_key] = {
            "model_name": model_name,
            "raw_wer": {
                "wer": overall_raw_wer,
                "substitutions": raw_w_s,
                "deletions": raw_w_d,
                "insertions": raw_w_i,
                "hits": raw_w_h,
                "total_words": raw_w_n,
            },
            "raw_cer": {
                "cer": overall_raw_cer,
                "substitutions": raw_c_s,
                "deletions": raw_c_d,
                "insertions": raw_c_i,
                "hits": raw_c_h,
                "total_chars": raw_c_n,
            },
            "normalized_wer": {
                "wer": overall_norm_wer,
                "substitutions": norm_w_s,
                "deletions": norm_w_d,
                "insertions": norm_w_i,
                "hits": norm_w_h,
                "total_words": norm_w_n,
            },
            "normalized_cer": {
                "cer": overall_norm_cer,
                "substitutions": norm_c_s,
                "deletions": norm_c_d,
                "insertions": norm_c_i,
                "hits": norm_c_h,
                "total_chars": norm_c_n,
            },
        }

        # Entity summary
        phone_correct = slot_by_type.get("phone", {}).get("correct", 0)
        phone_total = slot_by_type.get("phone", {}).get("total", 0)
        money_slot_correct = slot_by_type.get("price_vnd", {}).get("correct", 0)
        money_slot_total = slot_by_type.get("price_vnd", {}).get("total", 0)
        money_inst_correct = inst_by_type.get("price_vnd", {}).get("correct", 0)
        money_inst_total = inst_by_type.get("price_vnd", {}).get("total", 0)

        all_entity_summary[model_key] = {
            "model_name": model_name,
            "phone_accuracy": {
                "correct": phone_correct,
                "total": phone_total,
                "accuracy": round(100.0 * phone_correct / phone_total, 2) if phone_total > 0 else 0.0,
                "details": phone_eval_details,
            },
            "money_accuracy": {
                "slot_level": {
                    "correct": money_slot_correct,
                    "total": money_slot_total,
                    "accuracy": round(100.0 * money_slot_correct / money_slot_total, 2) if money_slot_total > 0 else 0.0,
                },
                "instance_level": {
                    "correct": money_inst_correct,
                    "total": money_inst_total,
                    "accuracy": round(100.0 * money_inst_correct / money_inst_total, 2) if money_inst_total > 0 else 0.0,
                },
                "details": money_eval_details,
            },
            "overall_entity_accuracy": {
                "slot_level": {
                    "correct": slot_correct,
                    "total": slot_total,
                    "accuracy": round(100.0 * slot_correct / slot_total, 2),
                },
                "instance_level": {
                    "correct": inst_correct,
                    "total": inst_total,
                    "accuracy": round(100.0 * inst_correct / inst_total, 2),
                },
            },
            "by_entity_type": {
                k: {
                    "slot": {
                        "correct": slot_by_type[k]["correct"],
                        "total": slot_by_type[k]["total"],
                        "accuracy": round(100.0 * slot_by_type[k]["correct"] / slot_by_type[k]["total"], 2),
                    },
                    "instance": {
                        "correct": inst_by_type[k]["correct"],
                        "total": inst_by_type[k]["total"],
                        "recall": round(100.0 * inst_by_type[k]["correct"] / inst_by_type[k]["total"], 2),
                    },
                }
                for k in sorted(slot_by_type.keys())
            },
        }

    # Save updated raw results with fixed entity details
    pw_raw_path.write_text(json.dumps(pw_results, ensure_ascii=False, indent=2), encoding="utf-8")
    tb_raw_path.write_text(json.dumps(tb_results, ensure_ascii=False, indent=2), encoding="utf-8")
    print("Updated phowhisper_raw_results.json and whisper_turbo_raw_results.json with corrected unboxed entity_details.")

    # Generate normalization_config.json
    norm_cfg = generate_normalization_config()
    (REPORT_DIR / "normalization_config.json").write_text(
        json.dumps(norm_cfg, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print("Wrote normalization_config.json")

    # Generate wer_cer_results.json
    per_audio_wer_cer = {}
    for sid in sorted(gt_dialogues.keys()):
        p_m = model_audio_metrics["phowhisper"][sid]
        t_m = model_audio_metrics["whisper_turbo"][sid]
        per_audio_wer_cer[sid] = {
            "session_id": sid,
            "phowhisper": {
                "raw_wer": p_m["raw_wer"],
                "raw_cer": p_m["raw_cer"],
                "normalized_wer": p_m["norm_wer"],
                "normalized_cer": p_m["norm_cer"],
                "raw_wer_details": p_m["raw_wer_details"],
                "norm_wer_details": p_m["norm_wer_details"],
            },
            "whisper_turbo": {
                "raw_wer": t_m["raw_wer"],
                "raw_cer": t_m["raw_cer"],
                "normalized_wer": t_m["norm_wer"],
                "normalized_cer": t_m["norm_cer"],
                "raw_wer_details": t_m["raw_wer_details"],
                "norm_wer_details": t_m["norm_wer_details"],
            },
            "winner_wer": "phowhisper" if p_m["norm_wer"] <= t_m["norm_wer"] else "whisper_turbo",
            "delta_wer": round(t_m["norm_wer"] - p_m["norm_wer"], 2),
        }

    wer_cer_full_output = {
        "overall": all_wer_cer_summary,
        "per_audio": per_audio_wer_cer,
    }
    (REPORT_DIR / "wer_cer_results.json").write_text(
        json.dumps(wer_cer_full_output, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print("Wrote wer_cer_results.json")

    # Generate entity_accuracy_results.json
    (REPORT_DIR / "entity_accuracy_results.json").write_text(
        json.dumps(all_entity_summary, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print("Wrote entity_accuracy_results.json")

    # Generate per_audio_comparison.csv
    for sid in sorted(gt_dialogues.keys()):
        p_sess = pw_map[sid]
        t_sess = tb_map[sid]
        p_m = model_audio_metrics["phowhisper"][sid]
        t_m = model_audio_metrics["whisper_turbo"][sid]

        per_audio_rows.append({
            "Audio_ID": sid,
            "Duration_Sec": p_sess["duration_sec"],
            "Subset": p_sess.get("subset", ""),
            "Region": p_sess.get("region", ""),
            "PhoWhisper_Raw_WER": p_m["raw_wer"],
            "PhoWhisper_Norm_WER": p_m["norm_wer"],
            "PhoWhisper_Raw_CER": p_m["raw_cer"],
            "PhoWhisper_Norm_CER": p_m["norm_cer"],
            "WhisperTurbo_Raw_WER": t_m["raw_wer"],
            "WhisperTurbo_Norm_WER": t_m["norm_wer"],
            "WhisperTurbo_Raw_CER": t_m["raw_cer"],
            "WhisperTurbo_Norm_CER": t_m["norm_cer"],
            "WER_Winner": "PhoWhisper" if p_m["norm_wer"] <= t_m["norm_wer"] else "WhisperTurbo",
            "WER_Delta": round(t_m["norm_wer"] - p_m["norm_wer"], 2),
            "PhoWhisper_Slot_Entities_Matched": p_m["slot_matches"],
            "PhoWhisper_Slot_Entities_Total": p_m["slot_total"],
            "PhoWhisper_Slot_Accuracy": p_m["slot_accuracy"],
            "WhisperTurbo_Slot_Entities_Matched": t_m["slot_matches"],
            "WhisperTurbo_Slot_Entities_Total": t_m["slot_total"],
            "WhisperTurbo_Slot_Accuracy": t_m["slot_accuracy"],
            "PhoWhisper_RTF": p_sess["rtf"],
            "WhisperTurbo_RTF": t_sess["rtf"],
            "Has_Hallucination_PhoWhisper": p_sess.get("has_hallucination", False),
            "Has_Hallucination_WhisperTurbo": t_sess.get("has_hallucination", False),
            "Ground_Truth": gt_dialogues[sid]["full_text"],
            "PhoWhisper_Transcript": p_sess["raw_transcript"],
            "WhisperTurbo_Transcript": t_sess["raw_transcript"],
        })

    with open(REPORT_DIR / "per_audio_comparison.csv", "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(per_audio_rows[0].keys()))
        writer.writeheader()
        writer.writerows(per_audio_rows)
    print("Wrote per_audio_comparison.csv")

    # Generate entity_comparison.csv
    for sid in sorted(gt_dialogues.keys()):
        p_det = pw_map[sid]["entity_details"]
        t_det = tb_map[sid]["entity_details"]
        all_keys = sorted(set(p_det.keys()) | set(t_det.keys()))
        for k in all_keys:
            exp = p_det.get(k, {}).get("expected", [])
            p_act = p_det.get(k, {}).get("actual", [])
            p_match = p_det.get(k, {}).get("match", False)
            p_inst_m = p_det.get(k, {}).get("instance_matches", 0)
            p_inst_tot = p_det.get(k, {}).get("instance_total", 0)

            t_act = t_det.get(k, {}).get("actual", [])
            t_match = t_det.get(k, {}).get("match", False)
            t_inst_m = t_det.get(k, {}).get("instance_matches", 0)
            t_inst_tot = t_det.get(k, {}).get("instance_total", 0)

            # Note annotation
            note = ""
            if k == "phone":
                note = "Phone exact match 100%" if p_match else "Phone missed"
            elif k == "price_vnd" and len(exp) > 1:
                note = f"Multi-price ({len(exp)} items)"
            elif k == "order_id" and len(exp) > 1:
                note = f"Multi-order ({len(exp)} items)"
            elif not p_match or not t_match:
                if p_match and not t_match:
                    note = "PhoWhisper won"
                elif t_match and not p_match:
                    note = "WhisperTurbo won"
                else:
                    note = "Both missed"

            entity_rows.append({
                "Audio_ID": sid,
                "Entity_Type": k,
                "Expected_Values": "|".join(str(x) for x in exp),
                "PhoWhisper_Extracted": "|".join(str(x) for x in p_act),
                "PhoWhisper_Slot_Match": p_match,
                "PhoWhisper_Instance_Matched": f"{p_inst_m}/{p_inst_tot}",
                "WhisperTurbo_Extracted": "|".join(str(x) for x in t_act),
                "WhisperTurbo_Slot_Match": t_match,
                "WhisperTurbo_Instance_Matched": f"{t_inst_m}/{t_inst_tot}",
                "Note": note,
            })

    with open(REPORT_DIR / "entity_comparison.csv", "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(entity_rows[0].keys()))
        writer.writeheader()
        writer.writerows(entity_rows)
    print("Wrote entity_comparison.csv")

    print("\n=== EVALUATION COMPLETE ===")
    print(f"PhoWhisper Raw WER: {all_wer_cer_summary['phowhisper']['raw_wer']['wer']}% | Norm WER: {all_wer_cer_summary['phowhisper']['normalized_wer']['wer']}%")
    print(f"PhoWhisper Raw CER: {all_wer_cer_summary['phowhisper']['raw_cer']['cer']}% | Norm CER: {all_wer_cer_summary['phowhisper']['normalized_cer']['cer']}%")
    print(f"PhoWhisper Phone: {all_entity_summary['phowhisper']['phone_accuracy']['accuracy']}% | Money (inst): {all_entity_summary['phowhisper']['money_accuracy']['instance_level']['accuracy']}% | Overall (inst): {all_entity_summary['phowhisper']['overall_entity_accuracy']['instance_level']['accuracy']}%")

    print(f"WhisperTurbo Raw WER: {all_wer_cer_summary['whisper_turbo']['raw_wer']['wer']}% | Norm WER: {all_wer_cer_summary['whisper_turbo']['normalized_wer']['wer']}%")
    print(f"WhisperTurbo Raw CER: {all_wer_cer_summary['whisper_turbo']['raw_cer']['cer']}% | Norm CER: {all_wer_cer_summary['whisper_turbo']['normalized_cer']['cer']}%")
    print(f"WhisperTurbo Phone: {all_entity_summary['whisper_turbo']['phone_accuracy']['accuracy']}% | Money (inst): {all_entity_summary['whisper_turbo']['money_accuracy']['instance_level']['accuracy']}% | Overall (inst): {all_entity_summary['whisper_turbo']['overall_entity_accuracy']['instance_level']['accuracy']}%")


if __name__ == "__main__":
    evaluate_all()
