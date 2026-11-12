# Audio: từ file kịch bản đến file WAV và bộ test ASR

> Trạng thái: 43 phiên Bắc + Nam đã có audio và đáp án (62,3 phút), nhánh `feat/c1-audio-tts`; miền Trung chưa làm · Cập nhật: 2026-11-11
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
- TTS là **ZeroTTS** chạy local, có 7 giọng chia theo miền. `spoken_text` cũng chính là **đáp án** để chấm ASR. File `data/asr_team/ground_truth.json` có cùng format với `asr/ground_truth.json` của BTC, chấm bằng chính hàm `wer_cer` của BTC.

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

Lượt T008 của **S004** (khách Nam, agent xác nhận đơn). Câu gốc trong `data/dev/S001-S020/S004.json`:

> Dạ em cảm ơn anh, em đọc lại đơn **AirPure Y** cho anh nhé: **1** máy giá **5.200.000đ**, giao về **45** Nguyễn Trãi, phường **7**, quận **5**, **TP.HCM**, thanh toán **COD**, dự kiến giao **1–2** ngày làm việc ạ. Anh nghe đúng rồi thì anh xác nhận giúp em để em lên đơn nhé?

**Bước 0. Chọn giọng.** Lượt của agent nên dùng giọng `anhquan` (Nam), từ đó biết lượt này viết theo miền Nam.

**Bước 1. Code đọc số, mã, tên** (`core/speech/tn.py`):

> … đơn **e pia y** cho anh nhé: **một** máy giá **năm triệu hai trăm ngàn**, giao về **bốn mươi lăm** Nguyễn Trãi, phường **bảy**, quận **năm**, **thành phố Hồ Chí Minh**, thanh toán **cê ô đê**, dự kiến giao **một đến hai** ngày làm việc ạ. …

Đến đây câu đã không còn chữ số nào. Mỗi chỗ được thay đều có ghi lại giá trị gốc: tiền 5200000, sku SKU-AP-Y, payment COD.

**Bước 2. LLM chuyển thành văn nói.** Trong lượt này LLM chỉ sửa 2 chỗ:
- Dấu hai chấm liệt kê thành "nhé, gồm".
- "nhé?" thành "nha?", vì đây là lượt giọng Nam.

**Bước 3. Code kiểm.** Câu vẫn còn đủ "năm triệu hai trăm ngàn", "e pia y", "cê ô đê"; không còn chữ số, không có từ miền Bắc, không mất từ nội dung. Câu được chấp nhận và lưu vào `spoken_text`.

**Bước 4. TTS.** `anhquan` đọc câu này, nằm ở đoạn 58,71 s → 73,26 s của `S004.wav`.

**Bước 5. Đáp án ASR.** Trong `ground_truth.json`, lượt này có text viết thường ("dạ em cảm ơn anh, em đọc lại đơn e pia y cho anh nhé, gồm một máy giá năm triệu hai trăm ngàn, …") và `entities: {sku: SKU-AP-Y, payment: COD, price_vnd: 5200000}`.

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
| Tên, viết tắt | `AirPure Y`, `Joie Pact`, `COD`, `TP.HCM` | tra `lexicon.json`: "e pia y", "giôi pắc", "cê ô đê", "thành phố Hồ Chí Minh" |
| Mã khác | `AIR-2ND-50`, `GHN1234567` | đánh vần chữ cái + đọc số |

**Vì sao số do code đọc, không giao cho LLM.** LLM không chuyên tiếng Việt, và cách đọc số tiếng Việt có nhiều chỗ đặc thù rất dễ sai: "hai mươi **mốt**" chứ không phải "hai mươi một", "mười **lăm**", "hai mươi **tư**", "một trăm **linh**/**lẻ** năm", "một nghìn **không trăm** linh năm". Sai một chữ trong số tiền hay SĐT là entity hỏng. Code đọc thì lần nào cũng đúng và có test (`core/speech/tests/test_tn.py`).

**Vì sao miền chỉ khác ở mức nhẹ.** Bắc/Nam chỉ khác 2 cặp từ khi đọc số: **nghìn/ngàn** và **linh/lẻ**. Ground truth của BTC (ví dụ D02, cả hai bên giọng Nam) cũng chỉ viết chữ chuẩn, không viết theo phát âm. Viết kiểu "hông", "dzậy" vừa làm TTS đọc lạ, vừa làm đáp án lệch với cách ASR viết ra.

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

**Model:** `OPENAI_MODEL` trong `.env` (hiện là `gpt-6-luna`), chạy với `--provider openai`. Không gửi `temperature`, vì GPT-6 chỉ nhận giá trị mặc định. Có thể dùng DeepSeek (`--provider deepseek`) nếu tài khoản còn tiền.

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

Cách xử lý chung khi gặp lỗi: **sửa mô tả trong prompt trước, luật code chỉ là lưới an toàn**. Lỗi nào lặp lại ≥ 2 lần thì đưa thành luật trong `core/speech` hoặc thêm vào `lexicon.json`.

Có 2 loại lượt **không được đọc**, ghi `spoken_status: skipped`:
- lượt agent có `text` rỗng vì chỉ gọi tool (S014-T006, S024-T012, S040-T008);
- lượt agent bị lọt nguyên JSON tool_call vào `text` (S094-T010, lỗi của simulator, thuộc phiên miền Trung).

## 6. Giọng và miền (`simulator/audio/voices.py`)

| Vai | Miền | Giọng |
|---|---|---|
| Agent (mọi phiên) | Nam | anhquan |
| Khách nữ | Bắc | baotrang |
| Khách nam | Bắc | giahuy, tiendat |
| Khách nữ | Nam | thanhvy, ngocanh |
| Khách nam | Nam | quangminh |

- Nhãn miền là do team nghe rồi tự gán, nhà cung cấp không ghi. anhquan, thanhvy, ngocanh là gói giọng tải từ ZeroWeight, cài vào `~/.zerotts/voices/`. ZeroTTS (model và 4 giọng có sẵn trên Hugging Face) theo license MIT; điều khoản phát tán audio tạo từ 3 gói giọng ZeroWeight chưa kiểm chứng. Dataset audio được mở public ngày 2026-11-12 theo quyết định của team để mọi người tải không cần token.
- **Miền được chọn theo giọng sẽ đọc lượt đó, không theo phiên.** Agent luôn viết kiểu Nam kể cả trong phiên của khách Bắc, vì đáp án phải khớp với tiếng thật sự phát ra.
- Giới tính lấy theo xưng hô trong journey sheet (chị/cô → nữ, anh/chú → nam). Mỗi khách giữ **cùng một giọng qua mọi phiên** (chọn theo `customer_id`), giống người thật gọi lại.
- **Miền Trung chưa có giọng.** 37/80 phiên audio là khách miền Trung, hiện chưa làm. Đề chỉ cần ≥ 2 miền nên Bắc + Nam đã đủ.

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
| Đáp án ASR (43 hội thoại) | `BTC-Data-Vong1-TEAMS/data/asr_team/ground_truth.json` | ✅ |
| Ai nói lúc nào | `BTC-Data-Vong1-TEAMS/data/asr_team/audio/Sxxx.segments.json` | ✅ |
| Giọng, thời lượng, mốc thời gian từng lượt, RTF | `BTC-Data-Vong1-TEAMS/data/asr_team/manifest.jsonl` | ✅ |
| Log lỗi LLM khi viết lời nói | `BTC-Data-Vong1-TEAMS/data/asr_team/spoken_errors.jsonl` | ✅ |
| **File audio** | `BTC-Data-Vong1-TEAMS/data/asr_team/audio/Sxxx.wav` (43 file, 342 MB) | ❌ không vào git. Nằm trên HF dataset [`dvidnguyen/sudocode2026-asr-audio`](https://huggingface.co/datasets/dvidnguyen/sudocode2026-asr-audio) (public từ 2026-11-12, không cần đăng nhập), revision `7d087c0` (S133 làm lại audio 2026-11-12; các commit sau chỉ sửa README). Hoặc tự tạo lại theo mục 8 (seed cố định nên ra đúng file cũ) |
| Tổng hợp số liệu | mục 9 bên dưới; tick tiến độ ở `docs/plan-m1/c1-du-lieu-tieng-viet.md` mục D, phần còn thiếu cho M2 ở mục E | ✅ |

**Tải audio về đúng chỗ** (cũng ở README mục Cài đặt), một lệnh, không cần tài khoản Hugging Face:

```bash
bash scripts/download_asr_audio.sh
```

Script dùng `hf` của venv repo (hoặc `hf` trên PATH, hoặc `uvx`), tải `audio/*` của revision `7d087c0` vào
`BTC-Data-Vong1-TEAMS/data/asr_team`, rồi kiểm đủ 43 file. Lệnh tương đương:

```bash
hf download dvidnguyen/sudocode2026-asr-audio --repo-type dataset --revision 7d087c0 --include "audio/*" \
  --local-dir BTC-Data-Vong1-TEAMS/data/asr_team
```

Hai cách đều đặt file vào `data/asr_team/audio/Sxxx.wav`, cạnh các file segments. Bản trên HF khớp từng byte với audio của commit `c235412` (đã so sha256 cả 43 file). Khi tạo lại audio thì upload bản mới lên HF và cập nhật revision ở bảng trên.

Phiên nào đã có audio thì xem `manifest.jsonl`: mỗi dòng là một phiên. Phiên nào có lượt phải dùng bản code thì tìm `"spoken_status": "fallback_tn"` trong file phiên.

## 8. Cách chạy

**Chuẩn bị một lần (máy mới):**
1. Clone hoặc tạo thư mục `zero-tts` **cạnh** repo này (`../zero-tts`). Tạo venv trong đó, rồi `pip install zerotts sounddevice`.
2. Tải model về `../zero-tts/models/ZeroTTS`: `huggingface-cli download zeroweight-ai/ZeroTTS --local-dir ../zero-tts/models/ZeroTTS`. Repo này có sẵn 8 giọng, trong đó có baotrang, giahuy, tiendat, quangminh.
3. 3 giọng **anhquan, thanhvy, ngocanh** không có trên Hugging Face. Tải gói `.zip` từ platform.zeroweight.ai, rồi cài một lần: `ZeroTTS.from_pretrained(...).add_voices("<file>.zip")` (chép vào `~/.zerotts/voices/`). Gói giọng không đưa vào repo.
4. `.env` của repo cần `OPENAI_API_KEY` (hoặc `DEEPSEEK_API_KEY`) để chạy bước 1.

**Chạy:** từ thư mục gốc repo. Có 2 venv: venv của repo cho bước 1, 3, 4; venv của `../zero-tts` cho TTS.

```bash
# 1. Lời nói cho từng lượt (gọi LLM), ghi vào data/dev/.../Sxxx.json
#    Nên ghi rõ --model: .env dùng chung hay bị đổi. Cả 43 phiên hiện có được làm bằng gpt-6-luna.
PYTHONPATH=.:BTC-Data-Vong1-TEAMS .venv/bin/python -m simulator.audio.spoken \
  --sessions S011 S004 S146 --provider openai --model gpt-6-luna --env-file .env

# 2. TTS ra WAV + manifest (venv của zero-tts)
../zero-tts/.venv/bin/python BTC-Data-Vong1-TEAMS/simulator/audio/synth.py --sessions S011 S004 S146

# 3. Đáp án ASR + segments
PYTHONPATH=.:BTC-Data-Vong1-TEAMS .venv/bin/python -m simulator.audio.ground_truth

# 4. Chấm (khi đã có data/asr_team/hypotheses.json): hàm wer_cer(asr_dir) trong eval/reference_eval.py
```

Muốn chạy cả 43 phiên thì truyền danh sách id (xem `manifest.jsonl`). Phải đặt `PYTHONPATH`: nếu chạy trong một git worktree mà thiếu nó, `import simulator` sẽ lấy bản editable của repo chính. Chạy lại bước 1 cho một phiên là ghi đè `spoken_*` của phiên đó. TTS có seed theo mã phiên, nên chạy lại ra đúng file cũ.

## 9. Số đo hiện có (43 phiên Bắc + Nam, 2026-11-11)

| | |
|---|---|
| Phiên | 43 phiên hotline: 21 khách Bắc, 22 khách Nam; 13 phiên ca khó (J051–J062). Đã nghe duyệt 3 phiên thử S011, S004, S146 |
| Audio | **62,3 phút** (Bắc 28,6, Nam 33,7); mỗi phiên 43–187 s, trung vị 76 s; 342 MB WAV 48 kHz |
| Lượt | 488: 483 qua ngay lần đầu, 2 qua sau khi viết lại, 0 phải fallback; 3 lượt agent rỗng (chỉ gọi tool) bỏ qua |
| Giọng khách | quangminh 11, tiendat 10, thanhvy 9, giahuy 6, baotrang 5, ngocanh 2; agent anhquan ở cả 43 phiên |
| Entity | 480 theo lượt (sku 163, price_vnd 139, date 46, payment 43, time 42, order_id 24, room_area_m2 22, phone 1); 186 cấp hội thoại |
| LLM | gpt-6-luna, 5–16 s một phiên |
| TTS | RTF trung bình 0,44 trên CPU MacBook, 27 phút để sinh 62 phút audio |
| Tự kiểm format | `wer_cer` của BTC với đáp án làm hypotheses: WER 0%, entity 100%, diarization 100% |

Hai điểm yếu cần biết khi đọc kết quả ASR sau này:
- 62,3 phút chỉ vượt mức 1 giờ có 2,3 phút. Bỏ bớt phiên nào là không còn đạt.
- Chỉ có **1 SĐT** trong cả bộ: khách gọi hotline nên agent không hỏi lại số. Entity Accuracy cho SĐT sẽ phải dựa vào 12 hội thoại của BTC.

## 10. Muốn sửa thì vào đâu

| Muốn | File |
|---|---|
| Đọc số sai, thêm dạng số mới | `core/speech/tn.py`, `core/speech/numbers.py`, test `core/speech/tests/test_tn.py` |
| Tên sản phẩm đọc sai | `core/speech/lexicon.json` → `terms` |
| LLM viết sai kiểu văn nói | `SYSTEM_PROMPT` trong `simulator/audio/spoken.py` |
| Luật kiểm quá chặt hoặc quá lỏng | `check_turn`, `_word_diff_errors` trong `spoken.py`; test `simulator/tests/test_audio_spoken.py` |
| Đổi giọng | `simulator/audio/voices.py` |
| Khoảng lặng giữa các lượt | `synth.py` (`TURN_GAP_SEC`, `CHUNK_GAP_SEC`) |
| Thêm key entity | `turn_entities` trong `ground_truth.py`; test `simulator/tests/test_audio_ground_truth.py` |

**Còn mở:** xem kế hoạch ở `docs/plan-m1/c1-du-lieu-tieng-viet.md`, mục D.
