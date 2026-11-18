from __future__ import annotations

import json
import os
import sys
import time
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

# Ensure project root is in sys.path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from core.normalization.domain import DomainCorrector
from core.normalization.entity_matching import (
    AliasStatus,
    DecisionType,
    PhoneticMatchingConfig,
    get_matcher,
)


@dataclass
class BenchmarkItem:
    item_id: str
    query_phrase: str
    context: str
    expected_entity: Optional[str]  # None if negative (should not correct)
    expected_decision: DecisionType  # AUTO_CORRECT, UNCERTAIN, KEEP_ORIGINAL
    category_type: str  # "positive_brand", "positive_model", "candidate_verify", "negative_homophone", "negative_ecommerce"


BENCHMARK_DATASET: List[BenchmarkItem] = [
    # 1. Positive Brand ASR Errors
    BenchmarkItem("POS-01", "sao mi", "chị muốn hỏi mua máy lọc không khí sao mi", "Xiaomi", DecisionType.AUTO_CORRECT, "positive_brand"),
    BenchmarkItem("POS-02", "sau mi", "bên em còn quạt sau mi không", "Xiaomi", DecisionType.AUTO_CORRECT, "positive_brand"),
    BenchmarkItem("POS-03", "pan na sô ních", "tư vấn cho anh quạt pan na sô ních", "Panasonic", DecisionType.AUTO_CORRECT, "positive_brand"),
    BenchmarkItem("POS-04", "ka rô phi", "máy lọc nước ka rô phi có sẵn hàng không", "Karofi", DecisionType.AUTO_CORRECT, "positive_brand"),
    BenchmarkItem("POS-05", "kang ga ru", "báo giá máy lọc nước kang ga ru 10 lõi", "Kangaroo", DecisionType.AUTO_CORRECT, "positive_brand"),
    BenchmarkItem("POS-06", "săn hao", "bên mình có bán nồi chiên săn hao không", "Sunhouse", DecisionType.AUTO_CORRECT, "positive_brand"),
    BenchmarkItem("POS-07", "sen cô", "cho chị đặt hai cái quạt sen cô treo tường", "Senko", DecisionType.AUTO_CORRECT, "positive_brand"),
    BenchmarkItem("POS-08", "phi líp", "nồi chiên không dầu phi líp dung tích bao nhiêu", "Philips", DecisionType.AUTO_CORRECT, "positive_brand"),
    BenchmarkItem("POS-09", "lóc en lóc", "bình giữ nhiệt lóc en lóc giá bao nhiêu", "Lock&Lock", DecisionType.AUTO_CORRECT, "positive_brand"),
    BenchmarkItem("POS-10", "run lai", "chị mua đôi giày thể thao run lai", "RunLite", DecisionType.AUTO_CORRECT, "positive_brand"),

    # 2. Positive Model / SKU ASR Errors
    BenchmarkItem("POS-11", "e pi ích", "ừ thế chốt cho chị con e pi ích nhé giao về trần quốc hoàn", "AirPure X", DecisionType.AUTO_CORRECT, "positive_model"),
    BenchmarkItem("POS-12", "e pia x", "cho chị lấy máy lọc e pia x dùng cho phòng 25m2", "AirPure X", DecisionType.AUTO_CORRECT, "positive_model"),
    BenchmarkItem("POS-13", "e pia y", "nhà chị phòng 30 mét vuông thì lấy con e pia y đúng không", "AirPure Y", DecisionType.AUTO_CORRECT, "positive_model"),
    BenchmarkItem("POS-14", "e pi mi ni", "con e pi mi ni để bàn phòng làm việc còn không em", "AirPure Mini", DecisionType.AUTO_CORRECT, "positive_model"),
    BenchmarkItem("POS-15", "e pi pro", "phòng khách 45m2 chị lấy e pi pro được không", "AirPure Pro", DecisionType.AUTO_CORRECT, "positive_model"),

    # 3. Candidates Requiring Verification (Alias Governance: CANDIDATE -> UNCERTAIN)
    BenchmarkItem("CAN-01", "em bi ích", "hôm trước chị xem thấy báo con em bi ích cho phòng ngủ", "AirPure X", DecisionType.UNCERTAIN, "candidate_verify"),
    BenchmarkItem("CAN-02", "npx", "hôm trước chị nhắn facebook hỏi con npx cho phòng ngủ 20m2", "AirPure X", DecisionType.UNCERTAIN, "candidate_verify"),
    BenchmarkItem("CAN-03", "biaz", "dạ chị hoa em biaz vẫn hợp phòng 20 mét vuông", "AirPure X", DecisionType.UNCERTAIN, "candidate_verify"),
    BenchmarkItem("CAN-04", "fbx", "con máy lọc fbx bên em có màng lọc hepa không", "AirPure X", DecisionType.UNCERTAIN, "candidate_verify"),

    # 4. Hard Negatives (Rejected / Insufficient Evidence -> KEEP_ORIGINAL)
    BenchmarkItem("NEG-01", "fps", "điện thoại chơi game mượt 60 fps không em", None, DecisionType.KEEP_ORIGINAL, "hard_negative"),
    BenchmarkItem("NEG-02", "npx", "cài đặt thư viện npx react native", None, DecisionType.KEEP_ORIGINAL, "hard_negative"),
    BenchmarkItem("NEG-03", "biaz", "biaz", None, DecisionType.KEEP_ORIGINAL, "hard_negative"),

    # 5. Non-entity Vietnamese Homophones / Everyday Phrases (KEEP_ORIGINAL)
    BenchmarkItem("HOM-01", "hàng thật", "máy này là hàng thật chính hãng không em", None, DecisionType.KEEP_ORIGINAL, "negative_homophone"),
    BenchmarkItem("HOM-02", "phòng ngủ", "chị cần mua máy lọc cho phòng ngủ", None, DecisionType.KEEP_ORIGINAL, "negative_homophone"),
    BenchmarkItem("HOM-03", "thanh toán", "chị thanh toán tiền khi nhận hàng nhé", None, DecisionType.KEEP_ORIGINAL, "negative_homophone"),
    BenchmarkItem("HOM-04", "bảo hành", "sản phẩm có được bảo hành hai năm không", None, DecisionType.KEEP_ORIGINAL, "negative_homophone"),
    BenchmarkItem("HOM-05", "chốt đơn", "ừ em chốt đơn gửi về địa chỉ cho chị nhé", None, DecisionType.KEEP_ORIGINAL, "negative_homophone"),

    # 6. Non-entity E-commerce Terms & PII / Codes (KEEP_ORIGINAL)
    BenchmarkItem("ECOM-01", "size l", "lấy cho anh áo khoác size l nhé", None, DecisionType.KEEP_ORIGINAL, "negative_ecommerce"),
    BenchmarkItem("ECOM-02", "freeship", "đơn này có được freeship không em", None, DecisionType.KEEP_ORIGINAL, "negative_ecommerce"),
    BenchmarkItem("ECOM-03", "voucher", "áp dụng mã voucher giảm giá 50k", None, DecisionType.KEEP_ORIGINAL, "negative_ecommerce"),
]


@dataclass
class BenchmarkEvaluationResult:
    item_id: str
    query_phrase: str
    expected_entity: Optional[str]
    expected_decision: DecisionType
    predicted_entity: Optional[str]
    predicted_decision: DecisionType
    phonetic_similarity: float
    context_similarity: float
    combined_score: float
    top_candidates: List[str]
    latency_ms: float
    is_decision_correct: bool
    is_entity_correct: bool
    is_false_correction: bool


@dataclass
class ConfigurationBenchmarkSummary:
    config_name: str
    total_samples: int
    positive_samples: int
    negative_samples: int
    true_positives: int
    false_positives: int
    false_negatives: int
    true_negatives: int
    precision: float
    recall: float
    f1_score: float
    false_correction_rate: float
    auto_correct_precision: float
    top1_recall: float
    top5_recall: float
    avg_latency_ms: float


def run_benchmark_baseline() -> Tuple[ConfigurationBenchmarkSummary, List[BenchmarkEvaluationResult]]:
    """Cấu hình 1: Baseline (Chỉ sử dụng Regex + Lexicon của DomainCorrector hiện tại)."""
    dc = DomainCorrector()
    results: List[BenchmarkEvaluationResult] = []
    t_start = time.perf_counter()

    for item in BENCHMARK_DATASET:
        t0 = time.perf_counter()
        # Chạy baseline domain correction trên câu context
        res = dc.correct(item.query_phrase)
        lat = (time.perf_counter() - t0) * 1000.0

        corrected_text = res.text
        has_correction = (corrected_text != item.query_phrase)

        pred_decision = DecisionType.AUTO_CORRECT if has_correction else DecisionType.KEEP_ORIGINAL
        pred_entity = corrected_text if has_correction else None

        is_dec_corr = (pred_decision == item.expected_decision)
        is_ent_corr = False
        if item.expected_entity:
            is_ent_corr = (pred_entity == item.expected_entity)
        else:
            is_ent_corr = (pred_entity is None)

        is_fc = (item.expected_entity is None and pred_decision == DecisionType.AUTO_CORRECT)

        results.append(BenchmarkEvaluationResult(
            item_id=item.item_id,
            query_phrase=item.query_phrase,
            expected_entity=item.expected_entity,
            expected_decision=item.expected_decision,
            predicted_entity=pred_entity,
            predicted_decision=pred_decision,
            phonetic_similarity=1.0 if has_correction else 0.0,
            context_similarity=0.0,
            combined_score=1.0 if has_correction else 0.0,
            top_candidates=[pred_entity] if pred_entity else [],
            latency_ms=round(lat, 3),
            is_decision_correct=is_dec_corr,
            is_entity_correct=is_ent_corr,
            is_false_correction=is_fc,
        ))

    summary = _calculate_summary("Baseline (Regex + Lexicon)", results)
    return summary, results


def run_benchmark_phonetic_only() -> Tuple[ConfigurationBenchmarkSummary, List[BenchmarkEvaluationResult]]:
    """Cấu hình 2: Phonetic-only (Chỉ dùng tương đồng âm vị, weight_context=0.0, bỏ qua Alias Governance)."""
    cfg = PhoneticMatchingConfig(
        enabled=True,
        weight_phoneme=0.55,
        weight_syllable=0.35,
        weight_alias=0.10,
        weight_context=0.0,  # Không xét ngữ cảnh
        auto_correct_threshold=0.75,
        uncertain_threshold=0.60,
    )
    matcher = get_matcher(cfg)
    results: List[BenchmarkEvaluationResult] = []

    for item in BENCHMARK_DATASET:
        t0 = time.perf_counter()
        res = matcher.match_phrase(item.query_phrase, context_text="")  # rỗng ngữ cảnh
        lat = (time.perf_counter() - t0) * 1000.0

        top1 = res.top_candidate
        pred_entity = top1.canonical_name if (res.decision == DecisionType.AUTO_CORRECT and top1) else None

        is_dec_corr = (res.decision == item.expected_decision)
        if item.expected_entity:
            is_ent_corr = (pred_entity == item.expected_entity)
        else:
            is_ent_corr = (pred_entity is None)

        is_fc = (item.expected_entity is None and res.decision == DecisionType.AUTO_CORRECT)

        results.append(BenchmarkEvaluationResult(
            item_id=item.item_id,
            query_phrase=item.query_phrase,
            expected_entity=item.expected_entity,
            expected_decision=item.expected_decision,
            predicted_entity=pred_entity,
            predicted_decision=res.decision,
            phonetic_similarity=top1.phonetic_similarity if top1 else 0.0,
            context_similarity=0.0,
            combined_score=top1.combined_score if top1 else 0.0,
            top_candidates=[c.canonical_name for c in res.all_candidates[:3]],
            latency_ms=round(lat, 3),
            is_decision_correct=is_dec_corr,
            is_entity_correct=is_ent_corr,
            is_false_correction=is_fc,
        ))

    summary = _calculate_summary("Phonetic-Only", results)
    return summary, results


def run_benchmark_hybrid() -> Tuple[ConfigurationBenchmarkSummary, List[BenchmarkEvaluationResult]]:
    """Cấu hình 3: Hybrid (Phonetic Analysis + Alias Governance + Context Scoring)."""
    cfg = PhoneticMatchingConfig(
        enabled=True,
        weight_phoneme=0.35,
        weight_syllable=0.30,
        weight_alias=0.15,
        weight_context=0.20,
        auto_correct_threshold=0.80,
        uncertain_threshold=0.65,
        min_margin_top2=0.08,
    )
    matcher = get_matcher(cfg)
    results: List[BenchmarkEvaluationResult] = []

    for item in BENCHMARK_DATASET:
        t0 = time.perf_counter()
        res = matcher.match_phrase(item.query_phrase, context_text=item.context)
        lat = (time.perf_counter() - t0) * 1000.0

        top1 = res.top_candidate
        pred_entity = top1.canonical_name if (res.decision == DecisionType.AUTO_CORRECT and top1) else None

        is_dec_corr = (res.decision == item.expected_decision)
        if item.expected_entity:
            is_ent_corr = (pred_entity == item.expected_entity)
        else:
            is_ent_corr = (pred_entity is None)

        is_fc = (item.expected_entity is None and res.decision == DecisionType.AUTO_CORRECT)

        results.append(BenchmarkEvaluationResult(
            item_id=item.item_id,
            query_phrase=item.query_phrase,
            expected_entity=item.expected_entity,
            expected_decision=item.expected_decision,
            predicted_entity=pred_entity,
            predicted_decision=res.decision,
            phonetic_similarity=top1.phonetic_similarity if top1 else 0.0,
            context_similarity=top1.context_similarity if top1 else 0.0,
            combined_score=top1.combined_score if top1 else 0.0,
            top_candidates=[c.canonical_name for c in res.all_candidates[:3]],
            latency_ms=round(lat, 3),
            is_decision_correct=is_dec_corr,
            is_entity_correct=is_ent_corr,
            is_false_correction=is_fc,
        ))

    summary = _calculate_summary("Hybrid (Phonetic + Alias + Context)", results)
    return summary, results


def _calculate_summary(name: str, results: List[BenchmarkEvaluationResult]) -> ConfigurationBenchmarkSummary:
    total = len(results)
    positives = [r for r in results if r.expected_entity is not None]
    negatives = [r for r in results if r.expected_entity is None]

    # TP: Expected entity exists and was correctly predicted (AUTO_CORRECT)
    tp = sum(1 for r in positives if r.expected_decision == DecisionType.AUTO_CORRECT and r.predicted_entity == r.expected_entity)
    # FP: Negative sample that got auto-corrected to an entity, OR wrong entity auto-corrected
    fp = sum(1 for r in results if r.predicted_decision == DecisionType.AUTO_CORRECT and (r.expected_entity is None or r.predicted_entity != r.expected_entity))
    # FN: Expected auto-correct entity but failed to auto-correct
    fn = sum(1 for r in positives if r.expected_decision == DecisionType.AUTO_CORRECT and (r.predicted_decision != DecisionType.AUTO_CORRECT or r.predicted_entity != r.expected_entity))
    # TN: Correctly kept original or marked uncertain when expected
    tn = sum(1 for r in results if r.expected_decision != DecisionType.AUTO_CORRECT and r.predicted_decision == r.expected_decision)

    prec = round(tp / (tp + fp), 4) if (tp + fp) > 0 else 0.0
    rec = round(tp / (tp + fn), 4) if (tp + fn) > 0 else 0.0
    f1 = round(2 * prec * rec / (prec + rec), 4) if (prec + rec) > 0 else 0.0

    fcr = round(sum(1 for r in negatives if r.predicted_decision == DecisionType.AUTO_CORRECT) / len(negatives), 4) if negatives else 0.0
    auto_prec = round(tp / sum(1 for r in results if r.predicted_decision == DecisionType.AUTO_CORRECT), 4) if any(r.predicted_decision == DecisionType.AUTO_CORRECT for r in results) else 1.0

    # Top-1 and Top-5 Recall on Positive Samples
    top1_hits = 0
    top5_hits = 0
    for r in positives:
        if r.top_candidates:
            if r.top_candidates[0] == r.expected_entity:
                top1_hits += 1
            if r.expected_entity in r.top_candidates:
                top5_hits += 1

    top1_rec = round(top1_hits / len(positives), 4) if positives else 0.0
    top5_rec = round(top5_hits / len(positives), 4) if positives else 0.0
    avg_lat = round(sum(r.latency_ms for r in results) / total, 3)

    return ConfigurationBenchmarkSummary(
        config_name=name,
        total_samples=total,
        positive_samples=len(positives),
        negative_samples=len(negatives),
        true_positives=tp,
        false_positives=fp,
        false_negatives=fn,
        true_negatives=tn,
        precision=prec,
        recall=rec,
        f1_score=f1,
        false_correction_rate=fcr,
        auto_correct_precision=auto_prec,
        top1_recall=top1_rec,
        top5_recall=top5_rec,
        avg_latency_ms=avg_lat,
    )


def main() -> None:
    print("=" * 80)
    print("RUNNING BENCHMARK: BASELINE vs PHONETIC-ONLY vs HYBRID")
    print("=" * 80)

    sum_baseline, res_baseline = run_benchmark_baseline()
    sum_phonetic, res_phonetic = run_benchmark_phonetic_only()
    sum_hybrid, res_hybrid = run_benchmark_hybrid()

    summaries = [sum_baseline, sum_phonetic, sum_hybrid]

    print("\n--- BENCHMARK SUMMARY TABLE ---")
    header = f"{'Configuration':<35} | {'Prec':<7} | {'Recall':<7} | {'F1':<7} | {'FCR':<7} | {'Top-1':<7} | {'Top-5':<7} | {'Latency':<8}"
    print(header)
    print("-" * len(header))
    for s in summaries:
        print(f"{s.config_name:<35} | {s.precision:<7.4f} | {s.recall:<7.4f} | {s.f1_score:<7.4f} | {s.false_correction_rate:<7.4f} | {s.top1_recall:<7.4f} | {s.top5_recall:<7.4f} | {s.avg_latency_ms:<8.2f}ms")

    # Export results to JSON
    reports_dir = Path("reports")
    reports_dir.mkdir(parents=True, exist_ok=True)
    out_file = reports_dir / "benchmark_results.json"

    export_payload = {
        "timestamp": time.strftime("%Y-%m-%d %H:%M:%S"),
        "total_dataset_items": len(BENCHMARK_DATASET),
        "configurations": [asdict(s) for s in summaries],
        "detailed_results": {
            "baseline": [asdict(r) for r in res_baseline],
            "phonetic_only": [asdict(r) for r in res_phonetic],
            "hybrid": [asdict(r) for r in res_hybrid],
        }
    }

    with open(out_file, "w", encoding="utf-8") as f:
        json.dump(export_payload, f, ensure_ascii=False, indent=2)

    print(f"\nSaved detailed benchmark JSON to: {out_file.resolve()}")


if __name__ == "__main__":
    main()
