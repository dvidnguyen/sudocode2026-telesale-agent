# Xử lý âm thanh đầu vào: khử noise + VAD trước ASR (26/11)

## 1. Tóm tắt

1. **VAD hiện tại hỏng trong phòng ồn.** UI đang dùng lọc noise có sẵn của browser cộng VAD năng lượng (`mic.ts`). Trên 40 phiên trộn noise, cách này chỉ ra đúng lượt **56,0%**, và 36,9% số lượt bị dính (không chốt được lượt). Lỗi "phòng ồn là không bao giờ chốt" đã được tái hiện.
2. **DeepFilterNet3 + Silero có chặn theo mức to (`silero_gate`) đạt 75,5%**, chỉ còn 10,8% lượt bị dính, trễ chốt 0,50 s. Đây là tổ hợp tốt nhất trong 12 tổ hợp đã thử.
3. **Tiếng người nói hoặc TV phía sau là ca khó nhất.** Silero thường chỉ đúng 3–12%, vì nó nhận đúng tiếng người phía sau là lời nói. Luật chặn theo mức to kéo lên 84–90% ở SNR 15–20 dB, nhưng ở 10 dB trở xuống thì không cách nào vượt 45%.
4. **ASR không nên nghe audio đã qua DFN3.** Khi cắt lượt đúng mốc, WER trung bình khi có noise là 15,8% với audio gốc và 22,6% với audio DFN3. DFN3 chỉ dùng để VAD cắt lượt, còn ASR nhận audio gốc. Tính cả khâu cắt lượt, tổ hợp tốt nhất là webrtc + `silero_gate` (21,8%, hiện tại 23,4%). DFN3 cho VAD chưa thắng về WER trên bộ ASR nhỏ này (8 phiên, phần lớn ở SNR ≥ 5 dB); lợi thế của nó là ở 0–5 dB trong bench VAD.
5. **Việc tiếp theo có lợi nhất:** sửa lỗi tách lượt giữa hai câu. Có hai hướng: chặn mức to theo hai ngưỡng (chặt khi bắt đầu lượt, lỏng khi đang giữ lượt) và thêm AGC trước VAD, hoặc dùng turn detector theo nghĩa câu. Lỗi này làm WER bản sạch tăng từ 11% lên 15%, và khi gọi thật thì agent sẽ trả lời nửa câu.
6. **Đã có module chạy ở server** (`core/voice/frontend.py`), vì cuộc gọi đến từ Zalo/FB không có browser để chạy VAD. Bản streaming cho kết quả gần như bằng bench offline (194 so với 197 lượt đúng trên 259), dùng khoảng 4 cuộc gọi đồng thời trên mỗi core CPU.

## 2. Phạm vi

| Có | Không |
|---|---|
| Khử noise: none, WebRTC NS (giả lập browser), RNNoise, DeepFilterNet3 | Tiếng vang, đặc tính mic, codec của kênh gọi |
| VAD: energy (port `mic.ts`), Silero v5, Silero + chặn mức to | Ngắt lượt theo nghĩa câu (turn detector) |
| ASR Whisper turbo theo cấu hình live (`.env.voice`), cắt đúng mốc và cắt theo VAD | Tách đúng giọng khách, diarization |
| Module server streaming + đo tốc độ | Nối module vào gateway / kênh Zalo-FB |

## 3. Điều kiện

- **Giọng:** lời khách trong 40 phiên `data/asr_team`, chia đều 3 miền, 153 lượt. Mỗi phiên ghép thành một luồng: 2 s đầu chỉ có tiếng phòng, giữa các lượt nghỉ 1,5–4 s.
- **Noise:**
  - DEMAND (thu thật, 16 kHz): cafe (PCAFETER), nha_hang (PRESTO), duong_pho (STRAFFIC), phong_khach (DLIVING), van_phong (OOFFICE), xe_buyt (TBUS).
  - Tự tạo: nguoi_noi (4 giọng agent của phiên khác nói chồng), tivi (1 giọng + nhạc).
  - SNR 0/5/10/15/20 dB so với mức giọng khách, cộng bản sạch.
- **Luật chốt lượt** (của `mic.ts`, dùng chung cho mọi VAD): preroll 300 ms, im 700 ms thì chốt, lượt dưới 250 ms bỏ, dài nhất 30 s.
- **"Lượt đúng"** nghĩa là lượt của khách ra đúng một đoạn: không cắt mất đầu quá 100 ms, không dính sang lượt khác, không chạy tới giới hạn 30 s, và chốt trong khoảng −0,2 đến 1,5 s sau khi khách nói xong.
- **Chọn ngưỡng gate:** quét {15, 20, 25, 30} dB trên 20 phiên dev, không trùng 40 phiên test. Ngưỡng 15 dB tốt nhất (dfn3: 75,3% khi có noise, 92,2% khi sạch).
- **Máy:** Apple M1 Pro. ASR chạy trên MPS.

## 4. VAD

**Tổng (mọi noise, mọi SNR, không tính bản sạch):**

| Khử noise | VAD | Lượt đúng % | Dính / 30 s % | Tách % | Cắt đầu % | Trễ chốt (trung vị) |
|---|---|---|---|---|---|---|
| none | energy | 22,6 | 74,1 | 5,2 | 0,2 | 4,49 s |
| **webrtc** | **energy** (hệ thống hiện tại) | **56,0** | 36,9 | 6,1 | 0,3 | 0,62 s |
| webrtc | silero | 61,5 | 33,9 | 3,3 | 0,8 | 0,64 s |
| webrtc | silero_gate | 71,8 | 18,1 | 8,3 | 0,9 | 0,52 s |
| rnnoise | silero_gate | 69,7 | 17,1 | 10,1 | 2,5 | 0,53 s |
| dfn3 | energy | 73,4 | 15,1 | 8,3 | 2,8 | 0,52 s |
| dfn3 | silero | 68,7 | 27,2 | 3,2 | 0,6 | 0,61 s |
| **dfn3** | **silero_gate** | **75,5** | 10,8 | 10,2 | 3,3 | 0,50 s |

**Theo SNR, tách hai nhóm noise:**

| Khử noise + VAD | DEMAND 0 dB | DEMAND 10 dB | DEMAND 20 dB | người/TV 10 dB | người/TV 15 dB | người/TV 20 dB |
|---|---|---|---|---|---|---|
| webrtc + energy (hiện tại) | 36,3 | 65,4 | 89,3 | 12,7 | 51,6 | 77,1 |
| none + silero | 60,9 | 89,3 | 96,1 | 6,9 | 8,2 | 12,1 |
| webrtc + silero_gate | 57,3 | 88,0 | 89,4 | 44,8 | 83,7 | 89,2 |
| dfn3 + silero | 70,6 | 95,4 | 96,2 | 6,9 | 10,5 | 12,4 |
| dfn3 + silero_gate | 83,3 | 88,2 | 89,3 | 39,9 | 60,8 | 74,5 |

Đọc bảng:
- Silero chỉ phân biệt "có tiếng người hay không". Nó không biết ai nói, nên với người/TV phía sau thì gần như vô dụng nếu không có luật chặn.
- Luật chặn có giá: lượt đúng ở mức cao bị chặn trần khoảng 89–90%, và trên bản sạch tụt từ 96,7% xuống 90,2%, vì khách nói nhỏ cuối câu bị tách lượt. Hướng sửa: chặt khi bắt đầu lượt, lỏng khi đang giữ lượt. Chưa làm.

## 5. ASR

Whisper turbo theo cấu hình live, 8 phiên, khoảng 31 lượt khách mỗi điều kiện; riêng tivi@15 chỉ có 6 phiên vì bench dừng sớm theo yêu cầu. WER gộp trên lời khách của từng phiên. Ký hiệu `oracle:X` nghĩa là cắt đúng mốc trên audio X. Ký hiệu `A+B/vad` nghĩa là `vad` cắt lượt trên audio B, còn ASR nghe audio A.

| Cách | sạch | cafe@15 | cafe@5 | đường phố@5 | người nói@15 | nhà hàng@10 | tivi@15 | TB nhiễu |
|---|---|---|---|---|---|---|---|---|
| oracle:none | 11,2 | 11,6 | 22,9 | 14,3 | 13,4 | 17,2 | 15,1 | **15,8** |
| oracle:webrtc | 11,4 | 14,3 | 22,0 | 14,7 | 12,5 | 17,6 | 14,9 | 16,0 |
| oracle:dfn3 | 11,4 | 13,9 | 30,5 | 19,1 | 25,1 | 24,9 | 21,6 | 22,6 |
| webrtc+webrtc/energy (hiện tại) | 12,1 | 13,0 | 25,1 | 22,6 | 16,0 | 15,1 | 56,1 | 23,4 |
| webrtc+webrtc/silero_gate | 11,4 | 12,3 | 25,1 | 16,5 | 17,1 | 23,9 | 40,5 | **21,8** |
| none+none/silero_gate | 15,4 | 17,2 | 21,5 | 14,3 | 32,7 | 18,0 | 53,5 | 25,1 |
| none+rnnoise/silero_gate | 15,8 | 20,6 | 33,2 | 14,7 | 37,8 | 24,4 | 87,5 | 34,3 |
| none+dfn3/silero_gate | 15,8 | 21,5 | 26,8 | 16,1 | 21,8 | 24,0 | 43,2 | 24,9 |
| dfn3+dfn3/silero_gate | 15,1 | 23,3 | 35,2 | 20,4 | 36,5 | 33,0 | 50,8 | 32,5 |

Đọc bảng:
- **ASR nghe audio gốc.** Khi cắt đúng mốc, audio gốc cho WER 15,8% khi có noise, audio DFN3 cho 22,6%. Cho ASR nghe audio DFN3 là cách tệ nhất trong các tổ hợp dùng `silero_gate` (32,5%). Mặc định của module là `VOICE_ASR_AUDIO=raw`.
- **Dùng DFN3 cho VAD chưa thấy lợi về WER.** none+dfn3 (24,9%) không tốt hơn webrtc+webrtc/silero_gate (21,8%). Bộ ASR chủ yếu ở SNR ≥ 5 dB, nơi hai cách cắt lượt gần như nhau. Lợi thế của DFN3 nằm ở 0–5 dB với noise nền (VAD: 83% so với 57% ở 0 dB), mà vùng đó bộ ASR chỉ có một điều kiện. Thêm nữa, 8 phiên là ít, chênh 2–3 điểm chưa chắc có ý nghĩa.
- **Lỗi lớn nhất còn lại là tách lượt giữa hai câu.** Trên bản sạch, cắt bằng VAD làm WER tăng từ 11,2% lên khoảng 15% khi audio không qua AGC: TTS nghỉ khoảng 700 ms giữa hai câu nên VAD chốt sớm, và Whisper mất ngữ cảnh ở chỗ cắt. Khi gọi thật, lỗi này còn tệ hơn vì agent sẽ trả lời nửa câu. Bản webrtc ít bị hơn (11,4%) vì AGC kéo các âm cuối câu lên, nên luật chặn mức to không cắt chúng.
- **TV phía sau vẫn tệ với mọi cách (40–88%).** Cách hiện tại hay bị dính lượt (56,1%). `silero_gate` đỡ hơn (40,5%) nhưng chưa đủ.

## 6. Tự host: tốc độ và kích thước

| Thành phần | Kích thước | Đo trên M1 Pro, 1 thread |
|---|---|---|
| DeepFilterNet3 streaming ONNX (bản export torchDF, `kimtos-labs/denoiser-dfn3`, sha256 `fe5eb64f…`) | 16 MB, 2,1 triệu tham số | 2,14 ms cho mỗi khung 10 ms (RTF 0,21), trễ 30 ms |
| Silero VAD v5 ONNX | 2,2 MB | RTF 0,006 |
| Cả module (resample + DFN3 + Silero), chunk 20 ms | – | RTF 0,22, khoảng 4 cuộc gọi đồng thời mỗi core |

- Bản streaming so với package Python chính thức chạy offline: trên 10 phiên × 6 điều kiện, tương quan thấp nhất 0,9986, số lượt đúng bằng nhau (166/222).
- Module `core/voice/frontend.py` so với bench offline (10 phiên × 7 điều kiện): 194 so với 197 lượt đúng trên 259.
- Với audio 8 kHz (kiểu tổng đài), lượt bị tách nhiều hơn rõ rệt trên một phiên thử. Phải đo lại khi có audio thật từ kênh gọi.

## 7. Những gì chưa biết

- **Ngắt lượt theo nghĩa câu:** Claude, ChatGPT, Gemini không công bố model bên trong. OpenAI Realtime công khai `semantic_vad` và lọc noise `near_field` / `far_field`; Gemini Live có VAD ở server chỉnh được độ nhạy. Turn detector của LiveKit chính thức không có tiếng Việt, chỉ có plugin bên thứ ba (Namo, `livekit-plugins-turn-detection`). Chưa đo.
- **Tách đúng giọng khách** (để xử lý người nói phía sau ở SNR ≤ 10 dB): chưa làm.

## 8. Giới hạn

- Giọng khách là TTS, noise được cộng số học, không có tiếng vang hay mic thật. Số tuyệt đối lạc quan hơn thực tế, chỉ nên dùng để so các phương án với nhau.
- `webrtc-noise-gain` chỉ gần giống lọc của Chrome/Brave, không y hệt.
- ASR chỉ chạy 8 phiên (khoảng 30 lượt mỗi điều kiện), vì mỗi điều kiện tốn nhiều thời gian.
- Noise người nói được ghép từ giọng agent TTS, có thể trùng giọng đọc với khách.
- RTF của RNNoise (0,11) bị đội do vòng lặp Python, chi phí thật nhỏ hơn nhiều.

## 9. Chạy lại

Venv, cài đặt và nơi đặt noise: [experiments/audio_frontend/README.md](../../../../experiments/audio_frontend/README.md). Model của module: `models/voice/denoise/dfn3_stream.onnx` và `models/voice/vad/silero_vad.onnx` (git-ignored).

```bash
cd experiments/audio_frontend
.venv/bin/python bench_vad.py && .venv/bin/python analyze.py
.venv/bin/python sweep_gate.py && .venv/bin/python recut.py --gate 15
cd ../.. && PYTHONPATH=. .venv/bin/python experiments/audio_frontend/bench_asr.py run --sessions 8
PYTHONPATH=. .venv/bin/python experiments/audio_frontend/bench_asr.py score
.venv/bin/python -m pytest -q core/voice/tests/test_frontend.py
```

Dữ liệu sinh ra nằm ở `data/noise/` (thêm vào `.gitignore` trong đợt này).
