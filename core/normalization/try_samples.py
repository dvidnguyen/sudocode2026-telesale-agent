from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

from core.normalization.normalizer import TextNormalizer


DEFAULT_SAMPLES = Path(__file__).with_name("playground_samples.json")


def normalize_samples(
    samples: list[str], *, normalizer: TextNormalizer | None = None
) -> list[dict[str, Any]]:
    normalizer = normalizer or TextNormalizer()
    outcomes = []
    for raw_text in samples:
        result = normalizer.normalize(raw_text)
        outcomes.append(
            {
                "raw_text": result.raw_text,
                "normalized_text": result.normalized_text,
                "status": result.status,
                "changed": result.normalized_text != result.raw_text,
                "warnings": list(result.warnings),
                "metadata": dict(result.metadata),
            }
        )
    return outcomes


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Try Vietnamese text normalization on your own sample sentences."
    )
    parser.add_argument(
        "--samples",
        type=Path,
        default=DEFAULT_SAMPLES,
        help="JSON file containing a 'samples' array of text strings.",
    )
    args = parser.parse_args(argv)

    try:
        payload = json.loads(args.samples.read_text(encoding="utf-8-sig"))
        samples = payload.get("samples") if isinstance(payload, dict) else None
        if not isinstance(samples, list) or not all(
            isinstance(sample, str) for sample in samples
        ):
            raise ValueError("The JSON file must contain a 'samples' array of text strings.")
        rendered = json.dumps(
            {"sample_count": len(samples), "results": normalize_samples(samples)},
            ensure_ascii=False,
            indent=2,
        )
        print(rendered)
    except (OSError, json.JSONDecodeError, ValueError) as exc:
        print(str(exc), file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    from dotenv import load_dotenv

    load_dotenv()
    raise SystemExit(main())
