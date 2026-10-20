from __future__ import annotations

import csv
import json
from pathlib import Path

from telesale_sim.config.env import optional_env
from telesale_sim.simulator.role_facts import build_role_facts
from telesale_sim.simulator.source_facts import load_mock_tools
from telesale_sim.simulator.types import SessionPlan, SimulationContext

DEFAULT_JOURNEY_FILE = "data/customer_journey_final.csv"


def resolve_source_root(
    repo_root: str | Path | None = None,
    data_root: str | Path | None = None,
) -> Path:
    root = Path(repo_root or Path.cwd())
    return (root / Path(data_root or optional_env("SIM_DATA_ROOT", "BTC-Data-Vong1-TEAMS"))).resolve()


def load_simulation_context(
    session_id: str,
    repo_root: str | Path | None = None,
    data_root: str | Path | None = None,
) -> SimulationContext:
    source_root = resolve_source_root(repo_root, data_root)
    sessions = read_customer_journey(source_root)
    session = next((row for row in sessions if row["session_id"] == session_id), None)
    if session is None:
        raise RuntimeError(f"Cannot find session_id={session_id} in {journey_path(source_root)}")
    return build_simulation_context(session, sessions, source_root)


def build_simulation_context(
    session: SessionPlan,
    sessions: list[SessionPlan],
    source_root: Path,
) -> SimulationContext:
    crm = _read_json(source_root / "catalog/crm_seed.json")
    personas = _read_json(source_root / "simulator/personas.json")
    products = _read_json(source_root / "catalog/products.json")

    customer = _require(crm.get("customers", []), "customer_id", session["customer_id"])
    persona = _require(personas.get("personas", []), "persona_id", session["persona_id"])
    product = _require(products.get("products", []), "sku", session["target_sku"])
    generation_facts = _parse_generation_facts(session)

    return SimulationContext(
        session=session,
        journey_sessions=[row for row in sessions if row["journey_id"] == session["journey_id"]],
        generation_facts=generation_facts,
        role_facts=build_role_facts(session, generation_facts, customer, persona, load_mock_tools(source_root)),
        customer=customer,
        persona=persona,
        product=product,
        source_facts={
            "promotions": _read_json(source_root / "catalog/promotions.json"),
            "inventory_timeline": _read_json(source_root / "catalog/inventory_timeline.json"),
        },
    )


def journey_path(source_root: Path) -> Path:
    return source_root / optional_env("SIM_JOURNEY_FILE", DEFAULT_JOURNEY_FILE)


def read_customer_journey(source_root: Path) -> list[SessionPlan]:
    # File final được export kèm BOM, nên đọc bằng utf-8-sig để cột đầu là "customer_id".
    with journey_path(source_root).open("r", encoding="utf-8-sig", newline="") as file:
        return list(csv.DictReader(file))


def _read_json(path: Path) -> dict[str, object]:
    return json.loads(path.read_text(encoding="utf-8"))


def _require(rows: object, key: str, value: str) -> dict[str, object]:
    if isinstance(rows, list):
        for row in rows:
            if isinstance(row, dict) and row.get(key) == value:
                return row
    raise RuntimeError(f"Cannot find {key}={value} in source facts")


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
