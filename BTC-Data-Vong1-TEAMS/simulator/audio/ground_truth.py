"""Build the team ASR test set in BTC's asr/ format from sessions that have audio.

    PYTHONPATH=.:BTC-Data-Vong1-TEAMS python -m simulator.audio.ground_truth

Reads data/asr_team/manifest.jsonl (written by synth.py) and the session files, writes:
- data/asr_team/ground_truth.json: dialogues with turns[idx, speaker, text, entities], full_text, entities
- data/asr_team/audio/<id>.segments.json: speaker segments for diarization scoring
Score with: python eval/reference_eval.py --asr data/asr_team (after hypotheses.json exists).

Entities are the surface values TN replaced (money, phone, order id, area, date, time, payment, sku),
taken from the source text by code, never by the LLM.
"""

from __future__ import annotations

import json
import re
import unicodedata
from datetime import date
from pathlib import Path

from core.speech import normalize
from core.speech.tn import load_lexicon
from simulator.audio.spoken import check_turn, src_hash

DATA_ROOT = Path(__file__).resolve().parents[2] / "data"
DEV_DIR = DATA_ROOT / "dev"
ASR_DIR = DATA_ROOT / "asr_team"
PRODUCTS = DATA_ROOT.parent / "catalog" / "products.json"

NORMALIZATION_RULE = ("Giống asr/ground_truth.json của BTC: trước khi tính WER/CER: lowercase, NFC, bỏ dấu câu, "
                      "gộp khoảng trắng. Số, tiền, SĐT, mã đơn viết bằng chữ như lời nói (đọc theo miền của giọng: "
                      "Bắc nghìn/linh, Nam ngàn/lẻ). Entity so exact-match sau ITN.")
_NOT_A_PRODUCT = ("Combo", "thay thế", "NGỪNG BÁN", "Túi", "Tất")


def sku_by_term() -> dict[str, str]:
    """Lexicon term -> SKU when the term names exactly one sellable product."""
    products = json.loads(PRODUCTS.read_text(encoding="utf-8"))["products"]
    sellable = [p for p in products if not any(x in p["name"] for x in _NOT_A_PRODUCT)]
    out = {}
    for term in load_lexicon()["terms"]:
        pat = re.compile(r"(?<![\w&])" + re.escape(term) + r"(?![\w&])")
        hits = [p["sku"] for p in sellable if pat.search(p["name"])]
        if len(hits) == 1:
            out[term] = hits[0]
    return out


def _iso_date(value: str, call_date: str) -> str | None:
    parts = [int(x) for x in value.split("/")]
    year = parts[2] if len(parts) == 3 else int(call_date[:4])
    try:
        return date(year, parts[1], parts[0]).isoformat()
    except ValueError:
        return None


def turn_entities(text: str, dialect: str, call_date: str, skus: dict[str, str]) -> dict:
    """Entities of one turn from its source text. A key with several values gets a list."""
    found: dict[str, list] = {}

    def add(key: str, value) -> None:
        if value is not None and value not in found.setdefault(key, []):
            found[key].append(value)

    for s in normalize(text, dialect).spans:
        if s.kind == "money":
            add("price_vnd", s.value)
        elif s.kind == "phone":
            add("phone", s.value.replace("+84", "0"))
        elif s.kind == "order_id":
            add("order_id", s.value)
        elif s.kind == "area_m2":
            add("room_area_m2", s.value)
        elif s.kind == "date" and re.fullmatch(r"\d{1,2}/\d{1,2}(?:/\d{4})?", str(s.value)):  # ranges skipped
            add("date", _iso_date(s.value, call_date))
        elif s.kind == "time" and s.value:
            add("time", s.value)
        elif s.kind == "lexicon":
            if s.source == "COD":  # COD-0 is a promo code, not the payment method
                add("payment", "COD")
            if s.source in skus:
                add("sku", skus[s.source])
    return {k: (v[0] if len(v) == 1 else v) for k, v in found.items() if v}


def _merge(dialogue_entities: dict, turn: dict) -> None:
    for k, v in turn.items():
        bucket = dialogue_entities.setdefault(k, [])
        for x in v if isinstance(v, list) else [v]:
            if x not in bucket:
                bucket.append(x)


def gt_text(spoken: str) -> str:
    """Ground-truth text: lowercase NFC of spoken_text; punctuation kept (the scorer strips it)."""
    return unicodedata.normalize("NFC", spoken.lower()).strip()


def build_dialogue(rec: dict, skus: dict[str, str]) -> tuple[dict, dict]:
    """(ground-truth dialogue, segments file) for one manifest record."""
    path = next(DEV_DIR.glob(f"*/{rec['session_id']}.json"))
    session = json.loads(path.read_text(encoding="utf-8"))
    timing = {t["turn_id"]: t for t in rec["turns"]}
    turns, segments, merged, problems = [], [], {}, []
    for t in session["turns"]:
        if t.get("spoken_text") is None:
            continue
        if t.get("spoken_src_sha1") != src_hash(t["text"]):
            problems.append(f"{t['turn_id']}: text changed after spoken_text was made")
        errs = check_turn(t["text"], normalize(t["text"], t["spoken_dialect"]), t["spoken_text"], t["spoken_dialect"])
        if errs and t.get("spoken_status") != "fallback_tn":
            problems.append(f"{t['turn_id']}: {errs}")
        if t["turn_id"] not in timing:
            problems.append(f"{t['turn_id']}: no audio timing, re-run synth.py")
            continue
        ents = turn_entities(t["text"], t["spoken_dialect"], session["call_date"], skus)
        _merge(merged, ents)
        idx = len(turns) + 1
        turns.append({"idx": idx, "speaker": t["speaker"], "text": gt_text(t["spoken_text"]), "entities": ents,
                      "turn_id": t["turn_id"], "start": timing[t["turn_id"]]["start"],
                      "end": timing[t["turn_id"]]["end"]})
        segments.append({"start": timing[t["turn_id"]]["start"], "end": timing[t["turn_id"]]["end"],
                         "speaker": t["speaker"]})
    if problems:
        raise ValueError(f"{rec['session_id']} is stale or invalid:\n  " + "\n  ".join(problems))
    dialogue = {
        "id": rec["session_id"],
        "customer_region": rec["customer"]["dialect"], "customer_gender": rec["customer"]["gender"],
        "agent_gender": rec["agent"]["gender"], "agent_region": rec["agent"]["dialect"],
        "scenario_ref": f"{session['journey_id']} call_{session['session_no']}",
        "noisy": False,
        "note": f"TTS ZeroTTS: agent {rec['agent']['voice']}, khách {rec['customer']['voice']}; "
                f"session region {session['region']}, outcome {session.get('outcome')}",
        "audio": rec["wav"], "duration_sec": rec["duration_sec"],
        "turns": turns,
        "full_text": " ".join(t["text"] for t in turns),
        "entities": {k: (v[0] if len(v) == 1 else v) for k, v in merged.items()},
        "n_turns": len(turns),
    }
    return dialogue, {"id": rec["session_id"], "segments": segments}


def build() -> dict:
    """Write ground_truth.json and segments for every session in the manifest. Returns a summary."""
    manifest = [json.loads(l) for l in (ASR_DIR / "manifest.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]
    skus = sku_by_term()
    dialogues = []
    for rec in sorted(manifest, key=lambda r: r["session_id"]):
        dialogue, segs = build_dialogue(rec, skus)
        dialogues.append(dialogue)
        (ASR_DIR / "audio").mkdir(parents=True, exist_ok=True)
        (ASR_DIR / "audio" / f"{rec['session_id']}.segments.json").write_text(
            json.dumps(segs, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    gt = {
        "description": f"Bộ ASR của team: {len(dialogues)} hội thoại hotline từ data/dev, lời nói tạo bằng "
                       "simulator.audio.spoken, audio bằng ZeroTTS (simulator.audio.synth). Cùng format asr/ground_truth.json của BTC.",
        "hypotheses_format": "asr_team/hypotheses.json = {\"<id>\": {\"text\": \"...\", \"entities\": {...}, "
                             "\"turns\": [{\"idx\": 1, \"speaker\": \"A|C\", \"start\": 0.0, \"end\": 3.2, \"text\": \"...\", \"entities\": {...}}]}}",
        "normalization_rule": NORMALIZATION_RULE,
        "entity_keys": "price_vnd, phone, order_id, room_area_m2, date (YYYY-MM-DD), time (HH:MM), payment, sku; "
                       "list khi một hội thoại/lượt có nhiều giá trị",
        "dialogues": dialogues,
    }
    (ASR_DIR / "ground_truth.json").write_text(json.dumps(gt, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    minutes = sum(d["duration_sec"] for d in dialogues) / 60
    return {"dialogues": len(dialogues), "minutes": round(minutes, 1),
            "entities": sum(len(t["entities"]) for d in dialogues for t in d["turns"])}


if __name__ == "__main__":
    print(build())
