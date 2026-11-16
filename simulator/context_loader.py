from __future__ import annotations

import csv
import importlib.util
import json
from functools import lru_cache
from pathlib import Path
from types import ModuleType

from config.env import optional_env
from simulator.role_facts import build_role_facts
from simulator.types import SessionPlan, SimulationContext

# Two roots: SIM_DATA_ROOT = BTC source facts (catalog, policy, personas, eval/mock_tools.py), read-only;
# REPO_ROOT/data = data the team made (journey plan, persona profiles, agent guide, data/dev sessions).
REPO_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_JOURNEY_FILE = "data/customer_journey_final.csv"  # relative to REPO_ROOT (SIM_JOURNEY_FILE overrides)
PROFILE_FILE = "data/persona_profiles.json"
# Team-made customers absent from BTC's crm_seed.json (case B23 "new customer"); BTC's file and mock stay untouched.
TEAM_CUSTOMERS_FILE = "data/new_customers.json"
# Hướng dẫn nghiệp vụ cho A do team soạn từ tài liệu BTC (nguồn sự thật, quy trình chốt đơn, hẹn gọi lại, chuyển máy).
AGENT_GUIDE_FILE = "data/huong-dan-agent.md"
# Tài liệu BTC đưa nguyên văn cho A (reference agent). Bỏ: chính sách đổi trả bản 2026-06 (hết hiệu lực từ 01/10,
# đơn sớm nhất trong data đặt 03/10), ghi chú nhập hàng NỘI BỘ (mật), nội quy nhân viên (hành chính), changelog.
AGENT_POLICY_FILES = (
    "playbook-telesale.md",
    "chinh-sach-doi-tra.md",
    "chinh-sach-bao-hanh.md",
    "chinh-sach-van-chuyen-thanh-toan.md",
    "dieu-khoan-khuyen-mai.md",
    "quy-trinh-cod-hoan-hang.md",
    "thong-bao-lich-nghi.md",
    "faq.md",
    "spec-gia-dung.md",
    "spec-thoi-trang-me-be.md",
)


def resolve_source_root(
    repo_root: str | Path | None = None,
    data_root: str | Path | None = None,
) -> Path:
    root = Path(repo_root or Path.cwd())
    return (root / Path(data_root or optional_env("SIM_DATA_ROOT", "BTC-Data-Vong1-TEAMS"))).resolve()


@lru_cache(maxsize=None)
def load_mock_tools(source_root: Path) -> ModuleType:
    """Load BTC reference tools so catalog/stock/CRM facts match what BTC grades with."""
    path = source_root / "eval/mock_tools.py"
    if not path.exists():
        raise RuntimeError(f"Cannot find BTC mock tools at {path}")

    spec = importlib.util.spec_from_file_location("btc_mock_tools", path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"Cannot import BTC mock tools from {path}")

    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def load_simulation_context(
    session_id: str,
    repo_root: str | Path | None = None,
    data_root: str | Path | None = None,
) -> SimulationContext:
    source_root = resolve_source_root(repo_root, data_root)
    sessions = read_customer_journey()
    session = next((row for row in sessions if row["session_id"] == session_id), None)
    if session is None:
        raise RuntimeError(f"Cannot find session_id={session_id} in {journey_path()}")
    return build_simulation_context(session, source_root)


def load_customers(source_root: Path) -> list[dict]:
    """BTC CRM customers, then the team's new customers (not in BTC's CRM, so the mock does not know them)."""
    btc = _read_json(source_root / "catalog/crm_seed.json")
    team = REPO_ROOT / TEAM_CUSTOMERS_FILE
    extra = _read_json(team).get("customers", []) if team.exists() else []
    return [*(btc if isinstance(btc, list) else btc.get("customers", [])), *extra]


def build_simulation_context(session: SessionPlan, source_root: Path) -> SimulationContext:
    personas = _read_json(source_root / "simulator/personas.json")
    products = _read_json(source_root / "catalog/products.json")

    customer = _require(load_customers(source_root), "customer_id", session["customer_id"])
    persona = _require(personas.get("personas", []), "persona_id", session["persona_id"])
    product = _require(products.get("products", []), "sku", session["target_sku"])
    generation_facts = _parse_generation_facts(session)

    return SimulationContext(
        session=session,
        generation_facts=generation_facts,
        role_facts=build_role_facts(session, generation_facts, customer, load_mock_tools(source_root)),
        persona=persona,
        product=product,
        profile=_customer_profile(session),
        agent_knowledge=load_agent_knowledge(source_root),
    )


@lru_cache(maxsize=None)
def load_agent_knowledge(source_root: Path) -> str:
    paths = [REPO_ROOT / AGENT_GUIDE_FILE, *(source_root / "policy" / name for name in AGENT_POLICY_FILES)]
    return "\n\n".join(path.read_text(encoding="utf-8").strip() for path in paths)


def _customer_profile(session: SessionPlan) -> dict[str, object]:
    path = REPO_ROOT / PROFILE_FILE
    if not path.exists():
        return {}
    profiles = _read_json(path)
    return {
        "common": profiles.get("common", {}),
        "region": profiles.get("regions", {}).get(session["region"], {}),
        "persona": profiles.get("personas", {}).get(session["persona_id"], {}),
    }


def journey_path() -> Path:
    return REPO_ROOT / optional_env("SIM_JOURNEY_FILE", DEFAULT_JOURNEY_FILE)


def read_customer_journey() -> list[SessionPlan]:
    # File final được export kèm BOM, nên đọc bằng utf-8-sig để cột đầu là "customer_id".
    with journey_path().open("r", encoding="utf-8-sig", newline="") as file:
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
