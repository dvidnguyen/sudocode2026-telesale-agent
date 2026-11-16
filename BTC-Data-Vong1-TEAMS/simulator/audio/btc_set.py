"""Build the ASR test set from BTC's D01–D04 (data/asr_btc/), in the same layout as data/asr_team/.

    PYTHONPATH=.:BTC-Data-Vong1-TEAMS python -m simulator.audio.btc_set --src ../D01-04

Audio: the team's VieNeu-TTS reading of BTC's recording script ("KỊCH BẢN THU ÂM — ĐỢT 1", D0x.wav + D0x.json with
per-turn start/end). Reference text = what is spoken (the recording script). It equals BTC asr/ground_truth.json for
D01, D03, D04; D02 differs (the recording script makes D02 the same woman as D01, ground_truth.json a man with
another address), so D02 keeps the spoken text and BTC's per-turn entities, whose values (price, order id,
payment, product, area) are the same in both. BTC marks D02 noisy; this reading is clean, so noisy = false.
"""

from __future__ import annotations

import argparse
import json
import re
import shutil
import unicodedata
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
BTC_GT = ROOT / "asr" / "ground_truth.json"
OUT = ROOT / "data" / "asr_btc"
SPEAKER = {"agent": "A", "customer": "C"}


def _norm(text: str) -> list[str]:
    return re.sub(r"[^\w\s]", "", unicodedata.normalize("NFC", text.lower())).split()


def build(src: Path, out: Path = OUT) -> dict:
    gt = json.loads(BTC_GT.read_text(encoding="utf-8"))
    (out / "audio").mkdir(parents=True, exist_ok=True)
    dialogues, notes = [], {}
    for d in gt["dialogues"]:
        spoken = json.loads((src / f"{d['id']}.json").read_text(encoding="utf-8"))
        if len(spoken["turns"]) != len(d["turns"]):
            raise ValueError(f"{d['id']}: {len(spoken['turns'])} spoken turns vs {len(d['turns'])} in ground truth")
        turns, changed = [], 0
        for g, s in zip(d["turns"], spoken["turns"]):
            if SPEAKER[s["role"]] != g["speaker"]:
                raise ValueError(f"{d['id']} turn {g['idx']}: speaker {s['role']} vs {g['speaker']}")
            changed += _norm(g["text"]) != _norm(s["text"])
            turns.append({**g, "text": s["text"], "start": s["start"], "end": s["end"]})
        roles = {t["role"]: t for t in spoken["turns"]}
        dialogue = {**d, "turns": turns, "full_text": " ".join(t["text"] for t in turns),
                    "audio": f"audio/{d['id']}.wav", "duration_sec": spoken["duration"], "noisy": False}
        if changed:
            dialogue["note"] = (f"{d['note']} · lời theo kịch bản thu âm BTC đợt 1 ({changed}/{len(turns)} lượt khác "
                                "asr/ground_truth.json), entity giữ của BTC")
            dialogue.update(customer_gender="f", customer_region="bac")  # recording script: same woman as D01
        notes[d["id"]] = changed
        dialogues.append(dialogue)
        shutil.copyfile(src / f"{d['id']}.wav", out / "audio" / f"{d['id']}.wav")
        segments = [{"start": t["start"], "end": t["end"], "speaker": t["speaker"]} for t in turns]
        (out / "audio" / f"{d['id']}.segments.json").write_text(
            json.dumps({"id": d["id"], "segments": segments}, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    doc = {**{k: v for k, v in gt.items() if k != "dialogues"},
           "description": "BTC D01–D04 cho test ASR: audio đọc bằng VieNeu-TTS v3 Turbo theo kịch bản thu âm BTC đợt 1, "
                          "đáp án theo đúng lời được đọc (simulator/audio/btc_set.py).",
           "dialogues": dialogues}
    (out / "ground_truth.json").write_text(json.dumps(doc, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return {"dialogues": len(dialogues), "minutes": round(sum(d["duration_sec"] for d in dialogues) / 60, 1),
            "turns_changed_vs_btc": notes}


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--src", type=Path, required=True, help="folder with D0x.wav + D0x.json")
    print(build(ap.parse_args().src))


if __name__ == "__main__":
    main()
