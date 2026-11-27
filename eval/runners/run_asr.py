"""Run a local ASR config over the team audio set and keep raw transcripts for scoring.

    python -m eval.runners.run_asr --config core-whisper-turbo --sessions S002 S011 ...
    python -m eval.runners.run_asr --config whispercpp-turbo --subset select

Configs:
- core-whisper-turbo[-prompt]: Whisper large-v3-turbo through core.asr (models/voice/asr/whisper-large-v3-turbo), as live
- whispercpp-turbo: whisper.cpp (brew whisper-cli) + ggml-large-v3-turbo in ../asr-models, Metal

Same input for all: 48 kHz WAV resampled once to 16 kHz mono (cached, git-ignored), language vi,
greedy decoding, temperature 0, no prompt. Output: data/asr_team/runs/<config>/<id>.txt and
timing.json ({id: {audio_sec, asr_sec}}); model load time is excluded.
"""

from __future__ import annotations

import argparse
import json
import platform
import shutil
import subprocess
import tempfile
import time
import wave
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
# Audio sets: the team's hotline audio, or BTC's D01–D04 read from the recording script (simulator/audio/btc_set.py).
SETS = {"team": ROOT / "data" / "asr_team",
        "btc": ROOT / "data" / "asr_btc"}
ASR_DIR = SETS["team"]
AUDIO_48K = ASR_DIR / "audio"
AUDIO_16K = ASR_DIR / "audio16k"
RUNS = ASR_DIR / "runs"


def use_set(name: str) -> None:
    """Point the module paths at one audio set."""
    global ASR_DIR, AUDIO_48K, AUDIO_16K, RUNS
    ASR_DIR = SETS[name]
    AUDIO_48K, AUDIO_16K, RUNS = ASR_DIR / "audio", ASR_DIR / "audio16k", ASR_DIR / "runs"
MODELS = ROOT.parent / "asr-models"
TURBO = ROOT / "models" / "voice" / "asr" / "whisper-large-v3-turbo"

# Fixed model-selection subset: 5 Bắc + 5 Nam customers, prices and order ids, no hard cases (J051+).
SELECT = ["S002", "S011", "S012", "S023", "S040", "S003", "S004", "S015", "S036", "S090"]

CONFIGS = {
    "whispercpp-turbo": {"backend": "whispercpp", "model": MODELS / "whisper.cpp" / "ggml-large-v3-turbo.bin"},
    "phowhisper-small": {"backend": "transformers", "model": MODELS / "PhoWhisper-small"},
    "phowhisper-medium": {"backend": "transformers", "model": MODELS / "PhoWhisper-medium"},
    # As deployed through core.asr.ASRService with its own defaults (see meta.json "asr_config").
    "core-fasterwhisper-small": {"backend": "core_asr", "model": Path("small"),
                                 "asr": {"backend": "faster_whisper", "model_name": "small"}},
    "core-phowhisper-small": {"backend": "core_asr", "model": MODELS / "PhoWhisper-small",
                              "asr": {"backend": "phowhisper", "model_name": str(MODELS / "PhoWhisper-small"),
                                      "chunk_length_s": 0}},  # adapter before the fix: whole file, CPU
    "core-phowhisper-small-v2": {"backend": "core_asr", "model": MODELS / "PhoWhisper-small",
                                 "asr": {"backend": "phowhisper", "model_name": str(MODELS / "PhoWhisper-small"),
                                         "device": "auto"}},  # 30 s chunks, Apple GPU / CUDA when present
    "core-whisper-turbo": {"backend": "core_asr", "model": Path("openai/whisper-large-v3-turbo"),
                           "asr": {"backend": "whisper_turbo", "model_name": "openai/whisper-large-v3-turbo",
                                   "device": "cuda", "chunk_length_s": 30.0, "stride_length_s": 4.0}}
}


def to_16k(session_id: str) -> Path:
    """Cached 16 kHz mono copy of a session WAV."""
    out = AUDIO_16K / f"{session_id}.wav"
    if not out.exists():
        AUDIO_16K.mkdir(parents=True, exist_ok=True)
        subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-i", str(AUDIO_48K / f"{session_id}.wav"),
                        "-ac", "1", "-ar", "16000", str(out)], check=True)
    return out


def duration(path: Path) -> float:
    with wave.open(str(path)) as w:
        return w.getnframes() / w.getframerate()


def run_whispercpp(model: Path, files: list[Path]) -> dict[str, tuple[str, float]]:
    """{id: (text, asr_sec)}. One process per file; load time measured on a 1 s clip and subtracted."""
    def call(path: Path, out_base: Path) -> float:
        t0 = time.perf_counter()
        subprocess.run(["whisper-cli", "-m", str(model), "-f", str(path), "-l", "vi", "-bs", "1", "-bo", "1",
                        "-tp", "0", "-nf", "-np", "-otxt", "-of", str(out_base)], check=True,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return time.perf_counter() - t0

    tmp = Path(tempfile.mkdtemp())
    silence = tmp / "silence.wav"
    subprocess.run(["ffmpeg", "-loglevel", "error", "-f", "lavfi", "-i", "anullsrc=r=16000:cl=mono", "-t", "1",
                    str(silence)], check=True)
    call(silence, tmp / "warm")  # first call warms the OS file cache
    load = call(silence, tmp / "load")
    out = {}
    for f in files:
        sec = call(f, tmp / f.stem)
        out[f.stem] = ((tmp / f"{f.stem}.txt").read_text(encoding="utf-8").strip(), max(sec - load, 0.0))
    shutil.rmtree(tmp, ignore_errors=True)
    return out


def run_transformers(model: Path, files: list[Path]) -> dict[str, tuple[str, float]]:
    """{id: (text, asr_sec)} with a HF Whisper checkpoint; 30 s chunks, greedy, Vietnamese."""
    import torch
    from transformers import pipeline

    device = "mps" if torch.backends.mps.is_available() else "cpu"
    asr = pipeline("automatic-speech-recognition", model=str(model), device=device,
                   torch_dtype=torch.float16 if device == "mps" else torch.float32)
    kwargs = {"language": "vi", "task": "transcribe", "num_beams": 1, "do_sample": False}
    asr(str(files[0]), chunk_length_s=30, batch_size=1, generate_kwargs=kwargs)  # warm-up
    out = {}
    for f in files:
        t0 = time.perf_counter()
        text = asr(str(f), chunk_length_s=30, batch_size=1, generate_kwargs=kwargs)["text"]
        out[f.stem] = (text.strip(), time.perf_counter() - t0)
    return out


def run_core_asr(asr: dict, files: list[Path]) -> tuple[dict[str, tuple[str, float]], dict]:
    """{id: (text, asr_sec)} through core.asr.ASRService; the first call (model load) is a warm-up."""
    from dataclasses import asdict

    if asr.get("device") == "cuda":
        import torch

        if not torch.cuda.is_available():
            raise SystemExit("This ASR config requires a CUDA GPU; refusing to benchmark Whisper on CPU.")

    from core.asr.config import ASRConfig
    from core.asr.service import ASRService

    config = ASRConfig(**asr)
    service = ASRService(config=config)
    warm = service.transcribe(files[0])
    if warm.status != "success":
        raise SystemExit(f"ASR failed on warm-up: {warm.error}")
    out = {}
    for f in files:
        t0 = time.perf_counter()
        res = service.transcribe(f)
        if res.status != "success":
            raise SystemExit(f"{f.stem}: {res.error}")
        out[f.stem] = (res.raw_text.strip(), time.perf_counter() - t0)
    return out, {k: v for k, v in asdict(config).items() if k != "supported_formats"}


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--config", required=True, choices=sorted(CONFIGS))
    ap.add_argument("--sessions", nargs="*")
    ap.add_argument("--subset", choices=["select", "all"], default="select")
    ap.add_argument("--set", choices=sorted(SETS), default="team", help="btc = D01–D04 (data/asr_btc), all files")
    a = ap.parse_args()
    cfg = CONFIGS[a.config]
    use_set(a.set)
    if a.set == "btc":
        ids = a.sessions or sorted(p.stem for p in AUDIO_48K.glob("D*.wav"))
    else:
        ids = a.sessions or (SELECT if a.subset == "select" else sorted(p.stem for p in AUDIO_48K.glob("S*.wav")))
    files = [to_16k(i) for i in ids]
    asr_config = None
    if cfg["backend"] == "core_asr":
        results, asr_config = run_core_asr(cfg["asr"], files)
    else:
        runner = run_whispercpp if cfg["backend"] == "whispercpp" else run_transformers
        results = runner(cfg["model"], files)

    out_dir = RUNS / a.config
    out_dir.mkdir(parents=True, exist_ok=True)
    timing_path = out_dir / "timing.json"
    timing = json.loads(timing_path.read_text()) if timing_path.exists() else {}
    for sid, (text, sec) in results.items():
        (out_dir / f"{sid}.txt").write_text(text + "\n", encoding="utf-8")
        timing[sid] = {"audio_sec": round(duration(AUDIO_16K / f"{sid}.wav"), 2), "asr_sec": round(sec, 2)}
    timing_path.write_text(json.dumps(timing, indent=1, sort_keys=True) + "\n")
    meta = {"config": a.config, "backend": cfg["backend"], "model": cfg["model"].name, "language": "vi",
            "decoding": "core.asr defaults (asr_config)" if asr_config else "greedy, temperature 0, no prompt",
            "asr_config": asr_config, "machine": platform.platform()}
    (out_dir / "meta.json").write_text(json.dumps(meta, indent=1) + "\n")
    audio = sum(timing[s]["audio_sec"] for s in results)
    asr = sum(timing[s]["asr_sec"] for s in results)
    print(f"{a.config}: {len(results)} files, {audio / 60:.1f} min audio, {asr:.0f} s ASR, "
          f"{asr / (audio / 60):.1f} s per audio minute")


if __name__ == "__main__":
    main()
