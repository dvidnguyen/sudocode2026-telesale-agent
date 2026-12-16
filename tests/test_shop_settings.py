"""`shop.json` of the data root: absent → BTC behaviour; present → the shop's own facts and policy index.

The settings are read at import time, so each case runs in a fresh interpreter."""
import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PROBE = """
import json
from core.agent import guard, prompts
from core.btc.shop import fact_notes
from core.knowledge.chunk_meta.chunks import chunks_path
from core.knowledge.sparse_colbert import config
from core.knowledge.sparse_colbert.impl import ingest
from core.memory.config import FACT_TTL_DAYS
from core.memory.consolidate import VALID
skin = VALID.get("skin_type")
print(json.dumps({"facts": list(FACT_TTL_DAYS), "notes": fact_notes(), "collection": config.COLLECTION_NAME,
                  "chunks": str(chunks_path()), "policy": str(ingest.POLICY_DIR), "approved": str(ingest.APPROVED_KNOWLEDGE_DIR),
                  "fact_line": prompts._fact("skin_type", "da dầu"), "reask": sorted(guard.REASK_RX),
                  "valid": [skin("da dầu"), skin("viêm da")] if skin else None}))
"""


def probe(data_root: str) -> dict:
    env = {k: v for k, v in os.environ.items() if k != "HARNESS_KB_CHUNKS"} | {"SIM_DATA_ROOT": data_root, "PYTHONPATH": str(ROOT)}
    out = subprocess.run([sys.executable, "-c", PROBE], cwd=ROOT, env=env, capture_output=True, text=True, check=True).stdout
    return json.loads(out.splitlines()[-1])


def test_btc_package_keeps_the_default_behaviour():
    seen = probe("BTC-Data-Vong1-TEAMS")
    assert seen["facts"] == ["honorific", "address", "payment", "has_children", "size", "room_area_m2", "color", "budget_vnd",
                             "decision_maker"]
    assert seen["notes"] == "" and seen["valid"] is None
    assert seen["collection"] == "telesale_policy_sparse_colbert"
    assert seen["chunks"] == str(ROOT / "core/knowledge/sparse_colbert/impl/chunks.jsonl")
    assert seen["policy"] == str(ROOT / "BTC-Data-Vong1-TEAMS/policy") and seen["approved"] == str(ROOT / "knowledge/approved")


def test_shop_with_its_own_settings(tmp_path):
    (tmp_path / "shop.json").write_text(json.dumps({
        "rag_collection": "shop_policy", "drop_facts": ["room_area_m2"],
        "profile_facts": {"skin_type": {"ttl_days": 180, "label": "loại da", "values": ["da dầu", "da khô"],
                                        "describe": "one of: da dầu, da khô", "reask": "da (gì|nào)"}}}), encoding="utf-8")
    seen = probe(str(tmp_path))
    assert "skin_type" in seen["facts"] and "room_area_m2" not in seen["facts"] and "address" in seen["facts"]
    assert "skin_type: one of" in seen["notes"] and seen["valid"] == [True, False]
    assert seen["fact_line"] == "loại da: da dầu" and "skin_type" in seen["reask"]
    assert seen["collection"] == "shop_policy"
    assert seen["chunks"] == str(tmp_path / ".index" / "chunks.jsonl")  # never over the BTC index files
    assert seen["policy"] == str(tmp_path / "policy") and seen["approved"] == str(tmp_path / "approved")
