# ASR

The ASR is Whisper large-v3-turbo (`openai/whisper-large-v3-turbo`, local copy under `models/voice/asr/whisper-large-v3-turbo`) through the Hugging Face `transformers` pipeline (`WhisperTurboTranscriber`), with an optional domain prompt (`prompt_builder.py`). It runs locally and is not fine-tuned. PhoWhisper and Faster-Whisper were removed (2026-11-26): `ASR_BACKEND` / `ASR_MODEL` set to them raise an error.

The model is loaded lazily once per transcriber and cached. PyAV decodes supported containers and resamples to mono 16 kHz signed 16-bit WAV. Audio is fed in 30 s windows. Default limits are 100 MiB per input and one hour duration.

Configuration environment variables:

| Variable | Default | Purpose |
|---|---|---|
| `ASR_MODEL` / `ASR_BACKEND` | `whisper_turbo` | `ASR_BACKEND=whisper_cpp` runs the same model through a `whisper-server` |
| `ASR_CPP_URL` | `http://127.0.0.1:8012` | server address (`whisper_cpp`) |
| `ASR_CPP_MODEL` | none | ggml file `scripts/run_voice.sh` starts the server with |
| `ASR_CPP_AUDIO_CTX` | `0` | `768`: faster on clips up to 14 s, less accurate on short ones |
| `ASR_MODEL_NAME` | `openai/whisper-large-v3-turbo` | or a local folder holding it |
| `ASR_LANGUAGE` | `vi` | Transcription language |
| `ASR_DEVICE` | `cuda` if available, else `cpu` | `cpu`, `cuda`, or `auto` (CUDA, then Apple MPS, then CPU) |
| `ASR_COMPUTE_TYPE` | `float16` on GPU, `float32` on CPU | torch dtype |
| `ASR_PROMPT_ENABLED` | `false` | domain prompt (`setup_voice.sh` turns it on for `transformers`; `whisper_cpp` sends none) |
| `ASR_CHUNK_LENGTH_S` | `30` | window length, 0 = whole file |
| `ASR_MAX_NEW_TOKENS` | `0` | generated-token cap (live calls cap by utterance length) |
| `ASR_SAMPLE_RATE` | `16000` | Preprocessing target sample rate |
| `ASR_MAX_DURATION_SECONDS` | `3600` | Maximum decoded duration |
| `ASR_MAX_FILE_SIZE_BYTES` | `104857600` | Maximum encoded input size |

Use `ASRService.transcribe()` for raw transcription or `InputProcessor.process_audio()` to compose ASR with normalization. Text callers use `InputProcessor.process_text()` and do not load a model.

## Independent ASR evaluation

Provide a JSON dataset with explicit, reviewed audio/reference pairs:

```json
{
  "samples": [
    {"audio": "audio/call-01.wav", "reference": "Reviewed transcript here"}
  ]
}
```

Run `python -m core.asr.evaluate --dataset path\\to\\pairs.json`. The report includes WER, CER, failure rate, mean inference time, model, device, and compute type. WER/CER are not reported unless corresponding pairs are supplied; normalization has a separate text-only fixture and evaluator at `python -m experiments.normalization.evaluate`.
