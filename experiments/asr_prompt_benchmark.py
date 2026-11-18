"""Benchmark script for ASR Initial Prompt: Baseline vs Domain Prompt vs Product-Specific Prompt.

Runs PhoWhisper-small (via Faster-Whisper backend) on real telesale audio hotline sessions.
Measures WER, CER, Brand & Product Recognition, False Insertion, Latency, and Token Count.
"""

from __future__ import annotations

import json
import logging
import re
import unicodedata
from dataclasses import asdict, dataclass
from pathlib import Path
from time import perf_counter

from core.asr.config import ASRConfig
from core.asr.evaluate import _edit_distance, _scoring_text
from core.asr.service import ASRService

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
_LOGGER = logging.getLogger(__name__)

BENCHMARK_SESSIONS = [
    {
        "id": "S002",
        "audio": "data/asr_team/audio16k/S002.wav",
        "target_product": "AirPure X",
        "target_brand": "AirPure",
        "entities": ["AirPure X", "COD", "freeship"],
        "unrelated_brands": ["Xiaomi", "Panasonic", "Karofi", "Combi"],
    },
    {
        "id": "S011",
        "audio": "data/asr_team/audio16k/S011.wav",
        "target_product": "Xiaomi Smart 4 Pro",
        "target_brand": "Xiaomi",
        "entities": ["Xiaomi Smart 4 Pro", "Senko TS16", "Xiaomi", "Panasonic", "inverter"],
        "unrelated_brands": ["AirPure", "Karofi", "Combi", "Joie"],
    },
    {
        "id": "S012",
        "audio": "data/asr_team/audio16k/S012.wav",
        "target_product": "Samsung AX40",
        "target_brand": "Samsung",
        "entities": ["Samsung AX40", "Samsung", "COD", "freeship"],
        "unrelated_brands": ["Panasonic", "Senko", "Philips", "Joie"],
    },
    {
        "id": "S023",
        "audio": "data/asr_team/audio16k/S023.wav",
        "target_product": "Senko TS16",
        "target_brand": "Senko",
        "entities": ["Senko TS16", "Senko"],
        "unrelated_brands": ["Xiaomi", "AirPure", "Combi", "Samsung"],
    },
    {
        "id": "S040",
        "audio": "data/asr_team/audio16k/S040.wav",
        "target_product": "RO Karofi 9 lõi",
        "target_brand": "Karofi",
        "entities": ["Karofi", "RO", "COD"],
        "unrelated_brands": ["Xiaomi", "AirPure", "Philips", "Senko"],
    },
    {
        "id": "S130",
        "audio": "data/asr_team/audio16k/S130.wav",
        "target_product": "RunLite 2 Pro",
        "target_brand": "RunLite",
        "entities": ["RunLite", "size 43", "COD-0"],
        "unrelated_brands": ["Xiaomi", "Panasonic", "Karofi", "Combi"],
    },
    {
        "id": "S146",
        "audio": "data/asr_team/audio16k/S146.wav",
        "target_product": "Joie Pact",
        "target_brand": "Joie",
        "entities": ["Combi", "Joie Pact", "Joie"],
        "unrelated_brands": ["Xiaomi", "AirPure", "Samsung", "Senko"],
    },
]


def load_ground_truth(gt_path: Path) -> dict[str, str]:
    raw = json.loads(gt_path.read_text(encoding="utf-8"))
    dialogues = raw.get("dialogues", [])
    out = {}
    for d in dialogues:
        out[d["id"]] = d.get("full_text", "")
    return out


def compute_metrics(reference: str, hypothesis: str) -> tuple[float, float]:
    ref_norm = _scoring_text(reference)
    hyp_norm = _scoring_text(hypothesis)
    ref_words = ref_norm.split()
    hyp_words = hyp_norm.split()

    if not ref_words:
        return 0.0, 0.0

    word_errs = _edit_distance(ref_words, hyp_words)
    char_errs = _edit_distance(list(ref_norm), list(hyp_norm))

    wer = word_errs / len(ref_words)
    cer = char_errs / max(len(ref_norm), 1)
    return wer, cer


def check_entities(text: str, entities: list[str]) -> dict[str, bool]:
    text_lower = text.lower()
    return {ent: ent.lower() in text_lower for ent in entities}


def check_false_insertions(text: str, unrelated_brands: list[str]) -> list[str]:
    text_lower = text.lower()
    inserted = []
    for brand in unrelated_brands:
        if brand.lower() in text_lower:
            inserted.append(brand)
    return inserted


def run_benchmark():
    gt_map = load_ground_truth(Path("data/asr_team/ground_truth.json"))
    results = []

    # Method 1: Baseline (Prompt disabled)
    cfg_base = ASRConfig.from_env({
        "ASR_BACKEND": "faster_whisper",
        "ASR_MODEL": r"D:\models\asr\ctranslate2\phowhisper\small",
        "ASR_DEVICE": "cpu",
        "ASR_COMPUTE_TYPE": "int8",
        "ASR_PROMPT_ENABLED": "false",
    })
    service_base = ASRService(config=cfg_base)

    # Method 2: Domain-Aware Prompt
    cfg_domain = ASRConfig.from_env({
        "ASR_BACKEND": "faster_whisper",
        "ASR_MODEL": r"D:\models\asr\ctranslate2\phowhisper\small",
        "ASR_DEVICE": "cpu",
        "ASR_COMPUTE_TYPE": "int8",
        "ASR_PROMPT_ENABLED": "true",
        "ASR_PROMPT_STRATEGY": "domain_aware",
        "ASR_MAX_PROMPT_TERMS": "25",
        "ASR_MAX_PROMPT_TOKENS": "80",
    })
    service_domain = ASRService(config=cfg_domain)

    _LOGGER.info("Starting ASR Initial Prompt Benchmark on %d sessions...", len(BENCHMARK_SESSIONS))

    for item in BENCHMARK_SESSIONS:
        session_id = item["id"]
        audio_path = Path(item["audio"])
        if not audio_path.exists():
            _LOGGER.warning("Audio not found: %s", audio_path)
            continue

        gt = gt_map.get(session_id, "")
        _LOGGER.info("--- Testing Session %s (Duration ~%.1fs) ---", session_id, audio_path.stat().st_size / 32000.0)

        # 1. Baseline
        t0 = perf_counter()
        res_base = service_base.transcribe(audio_path)
        lat_base = (perf_counter() - t0) * 1000.0
        txt_base = res_base.raw_text or ""
        wer_base, cer_base = compute_metrics(gt, txt_base)
        ent_base = check_entities(txt_base, item["entities"])
        fi_base = check_false_insertions(txt_base, item["unrelated_brands"])

        # 2. Domain-Aware Prompt
        t0 = perf_counter()
        res_domain = service_domain.transcribe(audio_path)
        lat_domain = (perf_counter() - t0) * 1000.0
        txt_domain = res_domain.raw_text or ""
        wer_domain, cer_domain = compute_metrics(gt, txt_domain)
        ent_domain = check_entities(txt_domain, item["entities"])
        fi_domain = check_false_insertions(txt_domain, item["unrelated_brands"])

        # 3. Product-Specific Prompt (context_terms prioritized)
        t0 = perf_counter()
        res_product = service_domain.transcribe(
            audio_path,
            context_terms=[item["target_product"], item["target_brand"]],
        )
        lat_product = (perf_counter() - t0) * 1000.0
        txt_product = res_product.raw_text or ""
        wer_product, cer_product = compute_metrics(gt, txt_product)
        ent_product = check_entities(txt_product, item["entities"])
        fi_product = check_false_insertions(txt_product, item["unrelated_brands"])

        session_result = {
            "session_id": session_id,
            "target_product": item["target_product"],
            "target_brand": item["target_brand"],
            "ground_truth": gt,
            "baseline": {
                "transcript": txt_base,
                "wer": round(wer_base, 4),
                "cer": round(cer_base, 4),
                "latency_ms": round(lat_base, 1),
                "entities_found": ent_base,
                "false_insertions": fi_base,
            },
            "domain_prompt": {
                "prompt_used": res_domain.metadata.get("initial_prompt", ""),
                "transcript": txt_domain,
                "wer": round(wer_domain, 4),
                "cer": round(cer_domain, 4),
                "latency_ms": round(lat_domain, 1),
                "entities_found": ent_domain,
                "false_insertions": fi_domain,
            },
            "product_prompt": {
                "prompt_used": res_product.metadata.get("initial_prompt", ""),
                "transcript": txt_product,
                "wer": round(wer_product, 4),
                "cer": round(cer_product, 4),
                "latency_ms": round(lat_product, 1),
                "entities_found": ent_product,
                "false_insertions": fi_product,
            },
        }
        results.append(session_result)
        _LOGGER.info(
            "Session %s: WER Base=%.3f, WER Domain=%.3f, WER Product=%.3f",
            session_id, wer_base, wer_domain, wer_product,
        )

    out_file = Path("experiments/asr_benchmark_results.json")
    out_file.parent.mkdir(parents=True, exist_ok=True)
    out_file.write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")
    _LOGGER.info("Benchmark complete! Saved results to %s", out_file)


if __name__ == "__main__":
    run_benchmark()
