from __future__ import annotations

import csv
import json
from pathlib import Path

from telesale_agent.config.env import optional_env
from telesale_agent.simulator.types import SessionPlan, SimulationContext


def load_simulation_context(
    session_id: str,
    repo_root: str | Path | None = None,
    data_root: str | Path | None = None,
) -> SimulationContext:
    root = Path(repo_root or Path.cwd())
    source_root = root / Path(data_root or optional_env("SIM_DATA_ROOT", "BTC-Data-Vong1-TEAMS"))

    sessions = _read_customer_journey(source_root)
    session = next((row for row in sessions if row["session_id"] == session_id), None)
    if session is None:
        raise RuntimeError(
            f"Cannot find session_id={session_id} in {source_root / 'data/customer_journey.csv'}"
        )

    crm = _read_json(source_root / "catalog/crm_seed.json")
    personas = _read_json(source_root / "simulator/personas.json")
    products = _read_json(source_root / "catalog/products.json")

    return SimulationContext(
        session=session,
        journey_sessions=[row for row in sessions if row["journey_id"] == session["journey_id"]],
        generation_facts=_parse_generation_facts(session),
        customer=_find_by_key(crm.get("customers", []), "customer_id", session["customer_id"]),
        persona=_find_by_key(personas.get("personas", []), "persona_id", session["persona_id"]),
        product=_find_by_key(products.get("products", []), "sku", session["target_sku"]),
        source_facts={
            "promotions": _read_json(source_root / "catalog/promotions.json"),
            "inventory_timeline": _read_json(source_root / "catalog/inventory_timeline.json"),
        },
    )


def _read_customer_journey(source_root: Path) -> list[SessionPlan]:
    csv_path = source_root / "data/customer_journey.csv"
    with csv_path.open("r", encoding="utf-8", newline="") as file:
        return list(csv.DictReader(file))


def _read_json(path: Path) -> dict[str, object]:
    return json.loads(path.read_text(encoding="utf-8"))


def _find_by_key(
    rows: object,
    key: str,
    value: str,
) -> dict[str, object] | None:
    if not isinstance(rows, list):
        return None

    for row in rows:
        if isinstance(row, dict) and row.get(key) == value:
            return row
    return None


def _parse_generation_facts(session: SessionPlan) -> dict[str, object]:
    raw_value = session.get("generation_facts_json", "")
    if not raw_value:
        return {}

    try:
        parsed = json.loads(raw_value)
    except json.JSONDecodeError as exc:
        raise RuntimeError(
            f"Invalid generation_facts_json for {session.get('session_id')}: {exc}"
        ) from exc

    if not isinstance(parsed, dict):
        raise RuntimeError(f"generation_facts_json must be an object for {session.get('session_id')}")
    return parsed
