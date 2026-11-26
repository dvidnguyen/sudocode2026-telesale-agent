"""Build the ASR test set from BTC's D01–D04 (data/asr_btc/), in the same layout as data/asr_team/.

    PYTHONPATH=. python -m simulator.audio.btc_set --src ../D01-04

Audio: the team's VieNeu-TTS reading of BTC's recording script ("KỊCH BẢN THU ÂM — ĐỢT 1", D0x.wav + D0x.json with
per-turn start/end). Reference text = what is spoken (the recording script). It equals BTC asr/ground_truth.json for
every dialogue since BTC's v2 package (11/2026; D02 is now the same northern woman as D01 there). Turns that
still differ from ground_truth.json keep the spoken text and BTC's per-turn entities. Dialogues BTC marks noisy (D02) get
the noise of BTC's make_audio.py on top of the reading; the clean reading is kept in data/asr_btc/audio_clean/.
"""

from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import tempfile
import unicodedata
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
BTC_GT = ROOT / "BTC-Data-Vong1-TEAMS" / "asr" / "ground_truth.json"
OUT = ROOT / "data" / "asr_btc"
SPEAKER = {"agent": "A", "customer": "C"}


def _norm(text: str) -> list[str]:
    return re.sub(r"[^\w\s]", "", unicodedata.normalize("NFC", text.lower())).split()


def btc_noise(clean: Path, out: Path) -> None:
    """make_audio.add_noise_and_phone_band on the 16 kHz mono file: pink noise + 300-3400 Hz speech (same filter, plus a
    seed so the file can be rebuilt)."""
    with tempfile.TemporaryDirectory() as tmp:
        mono = Path(tmp, "mono16k.wav")
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(clean), "-ac", "1", "-ar", "16000", str(mono)], check=True)
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(mono), "-f", "lavfi",
                        "-i", "anoisesrc=color=pink:amplitude=0.035:sample_rate=16000:seed=2026", "-filter_complex",
                        "[0:a]highpass=f=300,lowpass=f=3400[a];[a][1:a]amix=inputs=2:duration=first:normalize=0",
                        "-ar", "16000", "-ac", "1", str(out)], check=True)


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
        dialogue = {**d, "turns": turns, "full_text": " ".join(t["text"] for t in turns),
                    "audio": f"audio/{d['id']}.wav", "duration_sec": spoken["duration"]}
        if changed:
            dialogue["note"] = (f"{d['note']} · lời theo kịch bản thu âm BTC đợt 1 ({changed}/{len(turns)} lượt khác "
                                "asr/ground_truth.json), entity giữ của BTC")
            dialogue.update(customer_gender="f", customer_region="bac")  # recording script: same woman as D01
        notes[d["id"]] = changed
        dialogues.append(dialogue)
        wav = out / "audio" / f"{d['id']}.wav"
        if d.get("noisy"):
            (out / "audio_clean").mkdir(exist_ok=True)
            shutil.copyfile(src / wav.name, out / "audio_clean" / wav.name)
            btc_noise(src / wav.name, wav)
        else:
            shutil.copyfile(src / wav.name, wav)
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
