# ASR

The ASR module uses the pretrained multilingual Whisper `small` checkpoint through Faster-Whisper. It runs locally, supports Vietnamese, exposes a replaceable `BaseTranscriber` interface, and uses CPU/int8 by default for a practical CPU baseline. `base` is a smaller/faster alternative; `medium` or larger checkpoints may improve recognition at higher memory and latency cost. PhoWhisper is a Vietnamese-specific candidate for later measured comparison, but is not the default because checkpoint license/deployment terms and comparable project evaluation data have not been verified here. No model is fine-tuned.

The model is initialized lazily once per `FasterWhisperTranscriber` instance and cached there. PyAV decodes supported containers, validates that an audio stream has samples, and resamples/re-encodes to mono 16 kHz signed 16-bit WAV. No noise reduction is applied. Default limits are 100 MiB per input and one hour duration.

Configuration environment variables:

| Variable | Default | Purpose |
|---|---|---|
| `ASR_MODEL_NAME` | `small` | Faster-Whisper model name or local model path |
| `ASR_LANGUAGE` | `vi` | Transcription language |
| `ASR_DEVICE` | `cpu` | `cpu`, `cuda`, or `auto` |
| `ASR_COMPUTE_TYPE` | `int8` | CTranslate2 compute type |
| `ASR_BEAM_SIZE` | `5` | Decoding beam size |
| `ASR_VAD_FILTER` | `false` | Faster-Whisper VAD filter |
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
