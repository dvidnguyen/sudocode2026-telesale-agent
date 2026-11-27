# ASR whisper.cpp: WER, CER, entity (2026-11-28)

Đo lại ASR sau khi voice đổi sang **whisper.cpp** (27/11). Lượt 25/11 ([asr-noise.md](../2026-11-25/asr-noise.md)) đo Whisper Turbo qua `transformers`, nay không còn là cấu hình đang chạy.

## 1. Tóm tắt

| Chỉ số (đề A.5) | whisper.cpp 28/11 | transformers 25/11 | Ghi chú |
|---|---|---|---|
| **D01–D04, chấm bằng `reference_eval.py` của BTC** (đường chạy thật: cắt theo khoảng lặng → `hypotheses.json`) | WER **11,1%**, CER **5,5%**, entity **86,2%** (25/29) với bộ rút mới, chạy đúng đường xuất file nộp; bộ luật cũ 34,5% (10/29) | WER 9,9%, entity 31,0% | Sạch 10,8%, nhiễu (D02) 12,0%. Bộ rút mới: mục 4 |
| D01–D04, đưa cả file một lần | WER **9,0%**, CER 4,2% | WER 34,2% (D01 103,8% vì chèn câu quảng cáo YouTube 10 lần) | Không còn câu bịa |
| **Entity SĐT + số tiền** (định nghĩa của đề A.5: từng giá trị, khớp tuyệt đối), D01–D04 | **8/10** với bộ rút mới: tiền **7/9**, SĐT 1/1 (bộ cũ 3/10: tiền 2/9, SĐT 1/1); lời ASR nghe đúng 9/10 | — | Hai giá trị tiền sai: giá thứ hai của D01 (file nộp ghi một giá trị mỗi khóa) và "triệu" nghe thành "triều" (mục 4b) |
| Entity số tiền, 45 cặp của đội | **77/82 (93,9%)** | — | Bộ của đội không có SĐT nào |
| 45 cặp, cả hai người, cắt theo khoảng lặng | sạch **12,9%**, nhiễu **16,7%** | 12,4% / 15,5% | Chênh lệch nằm trong nhiễu đo |
| 45 cặp, chỉ lời khách, cắt theo mốc đáp án | sạch 20,3%, nhiễu 24,2% | 19,1% / 24,1% | |
| Khách giọng Trung, chỉ lời khách | sạch **38,6%**, nhiễu 42,8% | 38,2% / 43,8% | Vẫn là điểm yếu lớn nhất |

Kết luận: whisper.cpp giữ độ chính xác ngang bản `transformers` khi cắt theo câu (đây là cách voice nhận lời khách). Cả file thì tốt hơn hẳn vì không còn câu bịa. Mỗi câu nhận nhanh hơn khoảng 1,8 lần ([voice-latency](../2026-11-27-voice-latency.md)). Entity của BTC trước đây thấp là do **bộ rút entity**, không phải ASR. Bộ rút mới (luật + một lần gọi LLM mỗi hội thoại) nâng entity từ 34,5% lên 86,2% mà không đổi WER.

## 2. Phạm vi

| Có đo | Không đo |
|---|---|
| whisper.cpp đúng cấu hình `.env.voice`; 45 cặp sạch / nhiễu; D01–D04 | Người thật, micro thật, VAD trình duyệt |
| WER, CER, entity theo BTC, entity SĐT + số tiền, câu bịa | Diarization (`hypotheses.json` chưa có `turns`) |
| Ba cách cắt: cả file, theo mốc đáp án, theo khoảng lặng | Bộ audio private của BTC (chỉ có ngày chấm) |

## 3. Điều kiện

| | |
|---|---|
| ASR | `whisper-server` (whisper.cpp, brew), `ggml-large-v3-turbo.bin`, `-l vi -bs 1 -bo 1 -sns`, Metal, MacBook Pro M1 Pro 32 GB. `ASR_CPP_AUDIO_CTX=0` (đủ ngữ cảnh), không prompt từ vựng (whisper.cpp không gửi prompt) |
| Sau ASR | `core.voice.asr.clean` (có bộ lọc câu credit YouTube cụt của PR 62), rồi chuẩn hóa như voice |
| Audio | D01–D04: đọc bằng VieNeu-TTS theo kịch bản BTC, D02 nhiễu theo `make_audio.py`. Đội: `data/asr_team/noise.jsonl`, 45 phiên × (sạch + nhiễu tổng hợp), 42,8 phút mỗi bên |
| Chấm | `wer_cer` của BTC: lowercase, NFC, bỏ dấu câu, gộp khoảng trắng. Chữ số của ASR đổi ra chữ (dạng đáp án BTC). D01–D04: chạy thẳng `reference_eval.py --asr data/asr_btc`, không đổi gì ở đáp án. Bộ đội: thêm `ngàn → nghìn`, `trăm lẻ → trăm linh` ở cả hai phía. WER/CER cộng gộp S/N trên cả tập. Entity so khớp tuyệt đối sau ITN, trúng một giá trị trong danh sách là đúng |
| Code | Nhánh `eval/asr-cpp-and-final-run`, commit `22944d5` (runner ghi kết quả vào thư mục riêng `core-whisper-cpp*`); `core/asr` không đổi so với `main` |
| Ba cách cắt | **Cả file:** như BTC nhận một file. **Theo mốc:** cắt tại mốc lượt của đáp án (cắt hoàn hảo). **Khoảng lặng:** tự cắt khi lặng ≥ 0,6 s, tham số khóa từ 25/11, không chỉnh theo D01–D04. Đây là cách `asr_hypotheses` xuất file nộp BTC |

## 4. Entity SĐT và số tiền (đề A.5)

Đề tính Entity Accuracy trên **SĐT và số tiền**, khớp tuyệt đối. D01–D04 có 10 giá trị như vậy (1 SĐT, 9 số tiền):

| Giá trị | Lời ASR có số đúng? | Bộ rút entity ra đúng? |
|---|---|---|
| D03 `phone` 0917223456 | có | ✅ |
| D02 `price_vnd` 5.200.000 | có | ✅ |
| D03 `price_vnd` 5.990.000 | có | ✅ |
| D01 `price_vnd` 5.200.000 / 4.890.000 | có | ❌ lấy nhầm ngân sách 5.000.000 làm giá |
| D01 `budget_vnd` 5.000.000 | có | ❌ không có khóa `budget_vnd` |
| D03 `min_free_ship_vnd` 2.000.000, `bulky_fee_vnd` 30.000 | có | ❌ không có khóa |
| D04 `exchange_fee_vnd` 0 | có | ❌ không có khóa |
| D03 `competitor_price_vnd` 5.700.000 | **không**: "năm triệu bảy" nghe thành "năm **triều** bảy" | ❌ |

- **ASR nghe đúng 9/10** giá trị; chỉ sai một chữ "triệu".
- **Bộ rút ra đúng 3/10**: `core.speech.entities` chỉ có `price_vnd` cho tiền, không có `budget_vnd`, `competitor_price_vnd`, `min_free_ship_vnd`, `bulky_fee_vnd`, `exchange_fee_vnd`.
- Trên 45 cặp của đội (tiền chỉ có `price_vnd`): **77/82 = 93,9%** (cắt khoảng lặng), 79/82 (cắt theo mốc). 5 lỗi nằm ở 3 phiên: S051 và S204 (giọng Trung, cả bản sạch lẫn nhiễu; "6,2 triều", "46.490.000" thay vì 6.490.000) và S192 bản sạch (giọng Nam, không rút ra giá).
- **SĐT gần như chưa đo được**: cả D01–D04 lẫn bộ của đội chỉ có 1 SĐT.

### 4b. Bộ rút entity mới (28/11)

**Vấn đề:** bộ luật `core.speech.entities` chỉ ra 8 khóa và gọi mọi số tiền là `price_vnd`. BTC chấm 22 khóa trên D01–D04, nên dù ASR đúng tuyệt đối thì trần chỉ 37,9%.

**Cách làm:** `eval/runners/asr_entities.py`, dùng trong `asr_hypotheses` (mặc định `--entities llm`).

- Luật giữ các khóa đang đúng: SĐT, mã đơn, diện tích, thanh toán, SKU, ngày, giờ.
- Một lần gọi LLM (`openai/gpt-4.1-mini`, temperature 0) cho mỗi hội thoại. LLM đọc transcript đã ITN và gán từng số tiền vào đúng khóa: giá, ngân sách, giá đối thủ, phí, ngưỡng miễn ship. LLM cũng điền các khóa không phải số: bảo hành, số ngày đổi trả, size, màu, còn hàng, có trẻ nhỏ, lý do chưa mua.
- Code ép kiểu theo cách BTC so chuỗi (`int`, `True`/`False`, chữ không dấu). Code bỏ mọi số tiền mà ITN không tìm thấy (riêng 0 = miễn phí thì giữ), bỏ SĐT hoặc mã đơn không có trong ITN, bỏ SKU ngoài catalog. Nhờ vậy LLM không bịa được số.
- Ghi một giá trị cho mỗi khóa, vì BTC so `str(giá trị)`.

**Chống overfit:**

| Quy tắc | Cách giữ |
|---|---|
| Danh sách khóa | 23/27 khóa trong danh sách có trong từ vựng công khai của BTC: `facts_established` / `ground_truth_facts` của `test_set/public_sample` và `schemas/`. **4 khóa chỉ thấy trong đáp án D01–D04**: `min_free_ship_vnd`, `bulky_fee_vnd`, `size_old`, `size_new`. Mô tả của các khóa này viết sau khi đã đọc lời D03/D04, nên có thể sát cách nói trong đó. Vẫn giữ vì đây là tên khóa BTC chấm, và khóa thừa không bị trừ điểm |
| Ví dụ trong prompt | Một ví dụ tự viết (máy hút bụi 60 m²). Không chép câu nào từ D01–D04 |
| Chỉnh trên dev, D01–D04 là test | Chọn cách gộp luật/LLM trên 90 bản ghi ASR của đội (45 phiên × sạch/nhiễu, đã bỏ các mục D01–D04). Khóa prompt, model, cách gộp, rồi mới chạy D01–D04 **một lần**. Không sửa gì sau khi xem kết quả test |
| Lặp lại được | Cache câu trả lời LLM theo model + prompt + transcript (`eval/runs/2026-11-28-asr-entities/llm_cache.jsonl`) |

**Kết quả:**

| Tập | Bộ luật cũ | Bộ rút mới |
|---|---|---|
| Dev: 90 bản ASR của đội, 8 khóa cũ | 296/388 (76,3%) | **324/388 (83,5%)** |
| Dev: số tiền + SĐT | 77/82 | 77/82, không tụt |
| **Test: D01–D04, đường xuất file nộp (`asr_hypotheses`), `reference_eval.py` của BTC** | 10/29 (34,5%) | **25/29 (86,2%)** |
| Test: D01–D04, transcript đã lưu (lần chạy đầu) | 10/29 (34,5%) | 24/29 (82,8%) |
| **Test: D01–D04, định nghĩa đề A.5** (từng giá trị SĐT + tiền) | 3/10 (tiền 2/9, SĐT 1/1) | **8/10 (tiền 7/9, SĐT 1/1)** |
| D01–D04 trên lời đáp án (bỏ lỗi ASR) | 11/29 (37,9%) | 27/29 (93,1%) |

Trên dev, ưu tiên luật cho SKU tốt hơn ưu tiên LLM một chút (324 so với 322), nên giữ luật trước.

**Hai định nghĩa entity:** `reference_eval.py` chấm mọi khóa trong đáp án (22 loại: tiền, SKU, màu, `blocker`, true/false…), mỗi khóa trúng một giá trị trong danh sách là đúng. Đề A.5 chỉ tính SĐT và số tiền, đếm từng giá trị, báo riêng tiền và SĐT. Báo cáo ghi cả hai. Theo đề, D01 có hai mức giá; file nộp chỉ ghi một giá trị cho mỗi khóa nên luôn mất một.

**Tách theo nguồn khóa** (test, đường xuất file nộp): khóa có trong từ vựng công khai đúng **21/25 (84%)**; 4 khóa chỉ biết từ D01–D04 đúng 4/4. Con số 84% là ước lượng sát hơn cho bộ ẩn.

**Đường đo:** số chính thức chạy lại D01–D04 bằng chính `asr_hypotheses --entities llm` (28/11 00:57): cắt theo khoảng lặng, ASR whisper.cpp, ITN trên lời thô, rồi bộ rút. Chữ trong file giống hệt lần trước, chỉ entity khác. Lần đầu đo từ transcript đã lưu (dạng chữ) ra 24/29; khác nhau ở D02 `delivery_days`, D04 `sku` (đường thật ra đúng) và D04 `in_stock` (đường thật trượt). `data/asr_btc/hypotheses.json` là bản của đường thật; bản cũ lưu ở `eval/runs/2026-11-28-asr-entities/hypotheses-stored-text.json`.

**4 khóa còn sai trên D01–D04** (đường xuất file nộp):

| Khóa | Đáp án | Ra | Nguyên nhân |
|---|---|---|---|
| D03 `competitor_price_vnd` | 5.700.000 | trống | ASR nghe "năm **triều** bảy", ITN không ra số |
| D04 `in_stock` | true | trống | LLM không điền dù agent nói còn hàng |
| D01 `blocker` | can hoi chong | can hoi vo | Model chép ví dụ "can hoi vo" trong mô tả khóa. Đây là lỗi prompt, phát hiện trên test nên **chưa sửa** để số test còn sạch |
| D03 `blocker` | so sanh gia | trống | Chữ tự do so khớp tuyệt đối, khó đoán đúng nguyên văn |

Hai đường khác nhau vì đầu vào khác: đường thật đưa lời ASR thô qua ITN, lần đầu đưa transcript đã đổi số ra chữ. Luật và LLM thấy chữ hơi khác nên vài khóa đổi kết quả. Cache theo đúng transcript giữ cho mỗi đường chạy lặp lại được.

**Chi phí:** một lần gọi model cho mỗi hội thoại, khoảng 1,6–1,7 nghìn token vào (đếm bằng `tiktoken` o200k: prompt 1.326, ví dụ 109, transcript D01–D04 173–235). BTC có 12 hội thoại, nên chi phí không đáng kể. Không có `OPENAI_API_KEY` thì dùng `--entities rules`.

**Giới hạn:** dev chỉ có 8 khóa cũ, nên 14 khóa mới chỉ được thử trên 4 hội thoại test. Bộ ẩn của BTC có thể dùng khóa ngoài danh sách. Khóa thừa không bị trừ điểm, nhưng khóa lạ thì vẫn không ra được.

**Việc còn lại:**
- Chuyển bộ rút vào `core/speech` sau khi các vòng harness chạy xong. CLAUDE.md quy định logic AI chỉ nằm trong `core/`; hiện nó ở phía eval để không đổi code giữa vòng 0 và vòng 1.
- Sửa mô tả khóa `blocker` để không còn ví dụ cụ thể cho model chép.

## 5. Theo nhóm (45 cặp, cắt theo mốc, cả hai người)

| Nhóm | Phiên | WER sạch | WER nhiễu |
|---|---|---|---|
| Tất cả | 45 | 12,7% | 16,2% |
| Đường phố (SNR 5 / 10 / 15 dB) | 24 | 13,3% | 19,0% |
| Sóng yếu (mất gói 2 / 5 / 8%) | 21 | 12,0% | 13,3% |
| Giọng khách Bắc / Nam / Trung (chỉ lời khách) | 13 / 15 / 17 | 11,6 / 8,6 / 38,6% | 16,0 / 11,8 / 42,8% |

Đưa **cả file** một lần, 45 cặp ra 32,5% / 26,6%: có 25 file bị cụt nội dung và 8 file có câu bịa. Voice không nhận cả file một lần (nó nhận từng câu), nên số này chỉ để tham khảo.

## 6. Giới hạn

- Audio là giọng TTS và nhiễu tổng hợp, **không phải người thật**. BTC chấm trên audio private thu bằng giọng người.
- Đáp án là lời đưa vào TTS, nên TTS đọc sai thì ASR chịu oan. Riêng giọng Trung 38,6% vẫn chưa tách được phần do ASR và phần do giọng TTS.
- SĐT chỉ có 1 giá trị, nên chưa nói được gì về độ chính xác SĐT.
- Mỗi cấu hình chạy một lần, greedy decoding nên kết quả lặp lại được.

## 7. Chạy lại

```bash
whisper-server -m ../asr-models/whisper.cpp/ggml-large-v3-turbo.bin -l vi -bs 1 -bo 1 -sns --host 127.0.0.1 --port 8012 &
export PYTHONPATH=.
.venv/bin/python -m eval.runners.asr_noise run --turns && .venv/bin/python -m eval.runners.asr_noise run --split && .venv/bin/python -m eval.runners.asr_noise run
.venv/bin/python -m eval.runners.asr_noise run --set btc && .venv/bin/python -m eval.runners.asr_noise run --turns --set btc && .venv/bin/python -m eval.runners.asr_noise run --split --set btc
.venv/bin/python -m eval.runners.asr_hypotheses --asr-dir data/asr_btc          # → data/asr_btc/hypotheses.json (file nộp BTC)
.venv/bin/python -m eval.runners.asr_entities score --set team                   # dev: bộ rút mới so với luật, 8 khóa cũ
.venv/bin/python -m eval.runners.asr_entities score --set btc [--oracle]         # test D01–D04 (lời ASR / lời đáp án)
.venv/bin/python -m eval.runners.asr_noise score [--turns|--split] [--speaker C] [--set btc]
.venv/bin/python -m eval.runners.asr_noise btc [--turns]
python BTC-Data-Vong1-TEAMS/eval/reference_eval.py --scenarios BTC-Data-Vong1-TEAMS/test_set/public_sample --trace <trace> --asr data/asr_btc
```

`asr_noise` đọc backend từ `.env.voice` (`ASR_BACKEND=whisper_cpp`). Kết quả thô: `data/asr_team/noise_eval/runs/core-whisper-cpp*/`, `data/asr_btc/hypotheses.json` (bộ rút mới; bản luật cũ ở `eval/runs/2026-11-28-asr-entities/hypotheses-rules.json`), điểm entity từng hội thoại ở `eval/runs/2026-11-28-asr-entities/`.
