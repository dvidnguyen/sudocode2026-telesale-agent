# Input pipeline: audio và chat chung một đường

Khách gọi điện hay nhắn tin thì cuối cùng cũng thành một câu text, rồi đi qua cùng một hàm `normalize_text` (`core/agent/normalize.py`) trước khi tới agent. Kênh gọi điện chỉ thêm một bước phía trước: ASR PhoWhisper-small (`core/asr`). Chuẩn hóa xong mới che PII, nên SĐT đọc bằng chữ ("không chín một bảy…") cũng bị che thành `[PHONE_1]`.

Số đo (cập nhật 2026-11-18, 43 hội thoại audio PhoWhisper-small và 51 lượt chat): SKU sai 43 → 0, thanh toán COD sai 43 → 3, entity chính xác trên audio 13,95% → 73,91%, kênh chat 0 entity bị mất, mỗi lượt chuẩn hóa dưới 1,2 ms.

![Đầu vào của khách: audio và text chung một đường](input-overview.svg)

| Phần | Ở đâu | Làm gì |
|---|---|---|
| ASR | `core/asr` | Audio → text thô |
| Chuẩn hóa | `core/agent/normalize.py` → `core/normalization` → `core/speech/itn.py` | Text thô → text chuẩn: số, mã, tên viết đúng dạng |
| Che PII | `core/agent/pii.py` | SĐT, địa chỉ → token; CCCD, STK → `****1234` |
| Agent | `app.py`, `core/agent/nodes.py` | `perceive` → `retrieve` → `turn` → `tools` ⇄ `agent` → `guard` |

`core/speech/lexicon.json` là bảng cách đọc dùng chung cho hai chiều: chiều vào (ITN, sửa lỗi ASR) và chiều ra (TN trước khi đưa vào TTS). Tên nào TTS đọc được thì ITN cũng đổi ngược lại được.

## Hai kênh

**Gọi điện:** `audio → AudioPreprocessor (16 kHz mono) → PhoWhisper-small → text thô`.
- Model chọn bằng số đo thật ([../voice/asr-benchmark.md](../voice/asr-benchmark.md)): trên nhóm held-out PhoWhisper-small có WER 7,6%, entity 85,5%; faster-whisper small WER 8,8%, entity 67,5%. faster-whisper giữ làm dự phòng khi máy chỉ có CPU (nhanh hơn ~2,5 lần).
- Cắt đoạn 30 s (`ASR_CHUNK_LENGTH_S=30`): Whisper học trên đoạn tối đa 30 s, đưa cả cuộc dài vào một lần thì model lặp câu và bịa thêm ở cuối file.
- `ASR_DEVICE=auto` chọn CUDA, rồi GPU Mac (MPS), rồi CPU.
- PhoWhisper viết số bằng chữ và tên theo kiểu tiếng Việt ("e pi y năm triệu hai"), đúng dạng ITN đổi ngược được. faster-whisper viết kiểu tiếng Anh ("FPE", "Hypro-Sci"), khó đổi lại.

**Chat** (Zalo OA, Fanpage): vào thẳng `normalize_text`, không qua ASR. Lỗi kiểu khác: teencode ("ko", "bn", "đc"), không dấu, tiền viết tắt ("5tr2", "500k"). Không cần nhánh riêng: bước teencode lo viết tắt, ITN không đụng chữ số có sẵn. Cờ `input_mode` (`asr_transcript` / `chat_teencode` / `clean`) chỉ để ghi trace và đo riêng từng kênh, không rẽ nhánh xử lý.

## Một câu đi qua `normalize_text`

![Một câu đi qua normalize_text](input-sentence.svg)

| Tầng | Code | Làm gì | Không làm gì |
|---|---|---|---|
| 1. Dọn nhiễu ASR | `_clean_asr_noise` | Khử từ lặp ≥ 4 lần ("nhẫn nhẫn nhẫn…" → "nhẫn"), chuỗi chấm / chữ lẻ rác ở đuôi ("a… t. t. t.") | |
| 2. Teencode | `_teencode` | `ko` → không, `bn` → bao nhiêu, `đc` → được, `k` → không (trừ khi sát số: "5k"); giữ `DC` khi đứng trước inverter / motor / động cơ | Mã viết hoa (DC, USB, COD), chữ đơn trong mã hay size |
| 3. ITN và domain | `core.normalization.TextNormalizer`, `core.speech.itn` | Tiền, SĐT, mã đơn, ngày giờ, m², COD, tên sản phẩm (khớp âm vị theo catalog), size ("sai ba tám" → size 38) | Số đứng lẻ ("hai người", "một chút") |
| 4. Số còn sót | `_numbers` | "hai mươi tư tháng" → 24 tháng | "năm nay", "năm sau" |
| 5. Đơn vị | `_units` | m², mét vuông → m2 (router tìm "m2") | |

Sau đó `pii.redact` che SĐT, địa chỉ, CCCD, STK. Hai tính chất được giữ bằng test: chạy hai lần cho cùng kết quả (`respond_stream` chuẩn hóa trước checkpoint, `perceive` chạy lại), và pipeline lỗi thì trả lại câu gốc, không bao giờ chặn lượt khách. Dạng output: tiền `4.890.000đ`, ngày `25/10`, giờ 24h `19:00`, mã đơn `OD600001`, diện tích `20m2`; cũng là dạng `core.speech.entities` dùng để chấm ASR.

## Các quyết định

**Chỉ giữ một ITN: `core.speech.itn`.** Có ba bộ đổi chữ thành số (`normalize.py` của C2, `StructuredITN` của Thy, `core/speech/itn.py`). Trên 586 giá trị entity của 43 phiên: `core.speech.itn` lấy lại 99,8%, `StructuredITN` 53,9% (lỗi: "bốn triệu tám" → 4.008.000, SĐT đọc từng số không đổi được, "bảo hành chính hãng" → "bảo hành 09:00 hãng"). `StructuredITN` vẫn nằm trong repo cùng test của nó.

**Bỏ hoàn toàn model seq2seq (`yammdd/vietnamese-error-correction`).** Model này từng thêm dấu cho chat không dấu nhưng làm lệch nghĩa: "lát có ai gọi" → chèn từ tục, "nghe máy" → "nghe mày", "hẹn giờ tắt" → "hẹn giờ tốt", "bn kg" → "bao nhiêu không". Nó còn tốn 1,5–2,5 s mỗi lượt trên CPU, 5,6 s lần nạp đầu, ~800 MB. LLM của agent đọc chat không dấu và teencode đã tốt. Pipeline giờ chạy 100% logic xác định: `TextNormalizer(model=None)`, biến `HARNESS_NORMALIZATION_MODEL` bỏ.

**Chuẩn hóa trước, che PII sau.** `pii.redact` chỉ bắt chuỗi chữ số; che trước thì SĐT đọc bằng chữ lọt lên LLM và vào bộ nhớ. Đã đổi thứ tự ở `CallAgent.respond_stream` và `perceive`. Test: `test_perceive_masks_a_phone_said_in_words`.

**Hai tầng khớp tên sản phẩm (Hybrid).** Tầng 1 là luật chính xác, O(1) (ITN, COD, thuật ngữ catalog). Gặp biến thể ASR lạ thì tầng 2 khớp âm vị mờ: tách âm tiết (G2P), đo khoảng cách âm, căn chuỗi đa âm tiết, rồi xếp hạng theo ngữ cảnh (loại hàng 45%, ý định 25%, brand 30%). Quyết định theo mức quản trị alias:

| Cụm ASR | Thực thể | Giống âm | Mức | Quyết định |
|---|---|---|---|---|
| `sao mi` / `sau mi` | Xiaomi | 1,00 / 0,95 | `VERIFIED` | Tự sửa thành `Xiaomi` |
| `e pi ích` | AirPure X | 1,00 | `VERIFIED` | Tự sửa thành `AirPure X` |
| `em bi ích` | AirPure X | 0,88 | `CANDIDATE` | `UNCERTAIN`: gắn cờ, agent hỏi lại |
| `fps` | không xác định | thấp | `REJECTED` | Giữ nguyên |
| `hàng thật`, `bảo hành` | từ thường | < 0,40 | không | Giữ nguyên |

`HARNESS_PHONETIC_ENTITY_MATCHING=off` tắt hẳn tầng 2 (test `test_feature_flag_off_preserves_baseline`).

## Những cải tiến chính (2026-11-18)

| Vấn đề | Cách xử lý | Kết quả |
|---|---|---|
| Số tiền nói tắt: "bốn triệu tám chín mươi" bị parse thành `4.800.000đ 90` | `core/speech/itn.py` nhận cụm hàng chục / đơn vị nói tắt sau hàng trăm của triệu | → `4.890.000đ`; "năm triệu chín chín mươi" → `5.990.000đ`; "một triệu tám bốn mươi tư" → `1.844.000đ` |
| Tên sản phẩm bị ASR phiên âm lệch (`e pi e` = AirPure Y, `dô ca rô phi chín lõi` = RO Karofi 9 lõi, `giun lai hai pờ rồ` = RunLite 2 Pro, `dày trắc kinh hai pờ rồ` = HikePro…) | Đồng bộ từ điển âm vị `lexicon.json` và `domain.py` với biến thể ASR thật cho 17 dòng catalog (khớp cụm đa âm tiết dài nhất) | Lỗi SKU 19 hội thoại → 0 |
| COD nghe thành `seo đê`, `seo đen`, `co đê`, "thanh toán khi nhận hàng" | Mở rộng `_cod_words`; thêm `itn_aliases` ("trả tiền khi nhận hàng", "nhận hàng trả tiền" → thanh toán COD) | Lỗi COD 10 → 3 (3 ca còn lại khách dừng ở tư vấn, chưa chốt đơn) |
| Whisper lặp từ vô tận khi gặp khoảng lặng | `_clean_asr_noise` | `AUDIO-S036` 527 → 82 ký tự, `AUDIO-S014` 466 → 37 ký tự; WER audio giảm 16,14% (159,76% → 143,62%) |
| "quạt DC inverter" bị đổi thành "quạt được inverter" | Giữ `DC` khi đứng trước inverter / motor / động cơ | Giữ nguyên `DC` |

Ví dụ trước / sau trên mẫu thật:

| Mẫu | Raw PhoWhisper | Sau chuẩn hóa |
|---|---|---|
| `AUDIO-S002` | `hỏi con npx... báo chị bốn triệu tám chín mươi với tặng màng lọc... thanh toán xê ô đê` | `hỏi con AirPure X... báo chị 4.890.000đ với tặng màng lọc... thanh toán COD` |
| `AUDIO-S015` | `máy lọc nước roca rô phi chỉ lõi bên em giá sao` | `máy lọc nước RO Karofi 9 lõi bên em giá sao` (`SKU-WF-RO9`) |
| `AUDIO-S036` | `...hao nguyên cái nhẫn nhẫn nhẫn nhẫn... tổng một triệu tám bốn mươi tư` | `nhẫn... tổng 1.844.000đ` |
| `AUDIO-S131` | `quạt đứng dc invester panatso nức ép bốn trăm linh chín... mã đơn ồ đê sáu trăm ngàn không trăm mười sáu` | `quạt đứng DC invester Panasonic F-409... mã đơn OD600016` |

## Số đo

| Kênh | Dữ liệu | Trước | Sau |
|---|---|---|---|
| ASR PhoWhisper-small | 43 phiên, 265 entity | 52,8% (bản `main`) | 85,7% (2026-11-12); entity audio 73,91% (2026-11-18, bộ chấm khác) |
| ASR faster-whisper small | như trên | 72,8% | 74,3% |
| ASR `SAMPLE-06` | "năm triệu rưỡi", "cê ô đê", "xiao mi bốn pờ rô" | 5.000.000 (sai), thiếu COD, thiếu SKU | 5.500.000, COD, `SKU-XM-4P` |
| Chat | 785 lượt test_v1 + dev | — | 0 entity bị mất, 0,3 ms / lượt |
| Chat | 51 lượt Zalo / Fanpage | WER 3,21% | WER 0,00%, entity 100% |
| PII | SĐT đọc bằng chữ | lọt qua | bị che |

Chi tiết: `data/asr_team/runs/normalize_check.json`, [../voice/asr-benchmark.md](../voice/asr-benchmark.md).

## Chạy và cấu hình

| Biến | Mặc định | Ý nghĩa |
|---|---|---|
| `ASR_BACKEND` | `faster_whisper` | `phowhisper` để dùng model đã chọn |
| `ASR_MODEL_NAME` | `small` | `small` → `vinai/PhoWhisper-small`, hoặc đường dẫn local |
| `ASR_DEVICE` | `cpu` | `auto` để dùng GPU khi có |
| `ASR_CHUNK_LENGTH_S` | `30` | 0 = không cắt đoạn |
| `HARNESS_PHONETIC_ENTITY_MATCHING` | bật | `off` tắt tầng khớp âm vị |

Mặc định của `ASR_BACKEND` và `ASR_DEVICE` vẫn là của Thy; muốn chạy theo khuyến nghị: `ASR_BACKEND=phowhisper ASR_DEVICE=auto`.

```bash
# kiểm hai kênh qua normalize_text, so với bản trên main
PYTHONPATH=. python -m eval.runners.normalize_check --asr-configs core-fasterwhisper-small core-phowhisper-small-v2
# so model ASR
PYTHONPATH=. python -m eval.runners.run_asr --config core-phowhisper-small-v2 --subset all
# unit test chuẩn hóa và ITN
pytest core/agent/tests/test_normalize.py core/speech/tests/test_itn.py -v
```

Test khác: `core/speech/tests`, `core/normalization/tests`, `core/asr/tests`. `conftest.py` ở gốc đã tắt model seq2seq khi chạy test.

## Chỗ đã sửa trong code của Thy (PR #29)

Code gốc ở nhánh `feat/ASR-text-normalization`; ghi chú đầy đủ ở đầu [../../eval/reports/2026-11-11/asr-normalization-report-2026-11-11.md](../../eval/reports/2026-11-11/asr-normalization-report-2026-11-11.md).

| Sửa gì | File | Lý do |
|---|---|---|
| Bước ITN gọi `core.speech.itn` thay `StructuredITN` | `core/normalization/normalizer.py` (`speech_itn(current)`) | 99,8% so với 53,9% entity |
| Kiểm literal nhận đủ `4.890.000đ`, `35m²` | `core/normalization/validators.py`, regex che trong `normalizer.py` | `4.890.000đ` từng bị cắt còn "4.890" |
| Bộ sửa domain giữ nguyên mã viết hoa | `core/normalization/domain.py` (`sp`, `ib`, `dc`) | "quạt DC inverter" bị đổi thành "quạt được inverter" |
| PhoWhisper cắt đoạn 30 s và dùng GPU khi có | `core/asr/config.py`, `core/asr/transcriber.py` (`chunk_length_s`, `_torch_device`) | Cả file một lần thì model lặp và bịa câu: WER 12,5% → 7,6% |
| faster-whisper chạy được với `av` ≥ 15 | `core/asr/transcriber.py` (`_read_pcm16`) | `av.open(metadata_errors=…)` bị bỏ trong `av` 15+; Python 3.14 chỉ có wheel `av` 15+ |

## Còn mở

- **Chạy cả agent end-to-end** (`run_eval`) trên bộ test với text ASR: mới đo tới mức chuẩn hóa và entity, chưa đo agent trả lời đúng hơn bao nhiêu. Bước tiếp theo là nối với mô phỏng hội thoại nhiều lượt và đo độ trễ toàn trình.
- **Tên sản phẩm là điểm nghẽn** (ASR bắt được 47–48% trong đo 2026-11-12): tầng khớp âm vị đã nâng SKU lên 100% trên bộ 43 phiên, cần kiểm trên audio mới.
- **Tốc độ ASR:** PhoWhisper qua `core.asr` chạy 28 s / phút audio, script chạy trực tiếp trên GPU chỉ 8 s. Có thể batch các đoạn hoặc bỏ timestamp. Chưa kiểm adapter có chạy trên MPS thật không.
- **Mặc định `ASR_BACKEND` / `ASR_DEVICE`:** nên đổi sang `phowhisper` / `auto` sau khi Thy đồng ý.
- **Audio BTC D01–D04** chưa có trong repo, nên chưa đo trên audio thật có nhiễu.

Mã liên quan: `core/agent/normalize.py` (điểm vào), `core/speech/itn.py`, `core/speech/lexicon.json`, `core/normalization/domain.py`, `core/normalization/normalizer.py`. Sơ đồ: `python docs/architecture/input/diagrams.py docs/architecture/input`.
