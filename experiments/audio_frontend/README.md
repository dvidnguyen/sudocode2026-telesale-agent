# Audio front-end bench (khử noise + VAD trước ASR)

Đo xem nên xử lý âm thanh đầu vào thế nào trước khi vào VAD và ASR. Bộ test dựng từ chính audio domain của team, không dùng hội thoại ngoài. Kết quả và kết luận: [docs/eval/reports/2026-11-26/audio-frontend-2026-11-26.md](../../docs/eval/reports/2026-11-26/audio-frontend-2026-11-26.md).

## Bộ test

- **Giọng:** 40 phiên `data/asr_team` (chia đều theo miền), chỉ lấy lượt của khách vì đó là thứ mic nghe khi gọi thật. Mỗi phiên ghép thành một luồng: 2 s đầu chỉ có tiếng phòng, giữa các lượt nghỉ 1,5–4 s. Mốc đầu/cuối lượt lấy từ `manifest.jsonl`.
- **Noise:**
  - DEMAND (thu thật, bản 16 kHz, kênh 1): cafe, nha_hang, duong_pho, phong_khach, van_phong, xe_buyt.
  - Tự tạo: `nguoi_noi` (4 giọng agent của phiên khác nói chồng), `tivi` (1 giọng + nhạc tổng hợp).
  - Mức: sạch, SNR 0/5/10/15/20 dB so với mức giọng khách.
- **Dev:** 20 phiên khác (lấy từ `pick_sessions(60)` trừ đi 40 phiên test), chỉ dùng để chọn ngưỡng của `silero_gate`.

## Các phương án

| Tầng | Tên | Là gì |
|---|---|---|
| Lọc noise | `none` | Không lọc |
| | `webrtc` | WebRTC APM NS + AGC (`webrtc-noise-gain`), giả lập `getUserMedia({noiseSuppression, autoGainControl})` của UI hiện tại |
| | `rnnoise` | RNNoise (Xiph) |
| | `dfn3` | DeepFilterNet3 |
| VAD | `energy` | Port của `ui/lib/voice/mic.ts` |
| | `silero` | Silero VAD v5 (ONNX) |
| | `silero_gate` | Silero, chỉ nhận khung không nhỏ hơn mức giọng khách quá 15 dB |

Cả ba VAD dùng chung luật chốt lượt của `mic.ts`: preroll 300 ms, im 700 ms thì chốt, lượt ngắn hơn 250 ms bỏ, dài nhất 30 s.

## Chạy

Venv riêng (Python 3.11, vì DeepFilterNet cần torch 2.2):

```bash
cd experiments/audio_frontend
uv venv --python 3.11 .venv
uv pip install --python .venv/bin/python silero-vad onnxruntime soundfile pyrnnoise deepfilternet "webrtc-noise-gain==1.2.3" "torch==2.2.2" "torchaudio==2.2.2" "numpy<2" scipy
```

Noise DEMAND để ở `data/noise/demand/<ENV>/ch01.wav` (git-ignored). Tải từ zenodo record 1227121, bản `*_16k.zip`.

```bash
.venv/bin/python bench_vad.py --pilot     # 4 phiên, kiểm tra cài đặt
.venv/bin/python bench_vad.py             # 40 phiên → data/noise/bench/vad_rows.jsonl, timing.json, streams/
.venv/bin/python analyze.py               # bảng VAD
.venv/bin/python sweep_gate.py            # chọn ngưỡng gate trên phiên dev
.venv/bin/python recut.py --gate 15       # cắt lại các luồng đã lưu theo ngưỡng đã chọn
cd ../.. && PYTHONPATH=. .venv/bin/python experiments/audio_frontend/bench_asr.py run && \
  PYTHONPATH=. .venv/bin/python experiments/audio_frontend/bench_asr.py score   # ASR: venv của project, cấu hình .env.voice
```

## Bench cho package `core/voice/stream` (phân tầng L0–L5)

Plan: [docs/architecture/voice/voicestream/phan-tang.md](../../docs/architecture/voice/voicestream/phan-tang.md). Hai script này chạy bằng **venv của project** (cần `onnxruntime`, `scipy`), không phải venv bench. Kết quả ghi vào `data/noise/bench/stream/` (git-ignored).

```bash
# T0: bản phân tầng so với module cũ (legacy_stream_frontend.py), 10 phiên test × 7 điều kiện
PYTHONPATH=. .venv/bin/python experiments/audio_frontend/bench_stream.py --t0
# T2: một điểm quét trên phiên dev, đủ lưới noise × SNR (--n 4 để chạy thử trước)
PYTHONPATH=. .venv/bin/python experiments/audio_frontend/bench_stream.py --set dev --grid --cfg endpointer=dual_gate --cfg hold_gate_db=25
# P3: số đo L5 (chỉ nhìn hai kênh) so với đáp án của bench
PYTHONPATH=. .venv/bin/python experiments/audio_frontend/bench_l5.py --n 10
```

`legacy_stream_frontend.py` là bản cũ của `core/voice/frontend.py`. File này chỉ được giữ để chạy lại T0.
