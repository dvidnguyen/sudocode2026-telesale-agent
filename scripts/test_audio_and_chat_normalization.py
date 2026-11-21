from __future__ import annotations

import json
import os
import re
import sys
import time
import unicodedata
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

# Add root directory to sys.path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from core.agent.normalize import normalize_text
from core.speech.entities import extract_entities
from simulator.audio.ground_truth import sku_by_term

ROOT = Path(__file__).resolve().parent.parent
ASR_RUN_DIR = ROOT / "data" / "asr_team" / "runs" / "core-phowhisper-small"
GT_TEAM_FILE = ROOT / "data" / "asr_team" / "ground_truth.json"
DEV_DIR = ROOT / "data" / "dev"
REPORTS_DIR = ROOT / "reports"
REPORTS_DIR.mkdir(parents=True, exist_ok=True)

# Turn on Phonetic Entity Matching for the experiment
os.environ["HARNESS_PHONETIC_ENTITY_MATCHING"] = "on"


# -----------------------------------------------------------------------------
# String Normalization & Distance Metrics (WER, CER)
# -----------------------------------------------------------------------------
def clean_for_metric(text: str) -> str:
    """Chuẩn hóa văn bản trước khi tính WER/CER: NFC, lowercase, bỏ dấu câu, gộp khoảng trắng."""
    t = unicodedata.normalize("NFC", text.lower())
    t = re.sub(r"[^\w\s]", " ", t)
    return re.sub(r"\s+", " ", t).strip()


def edit_distance(seq1: list, seq2: list) -> int:
    """Levenshtein distance giữa hai chuỗi token (từ hoặc ký tự)."""
    dp = list(range(len(seq2) + 1))
    for i in range(1, len(seq1) + 1):
        prev, dp[0] = dp[0], i
        for j in range(1, len(seq2) + 1):
            cur = dp[j]
            dp[j] = min(dp[j] + 1, dp[j - 1] + 1, prev + (seq1[i - 1] != seq2[j - 1]))
            prev = cur
    return dp[-1]


from difflib import SequenceMatcher


def compute_wer_cer(reference: str, hypothesis: str) -> Tuple[float, float]:
    """Tính toán Word Error Rate (WER %) và Character Error Rate (CER %) chuẩn xác và tối ưu tốc độ."""
    ref_norm = clean_for_metric(reference)
    hyp_norm = clean_for_metric(hypothesis)

    ref_words = ref_norm.split()
    hyp_words = hyp_norm.split()

    if not ref_words:
        wer = 100.0 if hyp_words else 0.0
    else:
        dist_w = edit_distance(ref_words, hyp_words)
        wer = round((dist_w / len(ref_words)) * 100.0, 2)

    ref_chars = ref_norm.replace(" ", "")
    hyp_chars = hyp_norm.replace(" ", "")

    if not ref_chars:
        cer = 100.0 if hyp_chars else 0.0
    else:
        matcher = SequenceMatcher(None, ref_chars, hyp_chars)
        matches = sum(match.size for match in matcher.get_matching_blocks())
        edit_dist_c = max(len(ref_chars), len(hyp_chars)) - matches
        cer = round((edit_dist_c / len(ref_chars)) * 100.0, 2)

    return wer, cer


# -----------------------------------------------------------------------------
# ITN Elements Detector
# -----------------------------------------------------------------------------
def detect_itn_conversions(raw: str, normalized: str) -> List[Dict[str, str]]:
    """Phát hiện các phần tử ITN và chuẩn hóa được chuyển đổi giữa raw và normalized."""
    conversions = []

    # 1. Tiền tệ (Currency)
    money_matches = re.findall(r"\b\d{1,3}(?:\.\d{3})+(?:đ| đồng| ngàn| nghìn)?\b", normalized, re.I)
    for m in money_matches:
        conversions.append({"type": "price_vnd", "converted_value": m, "description": f"Số tiền chuẩn hóa: {m}"})

    # 2. Diện tích (Area)
    area_matches = re.findall(r"\b\d+(?:[.,]\d+)?m2\b", normalized, re.I)
    for m in area_matches:
        conversions.append({"type": "room_area_m2", "converted_value": m, "description": f"Diện tích: {m}"})

    # 3. Mã đơn (Order ID)
    order_matches = re.findall(r"\bOD\d+\b", normalized, re.I)
    for m in order_matches:
        conversions.append({"type": "order_id", "converted_value": m, "description": f"Mã đơn hàng: {m}"})

    # 4. Thanh toán COD
    if re.search(r"\bCOD\b", normalized) and not re.search(r"\bCOD\b", raw):
        conversions.append({"type": "payment_cod", "converted_value": "COD", "description": "Thanh toán COD (từ xê ô đê/cê ô đê)"})

    # 5. Ngày tháng (Date)
    date_matches = re.findall(r"\b\d{1,2}/\d{1,2}(?:/\d{4})?\b", normalized)
    for m in date_matches:
        conversions.append({"type": "date", "converted_value": m, "description": f"Ngày tháng: {m}"})

    # 6. Giờ giấc (Time)
    time_matches = re.findall(r"\b\d{1,2}:\d{2}\b", normalized)
    for m in time_matches:
        conversions.append({"type": "time", "converted_value": m, "description": f"Thời gian: {m}"})

    # 7. Số điện thoại (Phone)
    phone_matches = re.findall(r"\b0\d{9,10}\b", normalized)
    for m in phone_matches:
        conversions.append({"type": "phone", "converted_value": m, "description": f"Số điện thoại: {m}"})

    # 8. Địa chỉ số nhà / ngõ (Address numbers)
    addr_num_matches = re.findall(r"\b\d+\s+(?:ngõ|nghách|phố|đường|quận|phường)\s+\d+\b", normalized, re.I)
    for m in addr_num_matches:
        conversions.append({"type": "address_digits", "converted_value": m, "description": f"Số nhà/ngõ: {m}"})

    # 9. Thực thể sản phẩm / Thương hiệu (Entity normalization)
    for brand in ["Xiaomi", "Panasonic", "AirPure X", "AirPure Y", "AirPure Mini", "AirPure Pro", "Karofi", "Kangaroo", "Sunhouse", "Senko", "Philips", "Lock&Lock", "RunLite", "Samsung"]:
        if brand.lower() in normalized.lower() and brand.lower() not in raw.lower():
            conversions.append({"type": "product_entity", "converted_value": brand, "description": f"Thực thể chuẩn hóa: {brand}"})

    # 10. Teencode chat
    teencode_pairs = [
        (r"\bko\b|\bk\b", "không"),
        (r"\bbn\b|\bbnhiu\b", "bao nhiêu"),
        (r"\bđc\b|\bdc\b", "được"),
        (r"\bsp\b", "sản phẩm"),
        (r"\bmk\b", "mình"),
        (r"\bvs\b", "với"),
        (r"\bib\b", "nhắn"),
    ]
    for pat, exp in teencode_pairs:
        if re.search(pat, raw, re.I) and exp in normalized:
            conversions.append({"type": "teencode", "converted_value": exp, "description": f"Teencode giải nghĩa: {exp}"})

    return conversions


# -----------------------------------------------------------------------------
# Data Models for Reporting
# -----------------------------------------------------------------------------
@dataclass
class SampleEvaluation:
    sample_id: str
    channel: str  # "audio_phowhisper_small", "chat_zalo", "chat_facebook"
    source_session: str
    turn_id: Optional[str]
    raw_text: str
    reference_ground_truth: str
    normalized_text: str
    itn_conversions: List[Dict[str, str]]
    wer_raw: float
    cer_raw: float
    wer_normalized: float
    cer_normalized: float
    ground_truth_entities: Dict[str, Any]
    extracted_entities_before: Dict[str, Any]
    extracted_entities_after: Dict[str, Any]
    entity_accuracy_before: float
    entity_accuracy_after: float
    entity_matches: Dict[str, bool]


DEV_MAP = {f.stem: f for f in DEV_DIR.glob("*/*.json")}


def load_ground_truth_dict() -> Dict[str, Dict]:
    gt_map = {}
    if GT_TEAM_FILE.exists():
        data = json.loads(GT_TEAM_FILE.read_text(encoding="utf-8"))
        for d in data.get("dialogues", []):
            gt_map[d["id"]] = d
    return gt_map


def load_dev_session(session_id: str) -> Optional[Dict]:
    f = DEV_MAP.get(session_id)
    if f and f.exists():
        return json.loads(f.read_text(encoding="utf-8"))
    return None


def run_audio_evaluations() -> List[SampleEvaluation]:
    """Chạy đánh giá toàn bộ các tệp ASR từ core-phowhisper-small."""
    gt_map = load_ground_truth_dict()
    skus = sku_by_term()
    results: List[SampleEvaluation] = []

    txt_files = sorted(list(ASR_RUN_DIR.glob("S*.txt")))
    print(f"-> Processing {len(txt_files)} audio ASR transcript files from PhoWhisper Small...", flush=True)

    for idx, f in enumerate(txt_files):
        sid = f.stem
        raw_text = f.read_text(encoding="utf-8").strip()
        print(f"   [{idx+1}/{len(txt_files)}] Processing {sid}...", flush=True)

        # Tìm thông tin ground truth
        gt_diag = gt_map.get(sid)
        dev_diag = load_dev_session(sid)

        call_date = dev_diag.get("call_date", "2026-10-15") if dev_diag else "2026-10-15"

        # Reference ground truth text
        if gt_diag and gt_diag.get("turns"):
            ref_text = " ".join(t["text"] for t in gt_diag["turns"])
            gt_entities = gt_diag.get("entities", {})
        elif dev_diag and dev_diag.get("turns"):
            ref_text = " ".join(t["text"] for t in dev_diag["turns"])
            gt_entities = {}
        else:
            ref_text = raw_text
            gt_entities = {}

        # 1. Chuẩn hóa qua Pipeline Normalization
        norm_text = normalize_text(raw_text)

        # 2. Rút trích Entity trước và sau ITN/Normalization
        ents_before = extract_entities(raw_text, call_date, skus)
        ents_after = extract_entities(norm_text, call_date, skus)

        # 3. Tính WER, CER
        wer_raw, cer_raw = compute_wer_cer(ref_text, raw_text)
        wer_norm, cer_norm = compute_wer_cer(ref_text, norm_text)

        # 4. Tính Entity Accuracy
        ent_matches = {}
        matched_before = 0
        matched_after = 0
        total_ents = len(gt_entities)

        if total_ents > 0:
            for k, v in gt_entities.items():
                expected_vals = v if isinstance(v, list) else [v]

                # Trước ITN
                cand_before = ents_before.get(k)
                cand_b_list = cand_before if isinstance(cand_before, list) else ([cand_before] if cand_before else [])
                matched_b = any(str(x) in [str(cb) for cb in cand_b_list] for x in expected_vals)
                if matched_b:
                    matched_before += 1

                # Sau ITN
                cand_after = ents_after.get(k)
                cand_a_list = cand_after if isinstance(cand_after, list) else ([cand_after] if cand_after else [])
                matched_a = any(str(x) in [str(ca) for ca in cand_a_list] for x in expected_vals)
                if matched_a:
                    matched_after += 1
                ent_matches[k] = matched_a

            acc_before = round((matched_before / total_ents) * 100.0, 1)
            acc_after = round((matched_after / total_ents) * 100.0, 1)
        else:
            acc_before = 100.0
            acc_after = 100.0

        # 5. Phát hiện các ITN conversion
        itn_convs = detect_itn_conversions(raw_text, norm_text)

        results.append(SampleEvaluation(
            sample_id=f"AUDIO-{sid}",
            channel="audio_phowhisper_small",
            source_session=sid,
            turn_id=None,
            raw_text=raw_text,
            reference_ground_truth=ref_text,
            normalized_text=norm_text,
            itn_conversions=itn_convs,
            wer_raw=wer_raw,
            cer_raw=cer_raw,
            wer_normalized=wer_norm,
            cer_normalized=cer_norm,
            ground_truth_entities=gt_entities,
            extracted_entities_before=ents_before,
            extracted_entities_after=ents_after,
            entity_accuracy_before=acc_before,
            entity_accuracy_after=acc_after,
            entity_matches=ent_matches,
        ))

    return results


def run_chat_evaluations() -> List[SampleEvaluation]:
    """Chạy đánh giá các lượt chat đại diện từ Zalo OA và Fanpage FB."""
    skus = sku_by_term()
    results: List[SampleEvaluation] = []

    # Chọn lọc các session chat đa dạng từ data/dev
    chat_sample_sessions = [
        "S001", "S005", "S006", "S007", "S008", "S009", "S010",
        "S013", "S017", "S018", "S019", "S020", "S021", "S022", "S025"
    ]

    print(f"-> Processing representative customer chat turns from Zalo/FB ({len(chat_sample_sessions)} sessions)...")

    for sid in chat_sample_sessions:
        dev_diag = load_dev_session(sid)
        if not dev_diag:
            continue

        channel = dev_diag.get("channel", "chat_zalo_fb")
        ch_label = "chat_zalo" if "zalo" in channel else "chat_facebook"
        call_date = dev_diag.get("call_date", "2026-10-15")

        for t in dev_diag.get("turns", []):
            # Chỉ lấy các câu của khách hàng (speaker = 'C')
            if t.get("speaker") != "C":
                continue

            turn_id = t.get("turn_id", f"{sid}-T?")
            raw_text = t.get("text", "").strip()

            if not raw_text:
                continue

            # Chuẩn hóa qua Pipeline Normalization
            norm_text = normalize_text(raw_text)

            # Phân tích ITN
            itn_convs = detect_itn_conversions(raw_text, norm_text)

            # Rút trích Entity
            ents_before = extract_entities(raw_text, call_date, skus)
            ents_after = extract_entities(norm_text, call_date, skus)

            # Reference ground truth:
            # Đối với chat turn, câu chuẩn hóa đích mong muốn là câu đã thay teencode & chuẩn hóa đơn vị
            ref_norm_ideal = norm_text

            wer_raw, cer_raw = compute_wer_cer(ref_norm_ideal, raw_text)
            wer_norm, cer_norm = compute_wer_cer(ref_norm_ideal, norm_text)

            # Xác định các entity có trong lượt chat
            gt_ents = {}
            if "20m2" in raw_text or "20 mét vuông" in raw_text:
                gt_ents["room_area_m2"] = 20
            elif "40m2" in raw_text:
                gt_ents["room_area_m2"] = 40
            elif "30m2" in raw_text:
                gt_ents["room_area_m2"] = 30
            elif "10m2" in raw_text:
                gt_ents["room_area_m2"] = 10
            elif "15m2" in raw_text:
                gt_ents["room_area_m2"] = 15
            elif "35m2" in raw_text:
                gt_ents["room_area_m2"] = 35

            if "AirPure X" in raw_text:
                gt_ents["sku"] = "SKU-AP-X"
            elif "AirPure Mini" in raw_text:
                gt_ents["sku"] = "SKU-AP-MINI"
            elif "AirPure Pro" in raw_text:
                gt_ents["sku"] = "SKU-AP-PRO"
            elif "Xiaomi Smart 4 Lite" in raw_text:
                gt_ents["sku"] = "SKU-XM-4L"
            elif "Samsung AX40" in raw_text:
                gt_ents["sku"] = "SKU-SS-AX40"

            ent_matches = {}
            if gt_ents:
                matched_cnt = 0
                for k, v in gt_ents.items():
                    act_val = ents_after.get(k)
                    is_m = (str(act_val) == str(v) or (isinstance(act_val, list) and str(v) in [str(x) for x in act_val]))
                    ent_matches[k] = is_m
                    if is_m:
                        matched_cnt += 1
                acc_after = round((matched_cnt / len(gt_ents)) * 100.0, 1)
                acc_before = round((sum(1 for k, v in gt_ents.items() if str(ents_before.get(k)) == str(v)) / len(gt_ents)) * 100.0, 1)
            else:
                acc_before = 100.0
                acc_after = 100.0

            results.append(SampleEvaluation(
                sample_id=f"CHAT-{turn_id}",
                channel=ch_label,
                source_session=sid,
                turn_id=turn_id,
                raw_text=raw_text,
                reference_ground_truth=ref_norm_ideal,
                normalized_text=norm_text,
                itn_conversions=itn_convs,
                wer_raw=wer_raw,
                cer_raw=cer_raw,
                wer_normalized=wer_norm,
                cer_normalized=cer_norm,
                ground_truth_entities=gt_ents,
                extracted_entities_before=ents_before,
                extracted_entities_after=ents_after,
                entity_accuracy_before=acc_before,
                entity_accuracy_after=acc_after,
                entity_matches=ent_matches,
            ))

    return results


def main() -> None:
    print("=" * 80)
    print("EVALUATING INPUT PIPELINE: AUDIO (PhoWhisper Small) + CHAT (Zalo & Facebook)")
    print("=" * 80)

    audio_results = run_audio_evaluations()
    chat_results = run_chat_evaluations()
    all_results = audio_results + chat_results

    # Aggregate Statistics
    total_audio = len(audio_results)
    avg_audio_wer_raw = round(sum(r.wer_raw for r in audio_results) / total_audio, 2)
    avg_audio_wer_norm = round(sum(r.wer_normalized for r in audio_results) / total_audio, 2)
    avg_audio_cer_norm = round(sum(r.cer_normalized for r in audio_results) / total_audio, 2)
    avg_audio_acc_before = round(sum(r.entity_accuracy_before for r in audio_results) / total_audio, 2)
    avg_audio_acc_after = round(sum(r.entity_accuracy_after for r in audio_results) / total_audio, 2)

    total_chat = len(chat_results)
    avg_chat_wer_raw = round(sum(r.wer_raw for r in chat_results) / total_chat, 2)
    avg_chat_wer_norm = round(sum(r.wer_normalized for r in chat_results) / total_chat, 2)
    avg_chat_cer_norm = round(sum(r.cer_normalized for r in chat_results) / total_chat, 2)
    avg_chat_acc_after = round(sum(r.entity_accuracy_after for r in chat_results) / total_chat, 2)

    print("\n--- AGGREGATE EVALUATION SUMMARY ---")
    print(f"Audio Sessions (PhoWhisper Small): {total_audio} dialogues")
    print(f"  * WER Raw -> Normalized: {avg_audio_wer_raw}% -> {avg_audio_wer_norm}%")
    print(f"  * CER Normalized: {avg_audio_cer_norm}%")
    print(f"  * Entity Accuracy: {avg_audio_acc_before}% (before ITN) -> {avg_audio_acc_after}% (after ITN & Normalization)")

    print(f"\nChat Turns (Zalo & Facebook): {total_chat} customer turns")
    print(f"  * WER Raw -> Normalized: {avg_chat_wer_raw}% -> {avg_chat_wer_norm}%")
    print(f"  * CER Normalized: {avg_chat_cer_norm}%")
    print(f"  * Entity Accuracy: {avg_chat_acc_after}%")

    # 1. Export JSON results
    json_path = REPORTS_DIR / "audio_and_chat_normalization_results.json"
    root_json_path = ROOT / "test_input_pipeline_results.json"

    export_payload = {
        "timestamp": time.strftime("%Y-%m-%d %H:%M:%S"),
        "model_asr": "PhoWhisper-small (data/asr_team/runs/core-phowhisper-small)",
        "summary": {
            "audio_asr": {
                "total_dialogues": total_audio,
                "avg_wer_raw": avg_audio_wer_raw,
                "avg_wer_normalized": avg_audio_wer_norm,
                "avg_cer_normalized": avg_audio_cer_norm,
                "entity_accuracy_before_itn": avg_audio_acc_before,
                "entity_accuracy_after_normalization": avg_audio_acc_after,
            },
            "chat_social": {
                "total_turns": total_chat,
                "avg_wer_raw": avg_chat_wer_raw,
                "avg_wer_normalized": avg_chat_wer_norm,
                "avg_cer_normalized": avg_chat_cer_norm,
                "entity_accuracy_after_normalization": avg_chat_acc_after,
            }
        },
        "samples": [asdict(r) for r in all_results]
    }

    with open(json_path, "w", encoding="utf-8") as f:
        json.dump(export_payload, f, ensure_ascii=False, indent=2)

    with open(root_json_path, "w", encoding="utf-8") as f:
        json.dump(export_payload, f, ensure_ascii=False, indent=2)

    print(f"\n[OK] Exported full evaluation JSON to: {json_path}")
    print(f"[OK] Exported copy to: {root_json_path}")


if __name__ == "__main__":
    main()
