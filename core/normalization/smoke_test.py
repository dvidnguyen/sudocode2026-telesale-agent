"""Real inference smoke test for local Vietnamese error correction normalization."""

from __future__ import annotations

import sys
import time

from core.normalization.config import NormalizationConfig
from core.normalization.normalizer import TextNormalizer
from core.normalization.validators import validate_critical_literals

SAMPLES = [
    "sp nay co ship cod k a",
    "e muon mua 2 sp gia 500k",
    "bh sp nay bao lau",
    "tt cod dc k",
    "shop oi con hang k",
    "mua 2 cai co dc fix gia k",
    "cho mk hoi sp nay con size M k",
    "ko biet sp nay co tot ko",
    "khach muon doi size nhung chua nhan dc hang",
]


def run_smoke_test() -> None:
    print("=" * 70)
    print("REAL LOCAL INFERENCE SMOKE TEST: yammdd/vietnamese-error-correction")
    print("=" * 70)

    config = NormalizationConfig.from_env()
    print(f"Provider:        {config.provider}")
    print(f"Model ID:        {config.model_id}")
    print(f"Device:          {config.device}")
    print(f"Num beams:       {config.num_beams}")
    print(f"Max new tokens:  {config.max_new_tokens}")
    print("-" * 70)

    load_start = time.perf_counter()
    normalizer = TextNormalizer(config)
    print("Normalizer initialized (lazy loading active)...")

    for i, original in enumerate(SAMPLES, start=1):
        t0 = time.perf_counter()
        result = normalizer.normalize(original)
        total_latency = (time.perf_counter() - t0) * 1000.0

        meta = result.metadata
        inference_latency = meta.get("provider_latency_ms", total_latency)
        init_latency = meta.get("client_initialization_latency_ms", 0.0)
        success = meta.get("model_inference_success", False)
        needs_review = result.status == "needs_review"
        literal_valid = validate_critical_literals(original, result.normalized_text or "")

        print(f"\n[Sample {i}/{len(SAMPLES)}]")
        print(f"  Original text:              {original}")
        print(f"  Generated normalized text:  {result.normalized_text}")
        print(f"  Status:                     {result.status}")
        print(f"  Model inference success:    {success}")
        print(f"  Critical literal valid:     {literal_valid}")
        print(f"  Needs review required:      {needs_review}")
        print(f"  Inference latency:          {inference_latency:.2f} ms (total: {total_latency:.2f} ms)")
        if init_latency > 0:
            print(f"  Model load latency:         {init_latency:.2f} ms")
        if result.warnings:
            print(f"  Warnings:                   {', '.join(result.warnings)}")

    print("\n" + "=" * 70)
    print(f"Smoke test completed in {time.perf_counter() - load_start:.2f} s")
    print("=" * 70)


if __name__ == "__main__":
    from dotenv import load_dotenv

    load_dotenv()
    run_smoke_test()
