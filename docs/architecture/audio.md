# Audio: từ file kịch bản đến file WAV và bộ test ASR

> Trạng thái: 202 phiên Bắc + Nam + Trung đã có audio và đáp án (182,2 phút, đạt mức M2 ≥ 3 giờ), TTS VieNeu-TTS v3 Turbo, trên HF revision `dd82195` · Cập nhật: 2026-11-16
> Tài liệu cho cả team.
> - Phần 1: làm cái này để làm gì.
> - Phần 2: đi theo một lượt thoại thật từ đầu đến cuối.
> - Phần 3–6: từng bước, kèm lý do chọn cách làm.
> - Phần 7: bộ test ASR.
> - Phần 8–10: cách chạy, số đo và chỗ cần sửa.

**Đọc nhanh trong một phút**
- Đề C.1 cần **≥ 40 cuộc gọi có audio, ≥ 1 giờ, ≥ 2 miền** để đo ASR (WER, CER, Entity). Team chưa có ghi âm thật, nên dùng **TTS đóng vai cả nhân viên lẫn khách**, đọc lại các phiên hotline trong `data/dev`.
- Không đưa thẳng `text` vào TTS được: trong đó có `5.200.000đ`, `OD600001`, `AirPure Y`, `anh/chị`. TTS sẽ đọc sai, và đáp án ASR cũng sai theo. Mỗi lượt phải có thêm một bản **lời nói** (`spoken_text`).
- Chia việc như sau:
  - **Code** đọc mọi số, mã và tên. Đây là những phần phải đúng tuyệt đối.
  - **LLM** chỉ chuyển văn viết thành văn nói.
  - **Code kiểm lại LLM.** Sai thì cho LLM viết lại một lần, vẫn sai thì dùng bản do code tạo.
- TTS là **VieNeu-TTS v3 Turbo** chạy local trên CPU, 7 giọng mẫu (team nghe và chọn) chia theo 3 miền. `spoken_text` cũng chính là **đáp án** để chấm ASR. File `data/asr_team/ground_truth.json` có cùng format với `asr/ground_truth.json` của BTC, chấm bằng chính hàm `wer_cer` của BTC.

---

## 1. Hai luồng dễ nhầm

Khi hệ thống chạy thật (cuộc gọi live), âm thanh đi theo chiều **ASR → chuẩn hóa → agent → chuẩn hóa → TTS**:

```
Khách nói ──► ASR ──► ITN: chữ → số ──► Agent ──► TN: số → chữ ──► TTS ──► Khách nghe
              "bốn triệu tám"  → 4.800.000      "5.200.000đ" → "năm triệu hai trăm ngàn"
```

Tài liệu này nói về **luồng ngược lại**, dùng để **tạo dữ liệu test**. Ta có transcript chữ, chưa có tiếng, nên dùng TTS tạo ra tiếng rồi mới đưa cho ASR nghe:

```
text trong data/dev ──► TN (code) ──► LLM văn nói ──► kiểm (code) ──► spoken_text ──► TTS ──► WAV
                                                                           │
                                                                           └──► ground_truth.json (đáp án ASR)
```

Bước TN ở đây là **cùng một module** `core/speech/` mà voice agent sẽ dùng trước TTS khi chạy thật. Lỗi gặp khi làm dataset được đưa vào code TN hoặc bảng cách đọc, nên voice agent cũng được hưởng luôn.

## 2. Đi theo một lượt thoại

Lượt T004 của **S004** (khách Nam, agent đọc lại đơn). Câu gốc trong `data/dev/S001-S020/S004.json`:

> Dạ anh Tuấn, em đọc lại đơn giúp anh: **AirPure Y**, **1** máy, giá **5.200.000đ**, giao **45** Nguyễn Trãi, phường **7**, quận **5**, **TP.HCM**, thanh toán **COD** ạ. Anh nghe đúng rồi thì nhắn em chốt đơn nhé.

**Bước 0. Chọn giọng.** Lượt của agent dùng giọng `Xuân Vĩnh` (Bắc), nên lượt này đọc số và viết theo miền Bắc, dù khách là người miền Nam.

**Bước 1. Code đọc số, mã, tên** (`core/speech/tn.py`):

> … đơn giúp anh: **e pia y**, **một** máy, giá **năm triệu hai trăm nghìn**, giao **bốn mươi lăm** Nguyễn Trãi, phường **bảy**, quận **năm**, **thành phố Hồ Chí Minh**, thanh toán **cê ô đê** ạ. …

Đến đây câu đã không còn chữ số nào. Mỗi chỗ được thay đều có ghi lại giá trị gốc: tiền 5200000, sku SKU-AP-Y, payment COD.

**Bước 2. LLM chuyển thành văn nói.** Câu này đã tự nhiên nên LLM giữ nguyên.

**Bước 3. Code kiểm.** Câu vẫn còn đủ "năm triệu hai trăm nghìn", "e pia y", "cê ô đê"; không còn chữ số, không có từ miền Nam ("ngàn"), không mất từ nội dung. Câu được chấp nhận và lưu vào `spoken_text`.

**Bước 4. TTS.** `Xuân Vĩnh` đọc câu này, nằm ở đoạn 21,66 s → 35,10 s của `S004.wav`.

**Bước 5. Đáp án ASR.** Trong `ground_truth.json`, lượt này có text viết thường ("dạ anh tuấn, em đọc lại đơn giúp anh: e pia y, một máy, giá năm triệu hai trăm nghìn, …") và `entities: {sku: SKU-AP-Y, price_vnd: 5200000, payment: COD}`.

## 3. Bước 1: code đọc số và tên (`core/speech/`)

| Loại | Câu gốc | Đọc ra |
|---|---|---|
| Tiền | `5.200.000đ` | Bắc "năm triệu hai trăm **nghìn**", Nam "… **ngàn**" |
| Tiền kiểu nói | `4tr8`, `500k`, `9 triệu` | "bốn triệu tám", "năm trăm ngàn", "chín triệu" |
| SĐT | `0929486628` | từng số: "không chín hai chín bốn tám sáu sáu hai tám" |
| Mã đơn | `OD600001` | kiểu BTC: "ô đê sáu trăm ngàn không trăm lẻ một" |
| Ngày | `20/10/2026` | "hai mươi tháng mười năm hai ngàn không trăm hai mươi sáu" |
| Giờ | `19:30`, `7h`, `10 giờ`, `9-11h` | "mười chín giờ ba mươi", "bảy giờ", "mười giờ", "chín đến mười một giờ" |
| Đơn vị | `55m²`, `4.5L`, `98,5%` | "năm mươi lăm mét vuông", "bốn phẩy năm lít", "chín mươi tám phẩy năm phần trăm" |
| Khoảng | `1–2 ngày`, `đổi 1-1` | "một đến hai ngày", "một đổi một" |
| Dấu `/` | `590.000đ/cái`, `4L/6.2L` | "… mỗi cái", "bốn lít hoặc sáu phẩy hai lít" (bước `unslash` trong `spoken.py`, chạy trước TN) |
| Tên, viết tắt | `AirPure Y`, `Joie Pact`, `COD`, `TP.HCM` | tra `lexicon.json`: "e pia y", "giôi pắc", "cê ô đê", "thành phố Hồ Chí Minh" |
| Mã khác | `AIR-2ND-50`, `GHN1234567` | đánh vần chữ cái + đọc số |

**Vì sao số do code đọc, không giao cho LLM.** LLM không chuyên tiếng Việt, và cách đọc số tiếng Việt có nhiều chỗ đặc thù rất dễ sai: "hai mươi **mốt**" chứ không phải "hai mươi một", "mười **lăm**", "hai mươi **tư**", "một trăm **linh**/**lẻ** năm", "một nghìn **không trăm** linh năm". Sai một chữ trong số tiền hay SĐT là entity hỏng. Code đọc thì lần nào cũng đúng và có test (`core/speech/tests/test_tn.py`).

**Vì sao miền chỉ khác ở mức nhẹ.** Bắc/Nam chỉ khác 2 cặp từ khi đọc số: **nghìn/ngàn** và **linh/lẻ**. Miền Trung đọc số như miền Nam (giả định của team, chưa kiểm chứng bằng nguồn), từ đệm chỉ dùng từ phổ thông (dạ, nghe, nha, ừ, à), không thêm "rứa", "hỉ". Ground truth của BTC (ví dụ D02, cả hai bên giọng Nam) cũng chỉ viết chữ chuẩn, không viết theo phát âm. Viết kiểu "hông", "dzậy" vừa làm TTS đọc lạ, vừa làm đáp án lệch với cách ASR viết ra.

**Bảng cách đọc `lexicon.json`.** Tên hãng và model được viết theo kiểu BTC ("e pia x", "ka rô phi", "run lai"). Các từ mượn quen thuộc (ok, size, ship, shop, hotline, freeship…) giữ nguyên chữ Latin. Cách đọc tên do team tự đặt, **cần nghe lại**, nhất là "phát" (Fatz), "xao mi", "giôi pắc".

## 4. Bước 2: LLM chuyển thành văn nói (`simulator/audio/spoken.py`)

Mỗi phiên gọi LLM **một lần** cho tất cả các lượt, để tên và cách xưng hô nhất quán trong cả cuộc. Với mỗi lượt, LLM nhận câu đã qua bước 1, miền của lượt, và danh sách **cụm phải giữ nguyên văn**.

| LLM được làm | LLM không được làm |
|---|---|
| "anh/chị" → chọn một; "phường/quận" → "phường, quận" | đổi ý, thêm hay bớt thông tin |
| ngoặc đơn, dấu hai chấm → câu nói tự nhiên | viết lại cụm số, mã, tên đã đọc sẵn |
| teencode → viết đủ (ko → không, bn → bao nhiêu) | tự thêm "hông", "dzậy", "bển" |
| đổi từ đệm theo miền: lượt Nam "nhé" → "nha" | bỏ "ạ" (từ lễ phép của cả hai miền) |
| thêm tối đa 1 từ đệm ("dạ", "à", "ừm") | đổi xưng hô, thêm người mới |

**Model:** bộ hiện tại (66 phiên, 2026-11-15) làm bằng `gpt-5.4-mini`, chạy với `--provider openai --model gpt-5.4-mini`. Không gửi `temperature` (một số model OpenAI chỉ nhận giá trị mặc định). Có thể dùng DeepSeek (`--provider deepseek`) nếu tài khoản còn tiền.

## 5. Bước 3: kiểm và ghi lỗi

`check_turn` loại một lượt khi gặp:
- còn chữ số, còn JSON, còn ký hiệu `/ ( ) & %`…
- mất một **cụm phải giữ**;
- từ sai miền (lượt Nam có "nghìn", lượt Bắc có "ngàn");
- viết theo phát âm mà câu gốc không có;
- thêm người xưng hô mới;
- **so từng từ** với câu ở bước 1: mất từ nội dung, mất "ạ", hoặc thêm từ ngoài danh sách từ đệm và từ nối;
- độ dài chênh quá nhiều.

Lượt bị loại được **gửi lại LLM một lần kèm lỗi**. Nếu vẫn sai thì dùng câu ở bước 1 (đúng chữ, chỉ kém tự nhiên) với `spoken_status: fallback_tn`. Mọi lần bị loại đều ghi vào `data/asr_team/spoken_errors.jsonl`: lượt nào, sai gì, LLM viết ra sao.

**Lỗi thật đã bắt được khi chạy thử:**

| Lỗi | Ví dụ | Đã sửa ở đâu |
|---|---|---|
| Mất từ, đổi nghĩa câu hỏi | "Combi **mắc** quá… rẻ hơn **hông** em?" → "com bi quá… rẻ hơn **nha** em?" | thêm bước so từng từ; prompt ghi rõ "hông" có sẵn trong câu gốc thì giữ |
| Bỏ "ạ" ở lượt giọng Nam | "em ghi nhận rồi **ạ**." → "… rồi." | prompt: "ạ" không phải từ miền Bắc; code: mất "ạ" là bị loại |
| Giá theo đơn vị bị loại | "590.000đ/cái": LLM nói "mỗi cái" bị coi là thêm từ, bản dự phòng còn "/" (9 lượt, 6 phiên) | `unslash` đổi "/" thành "mỗi" / "hoặc" trước TN |

Cách xử lý chung khi gặp lỗi: **sửa mô tả trong prompt trước, luật code chỉ là lưới an toàn**. Lỗi nào lặp lại ≥ 2 lần thì đưa thành luật trong `core/speech` hoặc thêm vào `lexicon.json`.

Có 2 loại lượt **không được đọc**, ghi `spoken_status: skipped`:
- lượt agent có `text` rỗng vì chỉ gọi tool (bộ hiện tại: S082-T006, S121-T006, S133-T008, S142-T008);
- lượt agent bị lọt nguyên JSON tool_call vào `text` (lỗi của simulator; từ 2026-11-15 `produce` chặn, bộ hiện tại không còn).

## 6. Giọng và miền (`simulator/audio/voices.py`)

| Vai | Miền | Giọng VieNeu |
|---|---|---|
| Agent (mọi phiên) | Bắc | Xuân Vĩnh |
| Khách nữ / nam | Bắc | Đoan Trang / Thanh Bình |
| Khách nữ / nam | Nam | Mỹ Duyên / Adam |
| Khách nữ / nam | Trung | Ngọc Trân / Quang Sơn |

- Team nghe mẫu cả 25 giọng có sẵn của VieNeu-TTS v3 Turbo và chọn ngày 2026-11-15, bỏ các giọng nghe "bot". Nhãn miền theo tên giọng trong `list_preset_voices()` và tai nghe của team.
- **Miền được chọn theo giọng sẽ đọc lượt đó, không theo phiên.** Agent luôn viết kiểu Bắc kể cả trong phiên của khách Nam hay Trung, vì đáp án phải khớp với tiếng thật sự phát ra.
- Giới tính lấy theo xưng hô trong journey sheet (chị/cô → nữ, anh/chú → nam). Mỗi khách giữ **cùng một giọng qua mọi phiên** (chọn theo `customer_id`), giống người thật gọi lại.
- Trước đây (ZeroTTS) miền Trung không có giọng nên 37 phiên bị bỏ; với VieNeu miền Trung có audio.
- Phiên của journey bị loại khỏi bộ test (`split.json` `excluded`: J004, J012, J013, J019, J023, J032, J036, J048) không đưa vào bộ ASR: 14 phiên, trong đó S023 là phiên team nghe thấy agent lặp. 80 → 66 phiên.
- License: model và giọng mẫu VieNeu-TTS v3 Turbo theo Apache-2.0; model card ghi audio tạo từ giọng mẫu được dùng cả cho mục đích thương mại, giữ ghi chú license và ghi nguồn (đã ghi trong dataset card).

## 7. Bộ test ASR (`simulator/audio/ground_truth.py`)

Bộ của team nằm ở `data/asr_team/`, layout giống thư mục `asr/` của BTC:

```
data/asr_team/
  ground_truth.json          đáp án: dialogues[] cùng format BTC
  audio/<id>.wav             audio 48 kHz (không đưa vào git)
  audio/<id>.segments.json   ai nói từ giây nào đến giây nào (chấm diarization)
  manifest.jsonl             giọng, thời lượng, mốc thời gian từng lượt (synth.py ghi)
  spoken_errors.jsonl        log lỗi LLM (spoken.py ghi)
  hypotheses.json            đầu ra ASR của team (chưa có)
```

Mỗi hội thoại có `id`, miền và giới tính của hai bên, `noisy`, `turns[idx, speaker, text, entities, start, end]`, `full_text`, `entities` (gộp cả hội thoại), `n_turns`. Text là `spoken_text` viết thường. Khi chấm, BTC tự bỏ dấu câu.

**Entity** lấy từ `text` gốc bằng code (các span ở bước 1), không lấy từ LLM:

| Key | Ví dụ | Lấy từ |
|---|---|---|
| `price_vnd` | 5200000 | tiền: `5.200.000đ`, `4tr8`, `9 triệu` |
| `phone` | "0929486628" | SĐT |
| `order_id` | "OD600001" | mã đơn |
| `room_area_m2` | 55 | diện tích m² |
| `date` | "2026-10-16" | ngày (thiếu năm thì lấy năm của `call_date`) |
| `time` | "10:00" | giờ |
| `payment` | "COD" | chữ COD (không tính mã KM `COD-0`) |
| `sku` | "SKU-AP-Y" | tên sản phẩm chỉ khớp đúng một SKU trong catalog |

Một key nhắc nhiều lần với giá trị khác nhau thì thành **list**. Ở cấp hội thoại, BTC tính đúng nếu ASR đoán trúng bất kỳ giá trị nào. Các entity cần hiểu nghĩa câu như `blocker` hay `has_children` không gắn: chúng thuộc bài trích xuất, không phải bài ASR.

`ground_truth.py` còn kiểm 3 điều trước khi ghi file. Một phiên vi phạm thì **dừng lại và báo**, không ghi đè:
1. `spoken_src_sha1` phải khớp `text` hiện tại, tức phiên không bị sinh lại sau khi đã làm `spoken_text`.
2. `spoken_text` vẫn qua `check_turn` với code TN hiện tại.
3. Lượt nào cũng có mốc thời gian trong manifest.

**Tự kiểm format.** Đưa chính đáp án vào làm hypotheses rồi chấm bằng `wer_cer` trong `eval/reference_eval.py`: ra WER 0%, entity 100% (cả theo hội thoại và theo lượt), diarization 100%. Đổi sai 1 số của SĐT và bỏ 1 từ thì điểm tụt đúng như mong đợi.

### Kết quả nằm ở đâu (để team theo dõi)

| Kết quả | Vị trí | Có trên GitHub |
|---|---|---|
| Lời nói từng lượt (`spoken_text`, `spoken_status`, `spoken_entities`…) + giọng của phiên (`audio`) | trong chính file phiên `BTC-Data-Vong1-TEAMS/data/dev/<chunk>/Sxxx.json` | ✅ |
| Đáp án ASR (202 hội thoại) | `BTC-Data-Vong1-TEAMS/data/asr_team/ground_truth.json` | ✅ |
| Ai nói lúc nào | `BTC-Data-Vong1-TEAMS/data/asr_team/audio/Sxxx.segments.json` | ✅ |
| Giọng, thời lượng, mốc thời gian từng lượt, RTF | `BTC-Data-Vong1-TEAMS/data/asr_team/manifest.jsonl` | ✅ |
| Log lỗi LLM khi viết lời nói | `BTC-Data-Vong1-TEAMS/data/asr_team/spoken_errors.jsonl` | ✅ |
| **File audio** | `BTC-Data-Vong1-TEAMS/data/asr_team/audio/Sxxx.wav` (202 file, khoảng 1 GB, VieNeu) | ❌ không vào git. Nằm trên HF dataset [`dvidnguyen/sudocode2026-asr-audio`](https://huggingface.co/datasets/dvidnguyen/sudocode2026-asr-audio) (public, không cần đăng nhập), revision `dd82195` (các bản cũ `0380ead`, `51d427f`, ZeroTTS `7d087c0` không còn khớp đáp án). Hoặc tự tạo lại theo mục 8 |
| Tổng hợp số liệu | mục 9 bên dưới; tick tiến độ ở `docs/plan-m1/c1-du-lieu-tieng-viet.md` mục D, phần còn thiếu cho M2 ở mục E | ✅ |

**Tải audio về đúng chỗ** (cũng ở README mục Cài đặt), một lệnh, không cần tài khoản Hugging Face:

```bash
bash scripts/download_asr_audio.sh
```

Script dùng `hf` của venv repo (hoặc `hf` trên PATH, hoặc `uvx`), tải `audio/*` của revision `7d087c0` vào
`BTC-Data-Vong1-TEAMS/data/asr_team`, rồi kiểm đủ số file theo `manifest.jsonl` (202). Lệnh tương đương:

```bash
hf download dvidnguyen/sudocode2026-asr-audio --repo-type dataset --revision dd82195 --include "audio/*" \
  --local-dir BTC-Data-Vong1-TEAMS/data/asr_team
```

Hai cách đều đặt file vào `data/asr_team/audio/Sxxx.wav`, cạnh các file segments. Revision `dd82195` có đủ 202 file (kiểm qua API). Bản 66 file `51d427f` đã thử tải vào thư mục nháp: khớp từng byte. Khi tạo lại audio thì upload bản mới lên HF và cập nhật revision ở bảng trên, trong `scripts/download_asr_audio.sh` và README.

Phiên nào đã có audio thì xem `manifest.jsonl`: mỗi dòng là một phiên. Phiên nào có lượt phải dùng bản code thì tìm `"spoken_status": "fallback_tn"` trong file phiên.

## 8. Cách chạy

**Chuẩn bị một lần (máy mới):**
1. Clone VieNeu-TTS **cạnh** repo này: `git clone https://github.com/pnnbao97/VieNeu-TTS ../VieNeu-TTS`, rồi `cd ../VieNeu-TTS && uv sync` (bản CPU/ONNX; bộ hiện tại dùng `vieneu` 3.8.4). Model và giọng mẫu tự tải lần chạy đầu.
2. `.env` của repo cần `OPENAI_API_KEY` (hoặc `DEEPSEEK_API_KEY`) để chạy bước 1.

**Chạy:** từ thư mục gốc repo. Có 2 venv: venv của repo cho bước 1, 3, 4; venv của `../VieNeu-TTS` cho TTS (chạy với `-I` để không lẫn import của repo).

```bash
# 1. Lời nói cho từng lượt (gọi LLM, tốn phí), ghi vào data/dev/.../Sxxx.json
#    Nên ghi rõ --model: .env dùng chung hay bị đổi. Bộ 66 phiên hiện tại làm bằng gpt-5.4-mini.
PYTHONPATH=.:BTC-Data-Vong1-TEAMS .venv/bin/python -m simulator.audio.spoken \
  --sessions S011 S004 S146 --provider openai --model gpt-5.4-mini --env-file .env

# 2. TTS ra WAV + manifest (venv của VieNeu-TTS)
../VieNeu-TTS/.venv/bin/python -I BTC-Data-Vong1-TEAMS/simulator/audio/synth.py --sessions S011 S004 S146

# 3. Đáp án ASR + segments
PYTHONPATH=.:BTC-Data-Vong1-TEAMS .venv/bin/python -m simulator.audio.ground_truth

# 4. Chấm (khi đã có data/asr_team/hypotheses.json): hàm wer_cer(asr_dir) trong eval/reference_eval.py
```

Muốn chạy cả bộ thì truyền danh sách id trong `manifest.jsonl` (66 phiên; `audio_required` còn gồm 14 phiên của journey bị loại). Phải đặt `PYTHONPATH`: nếu chạy trong một git worktree mà thiếu nó, `import simulator` sẽ lấy bản editable của repo chính. Chạy lại bước 1 cho một phiên là ghi đè `spoken_*` của phiên đó. TTS có seed theo mã phiên (ghi trong manifest), nhưng VieNeu chưa được kiểm là chạy lại ra đúng từng byte.

## 9. Số đo hiện có (202 phiên Bắc + Nam + Trung, 2026-11-16)

| | |
|---|---|
| Phiên | 202 phiên hotline: 59 khách Bắc, 66 Nam, 77 Trung (66 phiên đợt 2026-11-15 + 136 phiên các journey M2 J063–J145) |
| Audio | **182,2 phút** (Bắc 53,0, Nam 60,7, Trung 68,5); khoảng 1 GB WAV 48 kHz |
| Đáp án | 202 hội thoại, 1528 entity theo lượt (`ground_truth.py`); `wer_cer` tự kiểm WER 0 %, entity 100 %, diarization 100 % |
| Lời nói | gpt-5.4-mini; đợt M2 có 4 lượt fallback do TN chưa đọc "1m65", "AirPure X/Y", "H13" → thêm vào `unslash` (`spoken.py`), làm lại 5 phiên, còn 0 fallback |
| TTS | RTF trung bình khoảng 0,24 trên CPU MacBook |

Hai điểm yếu cần biết khi đọc kết quả ASR sau này:
- 182,2 phút: đạt mức M1 (≥ 1 giờ) và M2 (≥ 3 giờ).
- Chỉ có **1 SĐT** trong cả bộ: khách gọi hotline nên agent không hỏi lại số. Entity Accuracy cho SĐT sẽ phải dựa vào 12 hội thoại của BTC.

## 10. Muốn sửa thì vào đâu

| Muốn | File |
|---|---|
| Đọc số sai, thêm dạng số mới | `core/speech/tn.py`, `core/speech/numbers.py`, test `core/speech/tests/test_tn.py` |
| Tên sản phẩm đọc sai | `core/speech/lexicon.json` → `terms` |
| LLM viết sai kiểu văn nói | `SYSTEM_PROMPT` trong `simulator/audio/spoken.py` |
| Luật kiểm quá chặt hoặc quá lỏng | `check_turn`, `_word_diff_errors` trong `spoken.py`; test `simulator/tests/test_audio_spoken.py` |
| Đổi giọng | `simulator/audio/voices.py` (tên giọng: `Vieneu().list_preset_voices()`) |
| Khoảng lặng giữa các lượt | `synth.py` (`TURN_GAP_SEC`, `CHUNK_GAP_SEC`) |
| Thêm key entity | `turn_entities` trong `ground_truth.py`; test `simulator/tests/test_audio_ground_truth.py` |

Test ASR chính dùng D01–D04 của BTC: `data/asr_btc/` (`simulator/audio/btc_set.py`), chạy `run_asr --set btc` rồi `score_asr --set btc`. Bộ audio của đội ở trên là dataset (Hugging Face).

**Còn mở:** xem kế hoạch ở `docs/plan-m1/c1-du-lieu-tieng-viet.md`, mục D.
