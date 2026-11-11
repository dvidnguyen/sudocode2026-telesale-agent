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


def evaluate_asr_dataset(dataset_path: str | Path, config: ASRConfig | None = None) -> dict[str, Any]:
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
    word_errors = reference_words = char_errors = reference_chars = 0
    failures: list[dict[str, str]] = []
    latencies: list[float] = []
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
        hypothesis = _scoring_text(result.raw_text)
        ref_words = reference.split()
        hyp_words = hypothesis.split()
        word_errors += _edit_distance(ref_words, hyp_words)
        reference_words += len(ref_words)
        char_errors += _edit_distance(list(reference), list(hypothesis))
        reference_chars += len(reference)
        latency = result.metadata.get("inference_time_ms")
        if isinstance(latency, (int, float)):
            latencies.append(float(latency))

    count = len(samples)
    successful_count = count - len(failures)
    return {
        "sample_count": count,
        "successful_count": successful_count,
        "failure_count": len(failures),
        "failure_rate": len(failures) / count,
        "wer": word_errors / reference_words if reference_words else None,
        "cer": char_errors / reference_chars if reference_chars else None,
        "mean_inference_time_ms": sum(latencies) / len(latencies) if latencies else None,
        "model": selected_config.model_name,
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
