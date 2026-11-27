# Voice stream: phân tầng xử lý âm thanh và giữ lượt (plan kiến trúc)

> Trạng thái (2026-11-26): **P1 và P3 đã code** (`core/voice/stream/`), P2 đã đo, **P4 bản thử:** WebSocket `/calls/{id}/voice/stream` (`gateway/voice_stream_routes.py`) cùng lựa chọn "Lớp mới (server)" / "Lớp cũ (trình duyệt)" ở Test Console. L3 turn manager và P0 chưa làm. Kết quả ở mục 9. Tài liệu này thay phần VAD / hết lượt / barge-in của [`kien-truc.md`](kien-truc.md) (mục 2, B.1–B.3, B.8). Số đo dùng làm căn cứ: [`docs/eval/reports/2026-11-26/audio-frontend-2026-11-26.md`](../../../eval/reports/2026-11-26/audio-frontend-2026-11-26.md).

## 0. Vì sao phải phân tầng lại

Hệ thống hiện tại có đủ các phần, nhưng chúng dính vào nhau:

- **VAD và endpointing là một hàm.** Trong `ui/lib/voice/mic.ts`, hàm `frame()` vừa quyết "khung này có tiếng không", vừa đếm 700 ms im để chốt lượt. Muốn đổi cách chốt lượt thì phải sửa luôn VAD.
- **Luật bị chép ở 3 nơi và đã lệch nhau.** `mic.ts` dùng 700 ms, `ui/components/chat/voice-input.tsx` dùng 500 ms, còn `core/voice/frontend.py` chép lại luật của `mic.ts`.
- **Bản tốt nhất chưa được dùng.** `core/voice/frontend.py` (DFN3 + Silero + chặn mức to, chốt đúng 75,5% lượt khi có noise) chỉ có test gọi tới. Cuộc gọi thật vẫn chạy VAD năng lượng (56%). Kênh Zalo/FB không có browser nên càng cần bản ở server.
- **Không có chỗ nào ghi rõ "ai đang giữ lượt".** Trạng thái nằm rải ở các ref của `ui/components/voice/use-voice-call.ts`, `_Active` trong `core/voice/runtime.py`, và gateway.
- **Tên `frontend.py` dễ nhầm với frontend web.** "Audio front-end" là thuật ngữ xử lý tiếng nói, nghĩa là khâu đứng trước ASR. Package mới sẽ đổi tên (mục 3).

Hai khái niệm hay bị dùng lẫn:

- **Endpointing:** khách **nói xong chưa**, hay chỉ đang ngừng lấy hơi. Đây là một quyết định ở cuối mỗi lượt.
- **Turn detection / turn-taking:** **ai đang giữ lượt**, và phải làm gì khi hai bên nói đè, khi khách chen ngang, khi khách đệm "dạ vâng". Việc này kéo dài suốt cuộc gọi. Endpointing là một phần bên trong nó.

## 1. Các quyết định đã chốt

| # | Quyết định | Căn cứ |
|---|---|---|
| D1 | **DFN3 chỉ dùng cho nhánh VAD.** Nhánh VAD dùng cấu hình DFN3 + `silero_gate` (chặn 15 dB) | Chốt đúng 75,5% lượt so với 56% của hệ thống hiện tại. Ở noise nền 0 dB, DFN3 đạt 83,3% so với 57,3% của webrtc |
| D2 | **ASR luôn nghe audio gốc, không nghe audio đã qua DFN3.** Đã test: DFN3 làm méo âm (phụ âm nhòe, dấu thanh méo) nên ASR tệ hơn | Cùng cắt đúng mốc, WER khi có noise là 15,8% với audio gốc và 22,6% với audio DFN3. Kể cả ở quán cafe 5 dB thì audio gốc vẫn thắng (22,9% so với 30,5%) |
| D3 | **Không fine-tune ASR.** Đề bài không cho phép, nên không đưa vào danh sách phương án | Đề bài |
| D4 | **Chưa làm semantic endpointing.** L2 v1 chỉ theo im lặng, có hai ngưỡng. Giao diện của L2 vẫn cho cắm thêm cách khác vào sau | Lo về độ trễ. Làm theo bậc, xem mục 5 |
| D5 | **Hoãn hai ca: nhiều người nói và nói đè (chọn giữ giọng ai).** Ghi nhận là giới hạn đã biết | Ca người nói / TV ở SNR ≤ 10 dB hiện kẹt dưới 45% với mọi cách. Muốn sửa phải làm tách giọng khách, đó là việc lớn |

Lưu ý cho D1: DFN3 **không** thắng ở mọi loại noise. Khi có người nói hoặc TV phía sau (15 dB), webrtc + `silero_gate` đạt 83,7%, còn DFN3 + `silero_gate` chỉ 60,8%. Tính chung thì DFN3 vẫn cao hơn (75,5% so với 71,8%), nên vẫn chốt. Bật tắt DFN3 theo môi trường là việc của sau T3.

## 2. Sáu tầng

```text
                 ┌──────────────── tham chiếu echo: audio agent đã phát + mốc thời gian ───────────────┐
                 ▼                                                                                      │
PCM khách ──► L0 Audio In ──(nhánh ASR: audio gốc)────────────────────────────► ASR ─► CallAgent ─► TTS  │
                 │                                                                ▲                  │   │
                 └─(nhánh VAD: + DFN3)─► L1 VAD ─► L2 Endpointer ─► L3 Turn manager ─────────────────► L4 Output ─► loa
                                                       │                 │                              │
                                                       └─── sự kiện ─────┴──► L5 Ghi âm + Đo ◄── kênh khách + kênh agent
```

| Tầng | Nhiệm vụ duy nhất | Vào → Ra | Không được làm |
|---|---|---|---|
| **L0 Audio In** | Đưa audio về một dạng chuẩn, tách hai nhánh | PCM bất kỳ (8 / 16 / 48 kHz) → `Frame{raw, clean, t}` 16 kHz. `raw` cho ASR, `clean` (qua DFN3) cho VAD | Quyết định có tiếng hay không |
| **L1 VAD** | Khung này có phải giọng khách không | `Frame.clean` → `VadFrame{p, gated, level, t}` mỗi 32 ms (Silero v5 + chặn mức to) | Đếm thời gian, chốt lượt |
| **L2 Endpointer** | Khách nói xong chưa | Chuỗi `VadFrame` → `SpeechStart`, `MaybeEnd` (im ~250–300 ms), `EndOfTurn` (chốt), kèm audio của lượt | Biết agent đang nói hay không |
| **L3 Turn manager** | Ai giữ lượt, và phản ứng thế nào | Sự kiện L2 + trạng thái phát của L4 → hành động: gửi lượt cho agent, dừng tiếng agent, gộp lượt, bỏ qua | Đụng tới audio |
| **L4 Output** | Phát tiếng agent | Câu TTS → audio ra loa. Báo ngược: đang phát / đã phát tới đâu (để cắt câu khi bị ngắt), và **audio đã phát kèm mốc thời gian** (tham chiếu cho AEC ở L0) | Quyết định khi nào dừng |
| **L5 Ghi âm + Đo** | Chứng minh nó chạy tốt trên cuộc gọi thật | Kênh khách (audio gốc) + kênh agent + log sự kiện L2/L3 → file stereo + số đo sau cuộc gọi | Can thiệp vào cuộc gọi đang chạy |

### L0 Audio In

Thứ tự xử lý (AEC phải đứng **trước** khử noise, vì khử noise làm méo tín hiệu, sau đó AEC không khớp được với tham chiếu nữa):

```text
resample 16 kHz → [lọc thông cao ~80 Hz] → [AEC] → [AGC] ──► nhánh ASR (raw)
                                                       └──► DFN3 ──► nhánh VAD (clean)
```

| Bước | v1 | Ghi chú |
|---|---|---|
| Resample | Có (đã có `Resampler` trong `frontend.py`) | |
| Lọc thông cao | Bật cho nhánh VAD. **Nhánh ASR: tắt** cho tới khi T3 đo xong | Rất rẻ. Bỏ tiếng ù điện, rung bàn |
| AEC | Chưa (xem câu hỏi mở Q2) | Cần tham chiếu từ L4 |
| AGC | Bật cho nhánh VAD. **Nhánh ASR: tắt** cho tới khi T3 đo xong | Report cho thấy AGC giảm lỗi tách lượt, vì kéo âm cuối câu lên trên ngưỡng chặn |
| DFN3 | **Chỉ nhánh VAD** (D1, D2) | Trễ 30 ms, RTF 0,21 |

Mọi xử lý trên nhánh ASR đều **mặc định tắt** cho tới khi có số đo chứng minh nó không làm WER tăng. Team đã thấy một lần là "làm sạch" lại làm ASR tệ hơn (D2).

### L1 VAD

- Silero v5 ONNX, khung 512 mẫu (32 ms).
- `silero_gate`: khung nhỏ hơn mức giọng khách quá 15 dB thì không tính là giọng khách. Mức giọng khách được học dần từ những khung chắc chắn là giọng.
- Ra `p` (xác suất có tiếng) và `gated` (có qua chặn mức to không). L1 **không chứa luật thời gian**, kể cả số khung liên tiếp để bắt đầu lượt. Những luật đó thuộc L2.
- Sau này cắm thêm được: tách giọng khách (personal VAD), theo D5.

### L2 Endpointer

Giao diện chung: nhận từng `VadFrame`, trả về danh sách sự kiện. Có nhiều cách cài đặt, thay nhau được:

| Cách | Làm gì | Khi nào |
|---|---|---|
| `SilenceEndpointer` | Luật hiện tại: 2 khung có tiếng thì bắt đầu, im 700 ms thì chốt, bỏ lượt dưới 250 ms, dài nhất 30 s, giữ 300 ms trước khi nói | v1, dùng cho T0 (không lùi) |
| `DualGateEndpointer` | Ngưỡng chặn **chặt** khi bắt đầu lượt (để noise không mở được lượt), **lỏng** khi đang giữ lượt (để khách nói nhỏ cuối câu không bị cắt) | v1, mục tiêu chính của Phase 2 |
| `LexicalEndpointer` | Dùng transcript có được ở `MaybeEnd` để co giãn thời gian chờ im (mục 5, bậc 3) | Sau, chỉ khi bậc 2 đã xong |
| Model chốt lượt theo âm thanh (Smart Turn v3) | Đoán hết câu từ âm thanh, ~12 ms trên CPU, danh sách ngôn ngữ có tiếng Việt nhưng **chưa kiểm độ chính xác** | Ứng viên sau, không thuộc v1 |

Ví dụ lỗi mà L2 phải xử lý:

> Agent: "Anh cho em xin số điện thoại ạ."
> Khách: "Không chín… *(ngừng 0,8 s)* …tám bốn… *(ngừng)* …bảy hai sáu…"

`SilenceEndpointer` cắt ngay ở chỗ ngừng đầu tiên. `DualGateEndpointer` không cứu được ca này, vì ở đây khách im thật. Phải tới `LexicalEndpointer` mới xử lý được (đọc dở số điện thoại thì chờ thêm).

`MaybeEnd` có từ v1, dù chưa ai dùng tới. Nó là chỗ để sau này cắm thêm "chạy ASR trước" (bậc 2) mà không phải sửa giao diện.

### L3 Turn manager

Một state machine viết rõ ràng. Mỗi lần chuyển trạng thái đều ghi log, đưa sang L5:

```text
           SpeechStart                 EndOfTurn                 câu đầu tiên ra loa
 NGHE ───────────────► KHÁCH NÓI ─────────────────► AGENT NGHĨ ─────────────────────► AGENT NÓI
  ▲                        ▲                          │   │                              │  │
  │                        │ khách nói tiếp < ~1 s    │   │ khách nói chen               │  │ khách ngắt (qua lọc)
  │                        └── (gộp lượt, hủy câu ◄───┘   └► ghi lại, đáp ngắn           │  ▼
  │                             trả lời đang soạn)           (interject hiện có)         │ BỊ NGẮT ─► KHÁCH NÓI
  └──────────────────────────────────────── phát xong + ECHO_TAIL ───────────────────────┘
```

Luật v1 (đa số lấy lại từ code hiện có, gom về một chỗ):

- **Ngắt lời phải qua lọc:** đủ mức to **và** đủ dài (hiện là 10 khung, khoảng 200 ms, với ngưỡng cao hơn). Tiếng ho, tiếng gõ, noise không tính là ngắt.
- **"Dạ", "vâng", "ừ" ngắn trong lúc agent nói thì agent không dừng.** v1 nhận ra bằng độ dài: dưới khoảng 400 ms. Mốc này phải đo ở T4.
- **Gộp lượt:** sau `EndOfTurn` mà khách nói tiếp trong khoảng 1 s, trước khi agent ra tiếng, thì hủy câu trả lời đang soạn và gộp thành một lượt. Ca này semantic endpointing cũng không cứu được: "Dạ đúng rồi. *(ngừng)* Em gửi giúp chị về địa chỉ cũ nhé." Câu đầu đã là một câu hoàn chỉnh.
- **Khách chen lúc agent đang nghĩ:** giữ hành vi `interject` hiện có (ghi lại, đáp một câu ngắn, câu khách chen thành lượt tiếp theo).
- Half-duplex có còn là mặc định không: câu hỏi mở Q3.

Code chuyển về đây: ref `busy` / `muted` / `guarded` / `cutNo` / `streamNo` của `use-voice-call.ts`, `_Active` và phần xử lý barge / interject của `runtime.py`. `runtime.py` chỉ còn lo ASR → `CallAgent.respond_stream` → TTS, và nhận lệnh từ L3.

### L4 Output

Giữ `ui/lib/voice/player.ts` (phát ở client). Thêm vào:

- Báo **mốc thời gian thật** mỗi đoạn được phát. AEC ở server (nếu chọn) và số đo của L5 đều cần.
- "Đã phát tới đâu" khi bị ngắt: hiện đang ước lượng theo tỉ lệ thời gian trên số chữ (`onBarge`). v1 giữ nguyên cách này, nhưng chuyển sang L3 tính.

### L5 Ghi âm + Đo

- Mỗi cuộc ghi một file **stereo**: kênh trái là khách (audio gốc, trước mọi xử lý), kênh phải là agent (đúng audio đã phát, đúng mốc thời gian). Ghi kèm log sự kiện của L2/L3.
- Sau cuộc gọi, chạy Silero **riêng từng kênh** để ra các số đo:

| Số đo | Cách tính |
|---|---|
| **Độ trễ phản hồi p50 / p95 / p99** | Từ lúc kênh khách hết tiếng (khung cuối còn tiếng, đúng định nghĩa TTFA của BTC) tới lúc kênh agent có tiếng. Không dùng trung bình |
| **Nói đè (talk-over)** | Agent lên tiếng trong lúc kênh khách còn tiếng. Có lọc mức to và độ dài để bỏ tiếng ho, noise |
| **Chốt sớm** | Kênh khách có tiếng lại trong khoảng 1 s sau `EndOfTurn`, tức khách bị cắt lời |
| **Chốt muộn** | Khoảng lặng giữa hai bên vượt ngưỡng (ví dụ 1,5 s) mà không có câu chờ nào |
| **Ngắt nhầm** | L3 dừng agent nhưng kênh khách không có giọng thật (echo, TV) |

- Cùng một bộ số dùng cho bench (audio giả lập) lẫn cuộc gọi thật (Zalo/FB sau này). Không phải dựng lại công cụ đo.
- **Giọng khách là dữ liệu cá nhân.** File ghi âm cần thời hạn lưu và cơ chế xoá, giống cách xử lý PII trong memory. Mặc định chỉ ghi khi bật cờ (`VOICE_RECORD=true`).

## 3. Code: từ hiện tại sang các tầng

Package mới: `core/voice/stream/`. Python không cho dấu `-` trong tên package. Docs đã gọi phần này là "voicestream".

```text
core/voice/stream/
├── config.py          StreamConfig: mọi cờ VOICE_* của L0–L2
├── audio_in.py    L0  Resampler, DeepFilter (chuyển từ frontend.py), HPF, AGC; AEC để sau
├── vad.py         L1  Silero + gate (chuyển từ StreamFrontend._run_vad, bỏ phần đếm thời gian)
├── endpoint.py    L2  Endpointer (giao diện), SilenceEndpointer, DualGateEndpointer
├── turns.py       L3  TurnManager (state machine) — chưa làm, chờ Q1 (P4)
├── session.py         ghép L0→L3 cho một cuộc gọi; thay StreamFrontend
├── recorder.py    L5  ghi stereo + log sự kiện
├── metrics.py     L5  số đo sau cuộc gọi (dùng chung cho bench và cuộc thật)
└── tests/
```

| Hiện tại | Đi về đâu |
|---|---|
| `core/voice/frontend.py` (`FrontendConfig`, `DeepFilter`, `Silero`, `StreamFrontend`) | Tách ra `audio_in.py`, `vad.py`, `endpoint.py`, `session.py`. Cờ `.env` (`VOICE_DENOISE`, `VOICE_VAD*`, `VOICE_SILENCE_MS`…) giữ nguyên tên |
| `core/voice/tests/test_frontend.py` | `core/voice/stream/tests/` |
| VAD + chốt lượt trong `ui/lib/voice/mic.ts` | Bỏ khi transport mới chạy (Q1). Giữ một thời gian làm đường dự phòng khi server chưa sẵn |
| `PAUSE_MS = 500` trong `ui/components/chat/voice-input.tsx` | Đây là ô **đọc chính tả** vào khung chat, không phải cuộc gọi. Giữ ở client trong v1, ghi rõ là ngoài phạm vi |
| Ref turn-taking trong `use-voice-call.ts` | L3 `turns.py`. Client chỉ còn hiển thị trạng thái do server báo |
| `_Active`, `barge`, `interject` trong `core/voice/runtime.py` | L3. `runtime.py` giữ ASR → agent → TTS |
| `ui/lib/voice/player.ts` | Giữ (L4), thêm báo mốc thời gian phát |
| `experiments/audio_frontend/` | Giữ làm bench. `bench_vad.py` gọi `core/voice/stream` thay vì code riêng, để bench và production chạy cùng một code |

## 4. Ngân sách độ trễ

Mốc của BTC: **TTFA p95 ≤ 2,5 s**, tính từ khung cuối còn tiếng của khách. Mốc này giữ nguyên dù VAD chạy ở client hay server.

| Khâu | Hiện tại | Sau khi phân tầng (v1) | Nguồn số |
|---|---|---|---|
| L0: resample + DFN3 | 0 (browser lọc) | +30 ms trễ của DFN3 | Đo trong report |
| L1: khung Silero | 20 ms (khung energy) | 32 ms | Kích thước khung |
| L2: chờ im để chốt | 700 ms | 700 ms (v1 không đổi) | Cấu hình |
| Mạng: audio lên server | Gửi một lần cả câu sau khi chốt | Gửi liên tục từng khung, nên lúc chốt audio đã nằm sẵn ở server | **Chưa đo** |
| ASR | ? | Không đổi | **Chưa tách riêng** |
| LLM ra token đầu + TTS ra âm đầu | ? | Không đổi | **Chưa tách riêng** |
| **Tổng** | khoảng 1,7 s (**ước lượng, chưa đo theo khâu**) | khoảng như cũ, cộng 40 ms | |

- Con số "700 ms chiếm khoảng 40% độ trễ" là **ước lượng**. Phase 0 phải đo tách khâu trước khi tin vào nó.
- Phân tầng v1 **không nhằm giảm độ trễ**. Mục tiêu là chốt đúng lượt hơn, trong khi độ trễ không tăng quá ~50 ms.

## 5. Endpointing theo bậc (để không đội độ trễ)

Bậc nào làm **p95 tăng** thì bỏ bậc đó.

| Bậc | Làm gì | Ảnh hưởng độ trễ | Trạng thái |
|---|---|---|---|
| 1 | `DualGateEndpointer` | Không đổi. Giảm lỗi tách lượt | v1 |
| 2 | Chạy ASR ngay ở `MaybeEnd` (~300 ms im), song song với phần chờ còn lại. Lượt được chốt thì có sẵn chữ. Khách nói tiếp thì bỏ kết quả đó | **Giảm** gần hết thời gian ASR. Đổi lại máy yếu đôi khi phải chạy ASR hai lần | Sau v1 |
| 3 | `LexicalEndpointer`: dựa vào chữ có được ở bậc 2. Câu kết bằng "ạ / nhé / nha / không? / chưa?" thì chốt sớm (~300 ms). Câu kết bằng "và / thì / là / với / cái…" hoặc đọc dở số điện thoại thì chờ thêm (tới 1,2–1,5 s). Luật trên chữ tốn chưa tới 1 ms | **Giảm** trung bình. Chỉ ca dở câu mới chờ lâu hơn | Sau bậc 2 (D4) |
| 4 | Model nhỏ đoán hết câu (classifier cỡ PhoBERT, hoặc Smart Turn v3). **Không dùng LLM** | +10–20 ms | Chỉ làm nếu bậc 3 chưa đủ |

## 6. Phase và kế hoạch test

Mỗi phase có một **cửa test** phải qua thì mới sang phase sau. Mỗi bench chạy thử khoảng 4 phiên (pilot) rồi mới chạy cả bộ.

| Phase | Làm gì | Test (cửa) | Vạch qua |
|---|---|---|---|
| **P0 Đo nền** | Chạy `eval/runners/run_voice.py` (đã viết ở B.9, chưa chạy) cùng số đo `measures` trên UI. Tách độ trễ theo khâu: chờ im / ASR / LLM / TTS | **T5** | Có bảng p50 / p95 theo từng khâu. Đây là số nền, chưa đặt vạch |
| **P1 Tách tầng** | Tạo `core/voice/stream/`, chuyển `frontend.py` sang L0 / L1 / L2 (`SilenceEndpointer`) + `session.py`. Chưa đổi hành vi | **T0** không lùi: 10 phiên × 7 điều kiện, so với `StreamFrontend` cũ | Lượt đúng chênh ≤ 1% (cũ là 194/259) |
| | | **T1** VAD theo khung: F1, tỉ lệ khung nhận nhầm khi có người / TV phía sau | Số nền |
| **P2 Endpointer v1** | `DualGateEndpointer`; thêm HPF + AGC vào nhánh VAD | **T2**: 40 phiên test, chọn tham số trên 20 phiên dev riêng | Tách < 5%, lượt đúng ≥ 85% ở SNR ≥ 10 dB, ≥ 95% khi sạch, trễ chốt trung vị ≤ 0,5 s |
| | | **T3**: WER khi cắt bằng VAD, nâng từ 8 lên khoảng 20 phiên, thêm SNR 0–5 dB. So DFN3 với webrtc ở nhánh VAD. Đo luôn HPF / AGC trên nhánh ASR xem có làm WER tăng không | Xác nhận D1. HPF / AGC chỉ được bật cho ASR khi WER không tăng |
| **P3 L5 Đo** | `recorder.py` + `metrics.py`. Chạy được trên audio bench trước, chưa cần cuộc thật | `bench_l5.py`: mô phỏng agent trả lời mỗi lượt sau 0,8 s, rồi so số L5 (chỉ nhìn hai kênh) với đáp án của bench | Số chốt sớm và nói đè lệch ≤ 10% so với đáp án; độ lệch độ trễ được ghi lại |
| **P4 Transport + L3** | Quyết Q1, nối `session.py` vào gateway, viết `TurnManager`, client chỉ còn gửi audio và phát | **T4** chen ngang (dữ liệu mới: tiếng agent + khách chen ở các mốc + echo giả lập, giảm 10–20 dB, trễ 50–150 ms) | Ngắt nhầm < 5%, agent im ≤ 300 ms sau khi khách chen |
| | | **T5 chạy lại** qua UI, so với P0 | TTFA p95 không tăng quá 50 ms, vẫn ≤ 2,5 s |
| **P5 Thật** | Mic thật (loa ngoài + tai nghe, A.13), audio 8 kHz qua codec, sau này audio Zalo/FB | **T6**: chạy lại T2 + số L5 trên audio thật | So độ lệch giữa số bench và số thật |
| Sau v1 | Bậc 2 → bậc 3 của mục 5; AEC ở server; bật tắt DFN3 theo môi trường; tách giọng khách (D5) | Mỗi việc một bench riêng, cửa là p95 không tăng | |

Thứ tự P0 và P1 không phụ thuộc nhau, làm song song được. P4 phụ thuộc Q1.

## 7. Câu hỏi mở (cần chốt trước P4)

**Q1. Transport: gửi audio lên server thế nào?** `ui/CLAUDE.md` đang quy định voice dùng POST WAV từng câu + SSE, không dùng WebSocket ([`kien-truc.md`](kien-truc.md) mục 2 giải thích lý do). Muốn L0–L3 chạy ở server thì server phải nhận audio **liên tục**.

| Cách | Được | Mất |
|---|---|---|
| (a) WebSocket hai chiều cho voice: lên là PCM, xuống là sự kiện + audio | Đúng kiểu streaming, trễ thấp, gần với cách Zalo/FB đẩy audio | Phá quy ước trong `ui/CLAUDE.md` (phải sửa file đó). Proxy `/api/gw/*` của Next phải cho WebSocket đi qua, hoặc UI nối thẳng gateway |
| (b) Upload PCM theo chunk (POST mỗi 100–200 ms) + giữ SSE xuống | Giữ quy ước hiện tại | Mỗi chunk một request, overhead lớn, thứ tự và mất chunk phải tự xử lý |
| (c) Giữ POST WAV từng câu, chỉ chuyển VAD lên server | Ít sửa nhất | Không làm được L5 stereo, không làm được AEC ở server, browser vẫn phải tự cắt câu |

Khuyên: **(a)**, chỉ cho route voice. Chat giữ SSE như cũ. Lý do: L5, AEC ở server, và kênh Zalo/FB đều cần audio liên tục. (c) không đi tới đích được.

**Q2. AEC đặt ở đâu?** Khuyên: v1 **giữ `echoCancellation` của browser, tắt `noiseSuppression` và `autoGainControl`**. L0 đã khử noise, nếu để browser khử nữa thì audio bị xử lý hai lần. AEC ở server (WebRTC AEC3 hoặc speexdsp) để sau, vì nó cần L4 báo mốc thời gian phát chính xác, và độ trễ mạng thay đổi liên tục. Với Zalo/FB, điện thoại của khách thường đã tự chống echo.

**Q3. Half-duplex có còn là mặc định?** Khuyên: **giữ half-duplex làm mặc định cho tới khi T4 đạt vạch.** Sau đó mới cho mặc định ngắt lời được khi đeo tai nghe. Loa ngoài vẫn half-duplex cho tới khi có AEC ở server.

## 8. Ngoài phạm vi v1

- Semantic / lexical endpointing (D4, mục 5 bậc 3–4).
- Tách giọng khách, nhiều người nói, nói đè (D5).
- Fine-tune ASR (D3).
- Bật tắt DFN3 theo môi trường.
- Ô đọc chính tả trong khung chat (`voice-input.tsx`).

## 9. Kết quả đã đo (2026-11-26)

Lệnh chạy: `experiments/audio_frontend/README.md`, mục "Bench cho package `core/voice/stream`". Số liệu thô nằm ở `data/noise/bench/stream/`.

| Test | Kết quả | Kết luận |
|---|---|---|
| **T0** không lùi (10 phiên test × 7 điều kiện) | Module cũ: 190/259 lượt đúng. Bản phân tầng: 190/259, mọi cột khác cũng bằng nhau | Đạt. Report 26/11 ghi 194 là số của một bản cũ hơn của module |
| **P3** L5 so với đáp án (10 phiên × 7 điều kiện, agent trả lời sau 0,8 s) | Chốt sớm: L5 67, đáp án 71. Nói đè: L5 56, đáp án 60. Độ trễ trung vị: L5 1,76 s, đáp án 1,48 s; p95: 2,43 s so với 1,81 s | Đạt mức lệch ≤ 10% cho chốt sớm và nói đè. **Hai lệch đã biết:** (1) với noise TV, L5 tưởng giọng TV là khách nên đếm thừa chốt sớm (16 so với 2); (2) độ trễ L5 cao hơn khoảng 0,3 s vì Silero coi phần đuôi câu nhỏ là im lặng. Khi so hai lần đo bằng L5 với nhau thì mức lệch này triệt tiêu |
| **T2** dev, đủ lưới 41 điều kiện × 20 phiên | `silence`: 75,5% lượt đúng, tách 6,2%, dính 12,9%. `silence` + HPF: 75,0%, tách 6,5%, dính 12,8% | HPF không có lợi, nên để tắt |
| **T2** dev, thử 4 phiên × 7 điều kiện | `silence` 84,0% (dính 5,9%). `dual_gate` lỏng 25 dB: 75,6% (dính 22,7%). Lỏng 20 dB: 79,0% (dính 16,0%). AGC: 65,5% | Nới ngưỡng lúc đang giữ lượt thì giọng người hoặc TV phía sau giữ lượt mở thay khách, nên lượt bị dính tăng mạnh. AGC kéo cả noise lúc khách im lên. **Cả hai không dùng.** Lần chạy đủ lưới cho `dual_gate` đã dừng giữa chừng theo yêu cầu, vì bản thử đã đủ rõ |

**Mặc định giữ nguyên:** `VOICE_ENDPOINTER=silence`, HPF và AGC tắt. Lỗi tách giữa câu còn lại phần lớn đến từ chỗ khách ngừng giữa hai câu đã trọn nghĩa (≥ 700 ms). Lỗi này luật theo mức to không sửa được. Phải để L3 gộp lượt, hoặc làm luật từ vựng (mục 5, bậc 3).

Từ đây ưu tiên **thử bằng cuộc gọi thật** thay vì chạy bench lớn. Để gọi thử được với các tầng mới thì phải làm P4 (nối vào gateway), và P4 cần chốt Q1 trước.

## 10. Gọi thử lớp mới (P4 bản thử)

- **Q1 đã chốt: dùng WebSocket, chỉ cho route voice stream.** Chat và lớp cũ vẫn giữ POST + SSE. Phải khởi động lại gateway thì route mới chạy.
- Test Console → **Gọi thoại** → **Xử lý giọng đầu vào: Lớp mới (server)**. Mic stream PCM 16 kHz lên. Browser giữ khử echo, tắt khử noise và tự chỉnh âm lượng (theo khuyên ở Q2). Gateway chạy `StreamSession` (cờ `VOICE_*` trong `.env`), mỗi lượt được chốt thì gọi `VoiceRuntime.turn` như route POST cũ.
- Half-duplex như cũ: agent nói thì client ngừng gửi audio. Mic mở lại thì gửi `reset` để server bỏ phần nghe dở. Ngắt lời (barge-in) và bắt máy vẫn đi qua route HTTP cũ.
- Khách nói khi agent đang xử lý: server gọi `interject`, giống client cũ.
- Bật `VOICE_RECORD=true` thì mỗi cuộc được lưu vào `data/voice_calls/`: `<giờ>-<session>.wav` (stereo, trái là khách, phải là agent), `.events.jsonl` và `.metrics.json` (số đo L5). Tiếng agent được đặt vào file theo mốc gửi, chưa theo mốc phát thật, nên độ trễ trong `metrics.json` thấp hơn thực tế một khoảng bằng độ trễ mạng + buffer phát.
- Chưa làm: L3 state machine riêng (luật turn-taking vẫn ở `use-voice-call.ts` + `runtime.py`), gộp lượt, trang `/call` vẫn chỉ có lớp cũ.
