# Explicit, privacy-preserving feedback import.
from __future__ import annotations

import argparse
import asyncio
import json
import logging
import os
from pathlib import Path
import sys
import selectors
import tempfile

from config.env import load_env_file
from core.backoffice.improve.feedback.collect import collect_feedback
from core.memory.db import open_pool


class _Parser(argparse.ArgumentParser):
    def error(self, message):
        raise ValueError("Invalid feedback input")


def _publish(path, data):
    destination = Path(path)
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=destination.parent,
                                         prefix=".feedback-", delete=False) as stream:
            temporary = stream.name
            json.dump(data, stream, ensure_ascii=False, allow_nan=False, separators=(",", ":"))
            stream.write("\n")
            stream.flush()
            os.fsync(stream.fileno())
        # Linking creates the destination atomically and fails if it already exists.
        os.link(temporary, destination)
    finally:
        if temporary is not None:
            os.unlink(temporary)


async def _run(args):
    load_env_file()
    key = os.environ.get("FEEDBACK_HMAC_KEY", "").encode("utf-8")
    if len(key) < 32 or not args.synthetic_authorized:
        raise ValueError("Invalid feedback input")
    with open(args.report, encoding="utf-8") as stream:
        report = json.load(stream)
    with open(args.mapping, encoding="utf-8") as stream:
        mapping = json.load(stream)
    customer_repeat_evidence = None
    if args.customer_repeat_evidence is not None:
        with open(args.customer_repeat_evidence, encoding="utf-8") as stream:
            customer_repeat_evidence = json.load(stream)
        if customer_repeat_evidence is None:
            raise ValueError("Invalid feedback input")
    async with open_pool() as pool:
        result = await collect_feedback(pool, mapping, report, run_id=args.run_id, id_key=key,
                                        customer_repeat_evidence=customer_repeat_evidence, synthetic_authorized=True)
    _publish(args.out, result)
    coverage = result["coverage"]
    print(f"Calls: {coverage['mapping_count']}; outcomes available: {coverage['outcomes_available']}; outcomes missing: {coverage['outcomes_missing']}")


def main():
    parser = _Parser(description="Import evaluator metadata and call outcomes.")
    parser.add_argument("--report", required=True)
    parser.add_argument("--mapping", required=True)
    parser.add_argument("--customer-repeat-evidence",
                        help="JSON list of externally asserted customer-repeat observations (not independently verified); free text is not output")
    parser.add_argument("--run-id", required=True)
    parser.add_argument("--out", required=True)
    parser.add_argument("--synthetic-authorized", action="store_true")
    try:
        args = parser.parse_args()
        logging.disable(logging.CRITICAL)
        if sys.platform == "win32":
            with asyncio.Runner(loop_factory=lambda: asyncio.SelectorEventLoop(selectors.SelectSelector())) as runner:
                runner.run(_run(args))
        else:
            asyncio.run(_run(args))
    except Exception:
        print("Feedback import failed.", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
