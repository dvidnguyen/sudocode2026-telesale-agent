# Luồng xử lý đầu vào: audio (ASR) và text (chat) chung một đường

> Trạng thái: đã chạy trên nhánh `feat/ASR-text-normalization-merge` (PR #29) · Cập nhật: 2026-11-12
> Tài liệu cho cả team.
> - Phần 1: toàn cảnh.
> - Phần 2–3: từng kênh.
> - Phần 4: một câu đi qua từng bước.
> - Phần 5: các quyết định và lý do.
> - Phần 6: những chỗ đã sửa trong code của Thy.
> - Phần 7: cách chạy và cách đổi cấu hình.
> - Phần 8: số đo.
> - Phần 9: còn mở.

**Đọc nhanh trong một phút**
- Khách **gọi điện** hay **nhắn tin** thì cuối cùng cũng thành **một câu text**, rồi đi qua **cùng một hàm** `normalize_text` (`core/loop/normalize.py`) trước khi tới agent. Không có 2 pipeline riêng.
- Kênh gọi điện thêm một bước phía trước: **ASR PhoWhisper-small** (`core/asr`), cắt đoạn 30 s, dùng GPU khi có.
- `normalize_text` chạy 4 bước: teencode → chữ thành số, mã, tên (ITN) và sửa domain → số còn sót → đơn vị. Mỗi bước chỉ đụng vào phần nó lo, nên chạy đúng cho cả text ASR (có dấu, số viết bằng chữ) lẫn text chat (teencode, không dấu, "5tr2").
- **Chuẩn hóa xong mới che PII.** Nhờ vậy SĐT đọc bằng chữ ("không chín một bảy…") được đổi thành chữ số rồi bị che thành `[PHONE_1]`. Trước đây nó lọt qua.
- Đo trên dữ liệu thật:
  - kênh ASR lấy được **85,7%** entity (bản trên `main` chỉ 52,8%);
  - kênh chat có **0 entity bị mất** trên 785 lượt khách của bộ test;
  - mỗi lượt mất khoảng 0,3 ms.

---

## 1. Toàn cảnh

![Đầu vào của khách: audio và text chung một đường](input/input-overview.svg)

Sinh lại: `python docs/architecture/input/diagrams.py docs/architecture/input` (cùng bộ vẽ `svgkit.py` với `pipeline/`, `rag/`, `identity/`).

Có 4 phần, mỗi phần một chỗ trong code:

| Phần | Ở đâu | Làm gì |
|---|---|---|
| ASR | `core/asr` (của Thy) | audio → text thô |
| Chuẩn hóa | `core/loop/normalize.py` → `core/normalization` (Thy) → `core/speech/itn.py` | text thô → text chuẩn: số, mã, tên viết đúng dạng |
| Che PII | `core/loop/pii.py` | SĐT, địa chỉ → token; CCCD, STK → `****1234` |
| Agent | `app.py`, `core/loop/nodes.py` | `perceive` → `retrieve` → `turn` → `tools` ⇄ `agent` → `guard` |

`core/speech/lexicon.json` là **bảng cách đọc dùng chung cho 2 chiều**: chiều vào (ITN, sửa lỗi ASR) và chiều ra (TN trước khi đưa vào TTS). Tên nào TTS đọc được thì ITN cũng đổi ngược lại được.

## 2. Kênh gọi điện: ASR

```
audio (wav/mp3/…) → AudioPreprocessor (16 kHz mono) → PhoWhisper-small → text thô
```

- **Model:** PhoWhisper-small (VinAI), chọn bằng số đo thật (`docs/architecture/asr-benchmark.md`). Trên nhóm held-out: WER 7,6%, entity 85,5%. faster-whisper small chỉ được WER 8,8%, entity 67,5%. faster-whisper giữ làm **phương án dự phòng** khi máy chỉ có CPU, vì nó nhanh hơn khoảng 2,5 lần.
- **Cắt đoạn 30 s** (`ASR_CHUNK_LENGTH_S=30`): Whisper được huấn luyện trên đoạn tối đa 30 s. Đưa cả cuộc gọi dài vào một lần thì model **lặp câu và bịa thêm câu** ở cuối file.
- **Thiết bị** `ASR_DEVICE=auto`: có CUDA thì dùng CUDA, rồi tới GPU Mac (MPS), cuối cùng là CPU.
- **Text ASR trông thế nào:** PhoWhisper viết số bằng chữ và tên theo kiểu tiếng Việt ("e pi y năm triệu hai"). Đúng dạng mà bước ITN đổi ngược được. faster-whisper thì viết kiểu tiếng Anh ("FPE", "Hypro-Sci"), ITN khó đổi lại.

## 3. Kênh chat: text

Tin nhắn Zalo / Fanpage vào thẳng `normalize_text`, không qua ASR. Kiểu lỗi khác hẳn ASR: teencode ("ko", "bn", "đc"), không dấu ("co ship cod k"), tiền viết tắt ("5tr2", "500k"), số đã là chữ số.

Không cần nhánh riêng cho chat:
- bước teencode lo phần viết tắt;
- ITN **không đụng** chữ số có sẵn;
- tiền viết tắt như "5tr2" được nhận ra lúc lấy entity.

Cờ `input_mode` (`asr_transcript` / `chat_teencode` / `clean`) chỉ dùng để **ghi trace và đo riêng từng kênh**, không dùng để rẽ nhánh xử lý.

## 4. Một câu đi qua `normalize_text`

![Một câu đi qua normalize_text](input/input-sentence.svg)

Hai cột trong sơ đồ là **kết quả chạy thật**, không phải ví dụ tự viết.

| Bước | Code | Làm gì | Không làm gì |
|---|---|---|---|
| ① Teencode | `_teencode` (luật của C2) | `ko` → không, `bn` → bao nhiêu, `đc` → được, `k` → không (trừ khi đứng sát số: "5k") | mã viết hoa (DC, USB, COD), chữ đơn trong mã hay size |
| ② Pipeline | `core.normalization.TextNormalizer` | dọn Unicode; **ITN `core.speech`**: tiền, SĐT, mã đơn, ngày giờ, m², COD, tên sản phẩm; sửa domain: màu, size, `sp` → sản phẩm; kiểm literal | số đứng lẻ ("hai người", "một chút"); model seq2seq (tắt, xem 5.2) |
| ③ Số còn sót | `_numbers` (C2) | "hai mươi tư tháng" → 24 tháng | "năm nay", "năm sau" |
| ④ Đơn vị | `_units` (C2) | m², mét vuông → m2 (router đang tìm "m2") | |

Sau 4 bước, `pii.redact` thay SĐT bằng `[PHONE_n]`, địa chỉ bằng `[ADDRESS_n]`, CCCD và STK bằng `****1234`.

**Hai tính chất được giữ bằng test:**
- **Chạy 2 lần cho cùng kết quả.** `respond_stream` chuẩn hóa trước khi ghi checkpoint, rồi `perceive` chạy lại một lần nữa.
- **Lỗi thì trả lại câu gốc.** Pipeline lỗi hoặc cần xem lại thì giữ câu chưa chuẩn hóa, không bao giờ chặn lượt khách.

## 5. Các quyết định và lý do

### 5.1 Chỉ giữ một ITN: `core.speech.itn`
Có 3 bộ đổi chữ thành số:
- `core/loop/normalize.py` của C2;
- `StructuredITN` của Thy;
- `core/speech/itn.py`.

Đo trên cùng 586 giá trị entity của bộ 43 phiên: `core.speech.itn` lấy lại **99,8%**, `StructuredITN` **53,9%**.

Lỗi cụ thể của `StructuredITN`:
- "bốn triệu tám" → 4.008.000;
- SĐT đọc từng số không được đổi;
- mã "ô đê…" bị vỡ;
- "bảo hành chính hãng" → "bảo hành 09:00 hãng".

Vì thế bước ② gọi `core.speech.itn`. `StructuredITN` vẫn giữ trong repo, cùng test của nó. Phần đổi số của C2 vẫn chạy ở bước ③, nhưng chỉ lo những số mà `core.speech` để nguyên.

### 5.2 Model seq2seq (yammdd) mặc định tắt
Model này thêm dấu cho chat không dấu. Bật thử trên 22 lượt chat không dấu của bộ test, nó **viết sai nghiêm trọng**:
- "lát có ai gọi" → chèn từ tục;
- "nghe máy" → "nghe mày";
- "hẹn giờ tắt" → "hẹn giờ tốt";
- "bn kg" → "bao nhiêu không".

Bước kiểm literal chỉ bảo vệ số và mã, không bảo vệ chữ. Lần nạp đầu còn mất 5,6 s. Trong khi đó LLM của agent đọc chat không dấu đủ tốt.

Cách bật lại: `HARNESS_NORMALIZATION_MODEL=on`. Kết quả khi bật lưu ở `data/asr_team/runs/normalize_check_model_on.json`.

Model cũng **chỉ được chạy khi text thật sự thiếu dấu**: tỷ lệ từ có dấu < 0,2, hoặc có từ teencode và < 0,45. Trước đây chỉ cần có "nha", "shop" hay "e" là model chạy, nên 197/485 lượt text ASR có dấu bị kích hoạt. Giờ là 0.

### 5.3 Chuẩn hóa trước, che PII sau
`pii.redact` chỉ bắt chuỗi chữ số. Nếu che trước rồi mới chuẩn hóa, SĐT đọc bằng chữ sẽ lọt lên LLM và vào bộ nhớ. Đã đổi thứ tự ở cả `CallAgent.respond_stream` (`app.py`) lẫn `perceive` (`core/loop/nodes.py`). Có test: `test_perceive_masks_a_phone_said_in_words`.

### 5.4 Dạng output
- Tiền viết thành `4.890.000đ`. Trước đây là "4 triệu 890 nghìn"; `guard.amounts` đọc được cả hai dạng.
- Ngày viết thành `25/10`; giờ theo 24h `19:00`; mã đơn `OD600001`; diện tích `20m2`.

Đây cũng là dạng mà `core.speech.entities` dùng để chấm ASR, nên số đo của ASR và hành vi của harness khớp nhau.

## 6. Những chỗ đã sửa trong code của Thy

Code gốc nằm trên nhánh `feat/ASR-text-normalization`. Mọi thay đổi nằm trong PR #29 và đã được ghi chú đầu `docs/ASR-NORMALIZATION-INPUT-PROCESSING-REPORT.md`.

| # | Sửa gì | File · chỗ | Commit | Lý do |
|---|---|---|---|---|
| 1 | **Bước ② gọi `core.speech.itn`** thay cho `StructuredITN` | `core/normalization/normalizer.py` dòng 137 (`speech_itn(current)`) | `b3d6878` | 99,8% so với 53,9% entity; `StructuredITN` đổi "chính hãng" thành 09:00 |
| 1b | Model chỉ chạy khi thiếu dấu | `normalizer.py`: `accented_ratio` (dòng 54), `_should_run_model` (dòng 255) | `b3d6878` | 197/485 lượt ASR có dấu từng bị kích hoạt |
| 1c | Kiểm literal nhận đủ `4.890.000đ`, `35m²` | `core/normalization/validators.py` dòng 45; regex che ở `normalizer.py` dòng 42 | `b3d6878` | `4.890.000đ` bị cắt còn "4.890", `35m²` bị bỏ sót |
| 2 | **Bộ sửa domain giữ nguyên mã viết hoa** | `core/normalization/domain.py` dòng 168 (`sp`), 180 (`ib`), 186 (`dc`) | `ddedd7d` | "quạt DC inverter" bị đổi thành "quạt được inverter" |
| 3 | **Adapter PhoWhisper cắt đoạn 30 s và dùng GPU khi có** | `core/asr/config.py` dòng 42, 75 (`chunk_length_s`, `ASR_CHUNK_LENGTH_S`); `core/asr/transcriber.py` dòng 119 (truyền chunk), dòng 223 (`_torch_device`) | `d77d379` | cả file một lần thì model lặp và bịa câu: WER 12,5 → 7,6% |
| 3b | faster-whisper chạy được với `av` ≥ 15 | `core/asr/transcriber.py` dòng 39–42, `_read_pcm16` dòng 233 | `bf3fc98` | `av.open(metadata_errors=…)` bị bỏ trong `av` 15+, mà Python 3.14 chỉ có wheel cho `av` 15+ |

Test của Thy phải sửa theo:
- `test_hybrid_voice_itn_pipeline`: số đếm giữ nguyên chữ, nên chờ "mua hai sản phẩm";
- `test_critical_literal_changes_preserve_original_and_require_review`: đổi sang câu không dấu để bước model vẫn chạy.

Lint: 16 lỗi import và biến thừa trong code của Thy đã sửa ở `4b894c4`.

## 7. Chạy và cấu hình

| Biến | Mặc định | Ý nghĩa |
|---|---|---|
| `ASR_BACKEND` | `faster_whisper` | `phowhisper` để dùng model đã chọn |
| `ASR_MODEL_NAME` | `small` | `small` → `vinai/PhoWhisper-small`, hoặc đường dẫn local |
| `ASR_DEVICE` | `cpu` | `auto` để dùng GPU khi có |
| `ASR_CHUNK_LENGTH_S` | `30` | 0 = không cắt đoạn |
| `HARNESS_NORMALIZATION_MODEL` | `off` | `on` để bật model seq2seq (khoảng 800 MB) |

Mặc định của `ASR_BACKEND` và `ASR_DEVICE` vẫn là của Thy, chưa đổi. Muốn chạy đúng như khuyến nghị: `ASR_BACKEND=phowhisper ASR_DEVICE=auto`.

```bash
# kiểm 2 kênh qua normalize_text, so với bản trên main
PYTHONPATH=.:BTC-Data-Vong1-TEAMS python -m eval.runners.normalize_check \
  --asr-configs core-fasterwhisper-small core-phowhisper-small-v2
# so model ASR (xem asr-benchmark.md mục 5)
PYTHONPATH=.:BTC-Data-Vong1-TEAMS python -m eval.runners.run_asr --config core-phowhisper-small-v2 --subset all
```

Test: `core/loop/tests/test_normalize.py`, `core/speech/tests`, `core/normalization/tests`, `core/asr/tests`. `conftest.py` ở thư mục gốc tắt model seq2seq khi chạy test.

## 8. Số đo

| Kênh | Dữ liệu | Bản trên `main` | Bản này |
|---|---|---|---|
| ASR (PhoWhisper-small) | 43 phiên, 265 giá trị entity | 52,8% | **85,7%** |
| ASR (faster-whisper small) | như trên | 72,8% | **74,3%** |
| ASR, SAMPLE-06 của BTC | "năm triệu rưỡi", "cê ô đê", "xiao mi bốn pờ rô" | 5.000.000 (sai), không có COD, không có SKU | **5.500.000, COD, SKU-XM-4P** |
| Chat | 785 lượt của test_v1 + dev | — | **0 entity bị mất**, 4 lượt khác bản cũ, 0,3 ms / lượt |
| PII | SĐT đọc bằng chữ | lọt qua | **bị che** |

Chi tiết: `data/asr_team/runs/normalize_check.json`, `docs/architecture/asr-benchmark.md`.

## 9. Còn mở

- **Chạy cả agent end-to-end** (`run_eval`) trên bộ test với text ASR. Cách đo ở trên mới dừng ở mức chuẩn hóa và entity, chưa đo agent trả lời đúng hơn bao nhiêu.
- **Tên sản phẩm là điểm nghẽn** (ASR bắt được 47–48%): cần sửa lỗi ASR bằng từ điển, so khớp gần đúng trên `lexicon.json` (mục M2).
- **Tốc độ ASR:** PhoWhisper qua `core.asr` đang chạy 28 s / phút audio, còn script chạy trực tiếp trên GPU chỉ 8 s. Có thể batch các đoạn, hoặc bỏ timestamp khi không cần. Chưa kiểm adapter có thật sự chạy trên MPS hay không.
- **Mặc định `ASR_BACKEND` / `ASR_DEVICE`:** nên đổi sang `phowhisper` / `auto` sau khi Thy đồng ý.
- **Audio BTC D01–D04** chưa có trong repo, nên chưa đo trên audio thật có nhiễu.
