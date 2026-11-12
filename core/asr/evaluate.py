from __future__ import annotations

import argparse
import json
import re
import sys
import unicodedata
from pathlib import Path
from typing import Any

from core.asr.config import ASRConfig
from core.asr.service import ASRService
from core.normalization.normalizer import TextNormalizer


def _percentile(values: list[float], p: float) -> float | None:
    if not values:
        return None
    s = sorted(values)
    k = (len(s) - 1) * p
    f = int(k)
    c = f + 1
    if c < len(s):
        return s[f] + (k - f) * (s[c] - s[f])
    return s[f]


def evaluate_asr_dataset(
    dataset_path: str | Path,
    config: ASRConfig | None = None,
    normalizer: TextNormalizer | None = None,
) -> dict[str, Any]:
    path = Path(dataset_path)
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"Could not read ASR evaluation dataset: {path}") from exc
    samples = payload.get("samples") if isinstance(payload, dict) else None
    if not isinstance(samples, list) or not samples:
        raise ValueError("ASR dataset must contain a non-empty 'samples' array.")
    if any(
        not isinstance(sample, dict)
        or not isinstance(sample.get("audio"), str)
        or not isinstance(sample.get("reference"), str)
        for sample in samples
    ):
        raise ValueError("Every ASR sample requires string 'audio' and 'reference' fields.")

    selected_config = config or ASRConfig.from_env()
    service = ASRService(config=selected_config)
    normalizer_inst = normalizer or TextNormalizer()

    raw_word_errors = reference_words = raw_char_errors = reference_chars = 0
    norm_word_errors = norm_char_errors = 0
    failures: list[dict[str, str]] = []
    latencies: list[float] = []
    rtfs: list[float] = []

    for index, sample in enumerate(samples):
        audio_path = Path(sample["audio"])
        if not audio_path.is_absolute():
            audio_path = path.parent / audio_path
        result = service.transcribe(audio_path)
        if result.status == "error" or result.raw_text is None:
            failures.append(
                {
                    "sample_index": str(index),
                    "audio": sample["audio"],
                    "error_code": result.error.code if result.error else "unknown_error",
                }
            )
            continue

        reference = _scoring_text(sample["reference"])
        raw_hypothesis = _scoring_text(result.raw_text)

        # Post-normalization hypothesis
        norm_res = normalizer_inst.normalize(result.raw_text)
        norm_hypothesis = _scoring_text(norm_res.normalized_text)

        ref_words = reference.split()
        raw_hyp_words = raw_hypothesis.split()
        norm_hyp_words = norm_hypothesis.split()

        ref_len = len(ref_words)
        reference_words += ref_len
        raw_word_errors += _edit_distance(ref_words, raw_hyp_words)
        norm_word_errors += _edit_distance(ref_words, norm_hyp_words)

        ref_char_len = len(reference)
        reference_chars += ref_char_len
        raw_char_errors += _edit_distance(list(reference), list(raw_hypothesis))
        norm_char_errors += _edit_distance(list(reference), list(norm_hypothesis))

        latency = result.metadata.get("inference_time_ms")
        if isinstance(latency, (int, float)):
            latencies.append(float(latency))

        rtf = result.metadata.get("real_time_factor")
        if isinstance(rtf, (int, float)):
            rtfs.append(float(rtf))

    count = len(samples)
    successful_count = count - len(failures)
    return {
        "sample_count": count,
        "successful_count": successful_count,
        "failure_count": len(failures),
        "failure_rate": len(failures) / count,
        "wer": raw_word_errors / reference_words if reference_words else None,
        "cer": raw_char_errors / reference_chars if reference_chars else None,
        "raw_wer": raw_word_errors / reference_words if reference_words else None,
        "raw_cer": raw_char_errors / reference_chars if reference_chars else None,
        "normalized_wer": norm_word_errors / reference_words if reference_words else None,
        "normalized_cer": norm_char_errors / reference_chars if reference_chars else None,
        "mean_inference_time_ms": sum(latencies) / len(latencies) if latencies else None,
        "p50_latency_ms": _percentile(latencies, 0.50),
        "p95_latency_ms": _percentile(latencies, 0.95),
        "mean_rtf": sum(rtfs) / len(rtfs) if rtfs else None,
        "model": selected_config.model_name,
        "backend": getattr(selected_config, "backend", "faster_whisper"),
        "device": selected_config.device,
        "compute_type": selected_config.compute_type,
        "language": selected_config.language,
        "failures": failures,
        "note": (
            "WER/CER are measured only on supplied audio-reference pairs and use lowercase, "
            "NFC text with punctuation removed. No transcript pairs were inferred."
        ),
    }


def _scoring_text(text: str) -> str:
    normalized = unicodedata.normalize("NFC", text).lower()
    normalized = "".join(
        " " if unicodedata.category(character).startswith("P") else character
        for character in normalized
    )
    return re.sub(r"\s+", " ", normalized).strip()


def _edit_distance(reference: list[str], hypothesis: list[str]) -> int:
    previous = list(range(len(hypothesis) + 1))
    for index, reference_item in enumerate(reference, start=1):
        current = [index]
        for column, hypothesis_item in enumerate(hypothesis, start=1):
            current.append(
                min(
                    current[-1] + 1,
                    previous[column] + 1,
                    previous[column - 1] + (reference_item != hypothesis_item),
                )
            )
        previous = current
    return previous[-1]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Measure WER/CER using explicit audio and reference transcript pairs."
    )
    parser.add_argument("--dataset", type=Path, required=True)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args(argv)
    try:
        report = evaluate_asr_dataset(args.dataset)
        rendered = json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False)
        if args.output:
            args.output.parent.mkdir(parents=True, exist_ok=True)
            args.output.write_text(f"{rendered}\n", encoding="utf-8")
        else:
            print(rendered)
    except (OSError, ValueError) as exc:
        print(str(exc), file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
