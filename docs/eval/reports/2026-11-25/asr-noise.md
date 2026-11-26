# ASR trên audio sạch và nhiễu + D01–D04 (25/11)

> Đo thử, **chỉ đo, không sửa code ASR**. Lệnh ở mục 9, kết quả thô ở `data/asr_team/noise_eval/`. Audio là TTS của team, không phải ghi âm khách thật; số này **không phải** số xếp hạng (BTC chấm trên bộ private thu người thật).

## 1. Tóm tắt

Hai con số khác nhau, không gộp. "Cắt theo mốc đáp án" là cắt hoàn hảo, **chưa phải số đạt được khi chạy thật**.

1. **Cuộc gọi thật (chỉ lời khách, cắt theo mốc đáp án):** WER sạch 19,1%, nhiễu 24,1%. Tên sản phẩm chỉ lấy lại được 22/43 và 20/43.
2. **Cách BTC chấm (cả cuộc, cả hai người), D01–D04 theo đáp án gốc BTC, D02 có nhiễu:** WER 34,2%, entity 34,5%. D01 một mình 103,8% vì Turbo chèn câu quảng cáo YouTube 10 lần. Cắt theo mốc đáp án thì WER 9,3%, entity 31,0%.
3. **Entity D01–D04 có trần 37,9%** dù nghe đúng tuyệt đối: bộ rút entity không có 15 loại khóa BTC chấm.
4. **45 cặp cả hai người:** cắt theo mốc 11,1% sạch, 15,4% nhiễu (39/45 phiên xấu đi, trung vị +3,3 điểm). Đưa cả cuộc một lần: 31,1% và 38,8%, 12/45 và 15/45 phiên có câu bịa.
5. **Cắt theo khoảng lặng (không dùng mốc đáp án), số chạy thật được:** 45 cặp WER sạch **12,4%** (9,1–17,3), nhiễu **15,5%** (13,2–18,0); D01–D04 WER **9,9%**, entity 31,0%. Lệnh: `eval.runners.asr_hypotheses`, tham số cắt chọn trên mốc đáp án của 45 cặp (không chạy ASR) rồi khóa, không chỉnh theo D01–D04.
6. **Khách giọng Trung 38,2% sạch**, Bắc 10,4%, Nam 6,7%. **Chưa rõ** do ASR hay do giọng TTS Trung đọc không rõ (Ngọc Trân 42,9%, Quang Sơn 30,8%); cần nghe lại vài câu.

## 2. Phạm vi

| Có đo | Không đo |
|---|---|
| Whisper Turbo đúng cấu hình `.env.voice` (prompt từ vựng, GPU Mac) | Người thật, micro thật, VAD thật của trình duyệt |
| 45 cặp sạch / nhiễu (cùng phiên), D01–D04 | Diarization (cắt theo mốc đáp án nên không được tính) |
| WER, CER, entity theo BTC, entity từng loại, câu bịa | PhoWhisper, trễ từng câu (p50 / p95) |
| Riêng lời khách, và sau bước lọc + chuẩn hóa của voice | SĐT: bộ 45 phiên không có SĐT trong lời khách |

## 3. Điều kiện

| | |
|---|---|
| Model | Whisper large-v3-turbo cục bộ, Apple M1 Pro (MPS, float16), giải mã mặc định của adapter; RTF 0,29 |
| Cấu hình | `.env.voice`: prompt domain bật, **không** truyền từ riêng theo phiên |
| Audio | `data/asr_team/noise.jsonl`: 45 phiên VieNeu-TTS, 42,8 phút mỗi bên. Đường phố 24 (SNR 5/10/15 dB), sóng yếu 21 (mất gói 2/5/8%). Nhiễu tổng hợp |
| Đáp án | `simulator.audio.ground_truth`, từ lời đã đưa vào TTS (không dùng ASR, không dùng model khi dựng) |
| D01–D04 | Đọc bằng VieNeu-TTS theo kịch bản BTC; lời, entity, vai, miền **khớp 4/4**. D02 nhiễu theo đúng công thức `make_audio.py` (ồn hồng + 300–3400 Hz) |
| Chấm | `wer_cer` của BTC. Chữ số ASR đổi ra chữ, ngàn → nghìn, trăm lẻ → trăm linh (BTC cho chọn dạng, phải nêu rõ) |
| Công bằng | Sạch và nhiễu cùng phiên, cùng lệnh ffmpeg 16 kHz; không loại phiên nào; cấu hình khóa trước khi đo; cùng `core/asr` |

Hai cách cắt: **cả cuộc** (như BTC nhận một file) và **theo câu** (cắt tại mốc đáp án, giống voice nhận từng câu nhưng cắt hoàn hảo).

## 4. Bảng chính

Khoảng trong ngoặc là 95%, lấy mẫu lại theo phiên. "BTC-ent" là entity theo cách BTC (mỗi khóa trúng một giá trị).

| | Phiên | WER sạch | WER nhiễu | CER sạch / nhiễu | BTC-ent sạch / nhiễu |
|---|---|---|---|---|---|
| Cả cuộc | 45 | 31,1% (21,6–42,0) | 38,8% (28,5–49,8) | 28,4 / 35,3 | 82,0 / 73,2 |
| **Theo câu (mốc đáp án), cả hai người** | 45 | **11,1%** (9,5–12,8) | **15,4%** (13,4–17,5) | 5,9 / 9,2 | 86,1 / 78,9 |
| **Theo câu (mốc đáp án), chỉ khách** | 45 | **19,1%** (14,3–24,4) | **24,1%** (19,2–29,3) | 9,5 / 13,5 | 61,7 / 50,0 |
| **Cắt theo khoảng lặng** (chạy thật) | 45 | **12,4%** (9,1–17,3) | **15,5%** (13,2–18,0) | 6,5 / 9,7 | 84,5 / 82,0 |
| Theo câu, sau lọc câu bịa (entity: thêm chuẩn hóa, tính theo từng giá trị) | 45 | 11,0% | 15,3% | | 87,7 / 82,7 |

Hai cách gộp khác nhau: WER ở trên là **gộp** (tổng lỗi / tổng từ). Trung bình mỗi phiên của BTC (`wer_clean` / `wer_noisy`): theo câu 11,2 / 15,5; chỉ khách 19,8 / 24,8; cả cuộc 30,1 / 36,9.

**Entity lấy lại được, theo câu, chỉ khách, sau chuẩn hóa** (66 giá trị):

| Loại | Sạch | Nhiễu |
|---|---|---|
| Tên sản phẩm (SKU) | 22/43 | 20/43 |
| Giá | 5/7 | 6/7 |
| Giờ | 6/9 | 3/9 |
| Diện tích | 5/6 | 4/6 |
| Ngày | 1/1 | 1/1 |

Mã đơn (do agent đọc, cả hai người): sạch 23/31, nhiễu 16/31.

**D01–D04, đáp án gốc BTC** (D01, D03, D04 sạch; D02 nhiễu; 29 entity):

| | WER | CER | Entity | D01 | D02 (nhiễu) | D03 | D04 |
|---|---|---|---|---|---|---|---|
| Cả cuộc | 34,2% | 35,5% | 34,5% | 103,8 | 5,4 | 7,0 | 5,8 |
| **Cắt theo khoảng lặng** (chạy thật) | **9,9%** | 5,5% | 31,0% | 10,2 | 9,6 | 12,1 | 7,3 |
| Theo câu (mốc đáp án) | 9,3% | 5,0% | 31,0% | 9,7 | 8,4 | 12,1 | 6,6 |
| Trần entity (lời đúng tuyệt đối) | 0% | 0% | **37,9%** | | | | |

Entity thấp không phải do ASR là chính: 15 loại khóa BTC chấm (`has_children`, `budget_vnd`, `promo_expiry`, `blocker`, `delivery_days`, `warranty_months`, `return_days`, `size_old`, `size_new`, `color`, `exchange_fee_vnd`, `in_stock`, `competitor_price_vnd`, `min_free_ship_vnd`, `bulky_fee_vnd`) không có trong `core.speech.entities`, dù nghe đúng cũng không rút ra. Phần ASR làm mất so với trần là 1–2 giá trị. Ví dụ D01: ngân sách 5 triệu bị rút thành `price_vnd` đầu tiên, nên khóa giá bị tính sai.

## 5. Theo loại, mức, miền (theo câu)

| Nhóm | Phiên | WER sạch | WER nhiễu |
|---|---|---|---|
| Đường phố 5 dB | 9 | 9,1% | 21,6% |
| Đường phố 10 dB | 8 | 13,2% | 15,7% |
| Đường phố 15 dB | 7 | 12,7% | 15,1% |
| Sóng yếu, mất gói 2% | 8 | 10,3% | 11,8% |
| Sóng yếu, mất gói 5% | 7 | 12,7% | 15,3% |
| Sóng yếu, mất gói 8% | 6 | 9,5% | 11,5% |
| Khách Bắc / Nam / Trung (chỉ khách, sạch → nhiễu) | 13 / 15 / 17 | 10,4 / 6,7 / 38,2% | 15,6 / 10,9 / 43,8% |

Mỗi mức chỉ 6–9 phiên: đọc theo xu hướng, không kết luận từng mức. Riêng "5 dB tệ hơn 10 dB" đủ rõ.

## 6. Câu bịa và lặp

| | Cả cuộc sạch | Cả cuộc nhiễu | Theo câu sạch | Theo câu nhiễu |
|---|---|---|---|---|
| Phiên có câu quảng cáo bịa | 12 | 15 | 2 | 3 |
| Phiên dài quá 1,3 lần lời thật (lặp) | 10 | 10 | 0 | 0 |
| Phiên ngắn dưới 0,7 lần (cụt) | 1 | 2 | 0 | 0 |
| Còn câu bịa sau bộ lọc của voice | | | 0 | 0 |

Câu bịa hay gặp: "Hãy subscribe cho kênh Ghiền Mì Gõ…" (có phiên lặp 10–20 lần). Bỏ câu bịa bằng bộ lọc thì WER cả cuộc giảm còn 19,1% (sạch) và 26,4% (nhiễu). Cũng thấy ở D01.

## 7. Ca sai (10)

| Phiên | Ai | Đáp án | ASR nghe | Vì sao |
|---|---|---|---|---|
| S051 | khách Trung | "…giá sao, chỗ khác anh thấy khoảng sáu phẩy hai triệu" | "thì xe đây hai chiều có mỹ su gố can… 6,2 triều" | Giọng Trung, mất cả tên sản phẩm và "triệu" |
| S261 nhiễu | khách Trung | "hỏi máy tiệt trùng mo át bê bê" | "thì hỏi mày tiệc trung mô ạc bé bế" | Giọng Trung + tên sản phẩm |
| S304 | khách Trung | "vụ e pia y diệt virus cúm" | "vô FBI dịch virus cũng có" | Tên sản phẩm thành từ khác |
| S292 | khách | "mai ba giờ chiều gọi anh nhé" | "Hãy subscribe cho kênh Ghiền Mì Gõ…" | Cả câu bị thay bằng câu bịa, lọc xong còn rỗng, agent không nghe thấy gì |
| S175 | khách | "e pia x" | "AirPierXX" | Tên sản phẩm |
| S028 nhiễu | agent | `OD600037` | `OD 610-037` | Mã đơn sai một chữ số |
| S196 nhiễu | agent | `OD600001` | `OD 600.000 là 0.001` | Mã đơn đọc chữ, ASR chia lại nhóm |
| S308 | khách | "tối nay tám giờ em gọi lại" | "Tối nay, sáng giờ em gọi lại" | Giờ bị nghe nhầm |
| S204 | agent | Samsung AX40, 6.490.000đ | "Samsung AX 46 triệu 490 nghìn" | Đáp án đọc "a ích bốn mươi sáu triệu" không có chỗ ngắt: **không phải lỗi ASR** |
| S296 | khách | 5.500.000đ ("năm triệu rưỡi") | "5 triệu rưỡi" (đúng lời) | ASR đúng, bộ chuẩn hóa không đổi "rưỡi" |

## 8. Giới hạn

- Giọng máy rõ và đều, nhiễu tổng hợp: số này **lạc quan** so với cuộc gọi thật.
- "Theo câu" cắt bằng mốc đáp án. Lúc gọi thật trình duyệt cắt bằng VAD (im 700 ms là chốt), chưa mô phỏng.
- Hai giọng Trung trong bộ này là giọng TTS; có thể do giọng đọc chứ chưa chắc là do người miền Trung.
- Đáp án là lời **yêu cầu** TTS đọc, nên TTS đọc sai thì ASR chịu oan. Entity của đáp án và của ASR dùng chung một hàm rút.
- Chấm riêng lời khách theo entity dùng hàm của team; lời khách chỉ có 66 giá trị.
- 43 phiên cũ trong `data/asr_team/ground_truth.json` (ZeroTTS) **không chấm được với audio hiện tại** (42/43 độ dài lệch), nên không so trực tiếp với PhoWhisper 8,7% hay Turbo 13,35%.

## 9. Chạy lại

```bash
PYTHONPATH=. python -m simulator.audio.btc_set --src ../D01-04      # D01–D04, D02 có nhiễu theo BTC
PYTHONPATH=. python -m eval.runners.asr_noise build
PYTHONPATH=. python -m eval.runners.asr_noise run                   # 45 cặp, cả cuộc (khoảng 25 phút)
PYTHONPATH=. python -m eval.runners.asr_noise run --turns           # theo câu
PYTHONPATH=. python -m eval.runners.asr_noise run --set btc && PYTHONPATH=. python -m eval.runners.asr_noise run --turns --set btc
PYTHONPATH=. python -m eval.runners.asr_noise score [--turns] [--speaker C] [--set btc]
PYTHONPATH=. python -m eval.runners.asr_hypotheses --asr-dir data/asr_btc      # audio → hypotheses.json của BTC
PYTHONPATH=. python -m eval.runners.asr_noise run --split && PYTHONPATH=. python -m eval.runners.asr_noise score --split
PYTHONPATH=. python -m eval.runners.asr_noise btc [--turns]         # D01–D04 theo đáp án gốc BTC
```
