from __future__ import annotations

import argparse
import json
import sys

from telesale_sim.config.env import load_env_file
from telesale_sim.simulator.context_loader import (
    build_simulation_context,
    journey_path,
    read_customer_journey,
    resolve_source_root,
)
from telesale_sim.simulator.role_facts import FactValidationError, planning_warnings


def validate_all() -> dict[str, object]:
    source_root = resolve_source_root()
    sessions = read_customer_journey(source_root)
    errors: dict[str, list[str]] = {}
    warnings: dict[str, list[str]] = {}

    for session in sessions:
        try:
            context = build_simulation_context(session, sessions, source_root)
        except FactValidationError as exc:
            errors[exc.session_id] = exc.issues
            continue
        session_warnings = planning_warnings(session, context.role_facts)
        if session_warnings:
            warnings[session["session_id"]] = session_warnings

    return {
        "journey_file": str(journey_path(source_root)),
        "sessions": len(sessions),
        "valid": len(sessions) - len(errors),
        "errors": errors,
        "planning_warnings": warnings,
    }


def main() -> None:
    load_env_file()
    argparse.ArgumentParser(description="Validate journey facts against BTC catalog/CRM and role split.").parse_args()
    report = validate_all()
    print(json.dumps(report, ensure_ascii=False, indent=2))
    sys.exit(1 if report["errors"] else 0)


if __name__ == "__main__":
    main()
