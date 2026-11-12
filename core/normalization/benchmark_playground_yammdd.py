from __future__ import annotations

import json
import statistics
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from core.normalization.config import NormalizationConfig
from core.normalization.providers.yammdd_provider import YammddNormalizer

DEFAULT_PLAYGROUND_PATH = Path(__file__).resolve().parent / "playground_samples.json"
DEFAULT_OUTPUT_PATH = Path(__file__).resolve().parent / "playground_results_yammdd.json"


def run_benchmark(
    samples_path: Path = DEFAULT_PLAYGROUND_PATH,
    output_path: Path = DEFAULT_OUTPUT_PATH,
    config: NormalizationConfig | None = None,
) -> dict[str, Any]:
    exec_start = time.perf_counter()

    cfg = config or NormalizationConfig.from_env()
    print(f"Loading dataset from: {samples_path}")
    raw_payload = json.loads(samples_path.read_text(encoding="utf-8-sig"))
    sample_list = raw_payload.get("samples", [])
    if not isinstance(sample_list, list):
        raise ValueError("playground_samples.json must contain a 'samples' array.")

    print(f"Initializing YammddNormalizer with model: {cfg.model_id} on device: {cfg.device}")
    normalizer = YammddNormalizer(cfg)

    # 1. Warm load model once
    t_load_start = time.perf_counter()
    normalizer._load()
    model_load_time_ms = (time.perf_counter() - t_load_start) * 1000.0
    print(f"Model loaded successfully in {model_load_time_ms:.2f} ms. Resolved device: {normalizer._resolved_device}")

    results: list[dict[str, Any]] = []
    latencies: list[float] = []
    success_count = 0
    fail_count = 0

    for idx, sample_item in enumerate(sample_list):
        # Handle both string array or object array with 'id' and 'text'
        if isinstance(sample_item, str):
            sample_id = f"sample_{idx + 1:03d}"
            input_text = sample_item
        elif isinstance(sample_item, dict):
            sample_id = str(sample_item.get("id", f"sample_{idx + 1:03d}"))
            input_text = sample_item.get("text") or sample_item.get("input_text", "")
        else:
            continue

        print(f"[{idx + 1}/{len(sample_list)}] Normalizing: {input_text}")
        t0 = time.perf_counter()
        res = normalizer.normalize(input_text)
        sample_lat = (time.perf_counter() - t0) * 1000.0

        input_tokens = None
        output_tokens = None
        if normalizer._tokenizer:
            try:
                input_tokens = len(normalizer._tokenizer.encode(input_text))
                output_tokens = len(normalizer._tokenizer.encode(res.text))
            except Exception:
                pass

        if res.success:
            success_count += 1
            latencies.append(sample_lat)
            status = "success"
            err = None
        else:
            fail_count += 1
            status = "error"
            err = res.warning or "inference_failed"

        results.append(
            {
                "id": sample_id,
                "original": input_text,
                "normalized": res.text,
                "inference_time_ms": round(sample_lat, 2),
                "input_tokens": input_tokens,
                "output_tokens": output_tokens,
                "status": status,
                "error": err,
            }
        )

    exec_total_ms = (time.perf_counter() - exec_start) * 1000.0
    total_inf_ms = sum(latencies)

    avg_lat = statistics.mean(latencies) if latencies else 0.0
    med_lat = statistics.median(latencies) if latencies else 0.0
    min_lat = min(latencies) if latencies else 0.0
    max_lat = max(latencies) if latencies else 0.0

    # Calculate 95th percentile
    if latencies:
        sorted_lat = sorted(latencies)
        p95_idx = max(0, int(0.95 * len(sorted_lat)) - 1)
        p95_lat = sorted_lat[p95_idx]
    else:
        p95_lat = 0.0

    metadata = {
        "model_id": cfg.model_id,
        "provider": cfg.provider,
        "dataset": samples_path.name,
        "total_samples": len(results),
        "successful_samples": success_count,
        "failed_samples": fail_count,
        "device": normalizer._resolved_device or "cpu",
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "model_load_time_ms": round(model_load_time_ms, 2),
        "total_inference_time_ms": round(total_inf_ms, 2),
        "total_execution_time_ms": round(exec_total_ms, 2),
        "average_inference_time_ms": round(avg_lat, 2),
        "median_inference_time_ms": round(med_lat, 2),
        "p95_inference_time_ms": round(p95_lat, 2),
        "min_inference_time_ms": round(min_lat, 2),
        "max_inference_time_ms": round(max_lat, 2),
    }

    final_payload = {
        "metadata": metadata,
        "results": results,
    }

    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(final_payload, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\nBenchmark completed successfully! Results written to: {output_path}")
    return final_payload


if __name__ == "__main__":
    run_benchmark()
