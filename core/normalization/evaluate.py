from __future__ import annotations

import argparse
import json
import math
import sys
import unicodedata
from collections import Counter
from pathlib import Path
from typing import Any

from core.normalization.normalizer import TextNormalizer

DEFAULT_DATASET = Path(__file__).with_name("evaluation_samples.json")
DEFAULT_BARTPHO_BASELINE = Path(__file__).with_name("playground_results_yammdd.json")


def evaluate_samples(
    samples: list[dict[str, Any]],
    *,
    normalizer: TextNormalizer | None = None,
    semantic_reviews: dict[str, dict[str, bool]] | None = None,
) -> dict[str, Any]:
    normalizer = normalizer or TextNormalizer()
    bartpho_samples, bartpho_metrics = _load_bartpho_baseline()
    outcomes: list[dict[str, Any]] = []
    status_counts: Counter[str] = Counter()
    exact_matches = character_edits = character_count = word_edits = word_count = 0
    critical_preserved = critical_count = 0
    latencies: list[float] = []
    model_failures = 0
    meaning_preserved = meaning_changed = false_normalizations = reviewed_changes = 0

    for sample in samples:
        result = normalizer.normalize(sample["input_text"])
        actual = result.normalized_text or ""
        expected = sample.get("expected_normalized_text")
        status_counts[result.status] += 1
        if expected is not None:
            exact_matches += actual == expected
            expected_text = _metric_text(expected)
            actual_text = _metric_text(actual)
            character_edits += _edit_distance(actual_text, expected_text)
            character_count += len(expected_text)
            word_edits += _edit_distance(actual_text.split(), expected_text.split())
            word_count += len(expected_text.split())

        terms = sample.get("critical_terms", [])
        folded_actual = _metric_text(_remove_diacritics(actual))
        for term in terms:
            critical_count += 1
            critical_preserved += _metric_text(_remove_diacritics(term)) in folded_actual

        warnings = list(result.warnings)
        metadata = dict(result.metadata)
        if not metadata.get("model_inference_success", False):
            model_failures += 1

        latency = metadata.get("provider_latency_ms")
        if (
            metadata.get("model_inference_success") is True
            and isinstance(latency, (int, float))
            and len(outcomes) > 0  # warm samples exclude first sample
        ):
            latencies.append(float(latency))

        review = (semantic_reviews or {}).get(sample.get("id", ""))
        if review is not None:
            meaning_preserved += review["meaning_preserved"]
            meaning_changed += review["meaning_changed"]
            if actual != sample["input_text"]:
                reviewed_changes += 1
                false_normalizations += review["meaning_changed"]

        outcomes.append(
            {
                "id": sample.get("id"),
                "category": sample.get("category"),
                "input_text": sample["input_text"],
                "actual": actual,
                "bartpho_actual": bartpho_samples.get(sample.get("id", "")),
                "expected": expected,
                "status": result.status,
                "warnings": warnings,
                "metadata": metadata,
            }
        )

    expected_count = sum(
        sample.get("expected_normalized_text") is not None for sample in samples
    )
    review_count = meaning_preserved + meaning_changed
    changed_count = sum(
        outcome["actual"] != outcome["input_text"] for outcome in outcomes
    )
    return {
        "provider": normalizer.config.provider,
        "model": normalizer.config.model_id,
        "device": outcomes[0]["metadata"].get("device", "cpu") if outcomes else "cpu",
        "bartpho_baseline": {
            "source": str(DEFAULT_BARTPHO_BASELINE),
            "experiment": "A_current",
            "metrics": bartpho_metrics,
            "semantic_metrics": None,
            "semantic_note": (
                "The saved BARTpho experiment did not include a complete per-sample human "
                "semantic review; no semantic score is inferred."
            ),
        },
        "sample_count": len(samples),
        "status_counts": dict(status_counts),
        "exact_match": exact_matches / expected_count if expected_count else None,
        "character_error_rate": (
            character_edits / character_count if character_count else None
        ),
        "word_error_rate": word_edits / word_count if word_count else None,
        "critical_literal_preservation": (
            critical_preserved / critical_count if critical_count else None
        ),
        "critical_terms_preserved": critical_preserved,
        "critical_terms_total": critical_count,
        "semantic_preservation_rate": (
            meaning_preserved / review_count if review_count else None
        ),
        "semantic_reviewed_samples": review_count,
        "false_normalization_rate": (
            false_normalizations / reviewed_changes if reviewed_changes else None
        ),
        "meaning_changing_outputs": meaning_changed if review_count else None,
        "manually_reviewed_changed_outputs": reviewed_changes,
        "changed_outputs": changed_count,
        "unchanged_outputs": len(samples) - changed_count,
        "mean_warm_latency_ms": (
            sum(latencies) / len(latencies) if latencies else None
        ),
        "p95_warm_latency_ms": _percentile95(latencies),
        "model_inference_failures": model_failures,
        "model_inference_success_rate": (
            (len(samples) - model_failures) / len(samples) if samples else 0.0
        ),
        "needs_review_rate": (
            status_counts["needs_review"] / len(samples) if samples else 0.0
        ),
        "unnecessary_rewrite_rate": (
            (changed_count - exact_matches) / len(samples) if samples else 0.0
        ),
        "semantic_review_note": (
            "Semantic preservation, false normalization, and meaning-changing output counts require a human review file; "
            "they are null unless such reviews are provided."
        ),
        "samples": outcomes,
    }


def _metric_text(value: str) -> str:
    return " ".join(unicodedata.normalize("NFC", value).casefold().split())


def _remove_diacritics(value: str) -> str:
    return "".join(
        char
        for char in unicodedata.normalize("NFD", value)
        if unicodedata.category(char) != "Mn"
    )


def _edit_distance(first: str | list[str], second: str | list[str]) -> int:
    previous = list(range(len(second) + 1))
    for row, left in enumerate(first, start=1):
        current = [row]
        for column, right in enumerate(second, start=1):
            current.append(
                min(
                    current[-1] + 1,
                    previous[column] + 1,
                    previous[column - 1] + (left != right),
                )
            )
        previous = current
    return previous[-1]


def _percentile95(values: list[float]) -> float | None:
    if not values:
        return None
    ordered = sorted(values)
    return ordered[math.ceil(0.95 * len(ordered)) - 1]


def _load_semantic_reviews(path: Path | None) -> dict[str, dict[str, bool]]:
    if path is None:
        return {}
    payload = json.loads(path.read_text(encoding="utf-8"))
    rows = payload.get("reviews") if isinstance(payload, dict) else None
    if not isinstance(rows, list):
        raise ValueError("Semantic review file must contain a 'reviews' array.")
    reviews: dict[str, dict[str, bool]] = {}
    for row in rows:
        if (
            not isinstance(row, dict)
            or not isinstance(row.get("id"), str)
            or type(row.get("meaning_preserved")) is not bool
            or type(row.get("meaning_changed")) is not bool
            or row.get("meaning_preserved") == row.get("meaning_changed")
            or row["id"] in reviews
        ):
            raise ValueError(
                "Each semantic review requires a unique id and exactly one of "
                "meaning_preserved or meaning_changed."
            )
        reviews[row["id"]] = {
            "meaning_preserved": row["meaning_preserved"],
            "meaning_changed": row["meaning_changed"],
        }
    return reviews


def _load_bartpho_baseline() -> tuple[dict[str, dict[str, Any]], dict[str, Any]]:
    if not DEFAULT_BARTPHO_BASELINE.exists():
        return {}, {}
    try:
        payload = json.loads(DEFAULT_BARTPHO_BASELINE.read_text(encoding="utf-8"))
        experiment = payload.get("results", {}).get("A_current", {})
        samples = {
            row["id"]: {
                "actual": row["actual"],
                "status": row["status"],
                "latency_ms": row.get("latency_ms"),
                "warnings": row.get("warnings", []),
            }
            for row in experiment.get("samples", [])
        }
        return samples, experiment.get("metrics", {})
    except Exception:
        return {}, {}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Evaluate local BARTpho Vietnamese normalization on the labeled 30-case set."
    )
    parser.add_argument("--dataset", type=Path, default=DEFAULT_DATASET)
    parser.add_argument("--semantic-reviews", type=Path)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args(argv)
    try:
        payload = json.loads(args.dataset.read_text(encoding="utf-8"))
        samples = payload.get("samples") if isinstance(payload, dict) else None
        if not isinstance(samples, list):
            raise ValueError("Dataset must contain a 'samples' array.")
        for sample in samples:
            if (
                not isinstance(sample, dict)
                or not isinstance(sample.get("input_text"), str)
                or not isinstance(sample.get("expected_normalized_text"), str)
            ):
                raise ValueError(
                    "Each sample requires input_text and expected_normalized_text strings."
                )
        report = evaluate_samples(
            samples,
            semantic_reviews=_load_semantic_reviews(args.semantic_reviews),
        )
        rendered = json.dumps(report, ensure_ascii=False, indent=2)
        if args.output:
            args.output.parent.mkdir(parents=True, exist_ok=True)
            args.output.write_text(f"{rendered}\n", encoding="utf-8")
        else:
            print(rendered)
    except (OSError, json.JSONDecodeError, ValueError) as exc:
        print(str(exc), file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    from dotenv import load_dotenv

    load_dotenv()
    raise SystemExit(main())
