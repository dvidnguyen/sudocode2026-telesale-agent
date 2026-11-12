# So sánh model ASR trên bộ audio của team

> Trạng thái: đo 2026-11-12 trên nhánh `feat/ASR-text-normalization-merge` (PR #29) · Bảng số do `eval.runners.asr_report` sinh ra
> Tài liệu cho cả team. Phần 1 là kết luận. Phần 2 nói cách đo, để biết so có công bằng không. Phần 3 là bảng số. Phần 4 là những điều số liệu chưa nói được. Phần 5 là cách chạy lại.

## 1. Kết luận

Số liệu dưới đây là của nhóm held-out / ca khó, tức các phiên không dùng để tinh chỉnh. Hai model chạy qua `core.asr` với cấu hình mặc định.

| | faster-whisper small | PhoWhisper-small |
|---|---|---|
| WER | **8,8 / 10,6%** | 12,5 / 15,1% |
| CER | **4,3 / 6,1%** | 5,7 / 9,7% |
| Entity theo cách BTC chấm | 67,5 / 65,5% | **79,5 / 79,3%** |
| Tiền (held-out) | 94% | **100%** |
| Tên sản phẩm (held-out) | 24% | **38%** |
| Tốc độ trên CPU | **11,2 s / phút audio** (RTF 0,19) | 41,3 s / phút audio (RTF 0,69) |

1. **faster-whisper chép chữ chuẩn hơn và nhanh hơn khoảng 3,7 lần trên CPU.** Nhưng nó **bắt entity kém hơn khoảng 12–14 điểm**. Nguyên nhân là nó viết tên sản phẩm và số theo kiểu tiếng Anh: "Hypro-Sci" cho HikePro, "OD 600.000" cho mã đơn, diện tích không bắt được. Đề nói Entity Accuracy quan trọng hơn WER, vì sai giá hay sai mã là sai đơn.
2. **PhoWhisper bắt entity tốt hơn** vì nó viết số và tên theo kiểu tiếng Việt, mà ITN của `core.speech` đổi lại được. Nhưng **WER của nó bị đẩy lên vì một lỗi cấu hình của adapter**: adapter chạy cả file dài một lần, không cắt đoạn (`chunk_length_s` trống), nên model **lặp câu và tự bịa thêm câu** ở cuối file. Ví dụ S036 kết thúc bằng "…ofc theo năm sau truyền thống thì phải xử lý đúng cho anh ngay." lặp lại 3 lần. S050 có 253 từ trong đáp án, adapter ra 382 từ. Cũng model đó, chạy có cắt đoạn 30 s (dòng tham khảo), chỉ có WER 10,0 / 11,2% và entity 81,9 / 74,1%.
3. **Tốc độ PhoWhisper trên CPU (RTF 0,69) vẫn nhanh hơn thời gian thực**, nhưng sát ngưỡng khi máy bận. Trên GPU của Mac thì nhanh khoảng 5 lần (8,2 s / phút). Adapter hiện chỉ dùng GPU khi có CUDA.

**Khuyến nghị: chọn PhoWhisper-small, kèm 2 sửa nhỏ trong `core/asr/transcriber.py`:**
- **cắt đoạn 30 s** (`chunk_length_s=30`) để hết lặp câu;
- **dùng GPU khi có** (MPS trên Mac, CUDA trên server).

Sau khi sửa thì cần chạy lại dòng PhoWhisper-small để xác nhận. faster-whisper giữ làm phương án dự phòng khi máy chỉ có CPU yếu.

Dòng whisper.cpp large-v3-turbo chỉ để tham khảo, vì đó là model lớn hơn. Nó có WER thấp nhất (4,3%) nhưng tên sản phẩm vẫn chỉ 29–35%. Như vậy **điểm nghẽn của entity là tên sản phẩm**, không phải độ lớn của model. Hướng đi tiếp theo là sửa lỗi ASR bằng từ điển tên sản phẩm (mục M2), làm trên nhóm chọn model rồi đo lại trên held-out.

## 2. Đo như thế nào

**Dữ liệu.** 43 phiên hotline (62,3 phút, giọng Bắc + Nam), audio tạo bằng TTS ZeroTTS từ `data/dev`. Đáp án là `data/asr_team/ground_truth.json`, cùng format với `asr/` của BTC. Cách tạo xem ở `docs/architecture/audio.md`.

**Chia nhóm để tránh tự chấm cho mình.**
- **Chọn model (10 phiên):** S002 S003 S004 S011 S012 S015 S023 S036 S040 S090. Chỉ nhóm này được dùng để thêm alias tên sản phẩm và luật định dạng vào ITN.
- **Held-out (20 phiên):** các phiên thường còn lại.
- **Ca khó (13 phiên):** journey J051–J062.

Kết luận dựa vào 2 nhóm held-out và ca khó.

**Hai model được so** (đúng như sẽ triển khai, chạy qua `core.asr.ASRService` với cấu hình mặc định của module):
- **faster-whisper small:** CPU, int8, beam 5, không bật VAD.
- **PhoWhisper-small** (`vinai/PhoWhisper-small`): transformers pipeline, CPU (adapter chỉ dùng GPU khi có CUDA), giải mã mặc định, có timestamp.

Các dòng *(tham khảo)* là những lần chạy trước bằng `eval/runners/run_asr.py`, trên GPU của Mac, giải mã greedy. Chúng giúp thấy trần chất lượng và tốc độ khi có GPU, nhưng **không so tốc độ trực tiếp** với 2 dòng chạy CPU.

**Chấm điểm** (`eval/runners/score_asr.py`):
- **WER / CER:** hàm `wer_cer` trong `reference_eval.py` của BTC. Kết quả ASR chạy qua TN (chữ số → chữ, đọc kiểu Bắc) cho cùng dạng với đáp án. Cả đáp án lẫn kết quả được gộp từ vùng miền về một dạng: ngàn → nghìn, "trăm lẻ" → "trăm linh".
- **Entity theo cách BTC chấm:** cũng là hàm của BTC. Ở cấp hội thoại, mỗi key chỉ cần đoán trúng 1 giá trị.
- **Từng loại entity:** trong mọi giá trị có trong đáp án, bao nhiêu % model lấy lại được. Entity lấy bằng `core.speech.entities` sau `core.speech.itn`, cùng hàm dùng để tạo đáp án. Số trong ngoặc là trước ITN. "+N" là số giá trị model sinh ra mà đáp án không có.
- **Thời gian:** giây chạy ASR trên mỗi phút audio, không tính lúc nạp model (đã chạy khởi động trước). RTF = thời gian chạy / độ dài audio.

## 3. Bảng số

Cột held-out / ca khó là căn cứ để kết luận. Số làm tròn 1 chữ số.

<!-- BEGIN AUTO: eval.runners.asr_report -->

### 3.1. Chép lời: WER / CER (%)

| Model | WER / CER chọn model (10) | WER / CER held-out (20) | WER / CER ca khó (13) |
|---|---|---|---|
| faster-whisper small | 9.0 / 4.9 | 8.8 / 4.3 | 10.6 / 6.1 |
| PhoWhisper-small | 17.1 / 9.9 | 12.5 / 5.7 | 15.1 / 9.7 |
| PhoWhisper-small *(tham khảo)* | 10.6 / 6.4 | 10.0 / 6.1 | 11.2 / 6.8 |
| whisper.cpp large-v3-turbo *(tham khảo)* | 4.3 / 1.9 | 4.3 / 2.2 | 6.1 / 3.5 |
| PhoWhisper-medium *(tham khảo, 10 phiên)* | 9.6 / 6.2 | – / – | – / – |

### 3.2. Entity theo cách BTC chấm (%)

Cấp hội thoại: mỗi key, model chỉ cần đoán trúng một giá trị trong đáp án.

| Model | chọn model (10) | held-out (20) | ca khó (13) |
|---|---|---|---|
| faster-whisper small | 68.1 | 67.5 | 65.5 |
| PhoWhisper-small | 72.3 | 79.5 | 79.3 |
| PhoWhisper-small *(tham khảo)* | 74.5 | 81.9 | 74.1 |
| whisper.cpp large-v3-turbo *(tham khảo)* | 80.9 | 73.5 | 79.3 |
| PhoWhisper-medium *(tham khảo, 10 phiên)* | 76.6 | – | – |

### 3.3a. Từng loại entity, nhóm held-out: tỷ lệ bắt đúng sau ITN % (trước ITN) · số giá trị thừa

| Model | tiền (n=34) | mã đơn (n=12) | ngày (n=19) | giờ (n=8) | diện tích (n=4) | COD (n=10) | tên SP (SKU) (n=21) |
|---|---|---|---|---|---|---|---|
| faster-whisper small | 94.1 (88.2) · +10 | 66.7 (66.7) · +4 | 94.7 (94.7) · +3 | 100.0 (100.0) · +2 | 0.0 (0.0) · +0 | 100.0 (100.0) · +0 | 23.8 (19.0) · +0 |
| PhoWhisper-small | 100.0 (0.0) · +3 | 66.7 (0.0) · +3 | 100.0 (0.0) · +0 | 100.0 (0.0) · +0 | 100.0 (0.0) · +0 | 80.0 (0.0) · +0 | 38.1 (0.0) · +0 |
| PhoWhisper-small *(tham khảo)* | 97.1 (0.0) · +5 | 58.3 (0.0) · +1 | 84.2 (0.0) · +0 | 100.0 (0.0) · +0 | 100.0 (0.0) · +0 | 100.0 (0.0) · +0 | 47.6 (0.0) · +0 |
| whisper.cpp large-v3-turbo *(tham khảo)* | 97.1 (91.2) · +1 | 58.3 (58.3) · +5 | 100.0 (100.0) · +2 | 100.0 (100.0) · +1 | 100.0 (100.0) · +0 | 100.0 (100.0) · +0 | 28.6 (23.8) · +0 |
| PhoWhisper-medium *(tham khảo, 10 phiên)* | – | – | – | – | – | – | – |

### 3.3b. Từng loại entity, nhóm ca khó: tỷ lệ bắt đúng sau ITN % (trước ITN) · số giá trị thừa

| Model | tiền (n=28) | mã đơn (n=10) | ngày (n=10) | giờ (n=8) | diện tích (n=7) | COD (n=5) | tên SP (SKU) (n=17) |
|---|---|---|---|---|---|---|---|
| faster-whisper small | 82.1 (82.1) · +7 | 70.0 (70.0) · +3 | 100.0 (100.0) · +0 | 100.0 (100.0) · +4 | 42.9 (42.9) · +0 | 100.0 (100.0) · +0 | 23.5 (23.5) · +0 |
| PhoWhisper-small | 96.4 (0.0) · +7 | 70.0 (0.0) · +0 | 100.0 (0.0) · +0 | 100.0 (0.0) · +0 | 100.0 (0.0) · +0 | 60.0 (0.0) · +0 | 41.2 (0.0) · +1 |
| PhoWhisper-small *(tham khảo)* | 100.0 (0.0) · +6 | 70.0 (0.0) · +0 | 100.0 (0.0) · +0 | 100.0 (0.0) · +0 | 71.4 (0.0) · +0 | 60.0 (0.0) · +0 | 41.2 (0.0) · +1 |
| whisper.cpp large-v3-turbo *(tham khảo)* | 100.0 (100.0) · +1 | 50.0 (50.0) · +2 | 100.0 (100.0) · +0 | 100.0 (100.0) · +2 | 100.0 (100.0) · +0 | 100.0 (100.0) · +0 | 35.3 (29.4) · +0 |
| PhoWhisper-medium *(tham khảo, 10 phiên)* | – | – | – | – | – | – | – |

### 3.4. Thời gian chạy

| Model | Thiết bị / giải mã | Audio (phút) | Tổng ASR (s) | s / phút audio | RTF | s mỗi phiên p50 / max |
|---|---|---|---|---|---|---|
| faster-whisper small | CPU int8, beam 5 (core.asr mặc định) | 62.3 | 695.3 | 11.2 | 0.186 | 14.21 / 34.47 |
| PhoWhisper-small | CPU, transformers mặc định (core.asr) | 62.3 | 2570.0 | 41.3 | 0.688 | 55.41 / 144.4 |
| PhoWhisper-small *(tham khảo)* | GPU Mac (MPS) fp16, greedy, chunk 30 s | 62.3 | 513.6 | 8.2 | 0.137 | 9.74 / 32.87 |
| whisper.cpp large-v3-turbo *(tham khảo)* | GPU Mac (Metal), greedy | 62.3 | 485.3 | 7.8 | 0.13 | 5.54 / 42.28 |
| PhoWhisper-medium *(tham khảo, 10 phiên)* | GPU Mac (MPS) fp16, greedy, chunk 30 s | 18.9 | 126.6 | 6.7 | 0.111 | 10.42 / 21.77 |

### 3.5. Ví dụ entity sai (nhóm held-out + ca khó)

`đáp án` → `model nghe ra` (giá trị lấy sau ITN; rỗng = không bắt được).


**faster-whisper small**

- tiền: S016: `5500000` → `5000000, 5990, 0, 5990000, 2000000`; S039: `1990000` → `1750000, 1000000, 990000`; S125: `4390000` → `4000000, 390000, 500000`; S126: `4600000` → `500000, 4890000, 2000000`
- mã đơn: S050: `OD600008` → `OD600000`; S054: `OD600013` → `OD600000`; S058: `OD600009` → `OD600000`; S078: `OD600002` → `OD600000`
- ngày: S077: `2026-10-19` → `2026-10-29`
- diện tích: S046: `20` → `∅`; S087: `20` → `∅`; S087: `25` → `∅`; S093: `10` → `∅`
- tên SP (SKU): S016: `SKU-WF-RO9` → `∅`; S024: `SKU-FAN-SEN` → `∅`; S029: `SKU-AF-6L` → `∅`; S035: `SKU-SN-RUN2` → `∅`

**PhoWhisper-small**

- tiền: S146: `11860000` → `3490000, 860000, 5990000, 1890000, 490000, 11000000`
- mã đơn: S024: `OD600004` → `OD600000`; S058: `OD600009` → `OD600000`; S078: `OD600002` → `∅`; S093: `OD600003` → `OD600`
- COD: S014: `COD` → `∅`; S050: `COD` → `∅`; S122: `COD` → `∅`; S144: `COD` → `∅`
- tên SP (SKU): S016: `SKU-WF-RO9` → `∅`; S035: `SKU-SN-RUN2` → `∅`; S035: `SKU-JK-WND` → `∅`; S039: `SKU-SN-TRK` → `∅`

### 3.6. Cặp từ hay nghe nhầm (đáp án → model, cả 43 phiên)

- **faster-whisper small:** `ạ`→`à` ×68, `hông`→`không` ×19, `size`→`sai` ×13, `triệu`→`nghìn` ×12, `mã`→`mả` ×11, `màng`→`mang` ×11, `khoản`→`khoảng` ×11, `e pia y`→`epi` ×10, `chị`→`chỉ` ×10, `e pia x`→`epx` ×10
- **PhoWhisper-small:** `hông`→`không` ×29, `alo`→`a lô` ×27, `ạ`→`à` ×22, `màng`→`màn` ×20, `cê`→`xê` ×17, `size`→`sai` ×17, `cê ô`→`seo` ×15, `nha`→`nhé` ×12, `pia x`→`pi ích` ×11, `chị`→`chỉ` ×11

<!-- END AUTO -->

## 4. Những điều số liệu chưa nói được

- **Audio là TTS sạch.** Cuộc gọi thật có nhiễu và băng thông điện thoại, nên WER sẽ cao hơn. Bộ của BTC có 4/12 hội thoại nhiễu, nhưng audio D01–D04 chưa có trong repo.
- **Tên sản phẩm được đọc theo kiểu Việt hóa** ("e pia y"), giống quy ước đáp án của BTC. Model nào viết theo kiểu tiếng Việt thì có lợi ở cột SKU.
- **Chỉ có 1 SĐT** trong cả bộ, nên cột SĐT không có ý nghĩa thống kê.
- **Thời gian của các dòng tham khảo bị nhiễu:** lúc chạy, máy dùng chung với session khác. Số đo lúc máy rảnh, trên nhóm chọn model, là: whisper.cpp turbo 3,6 s / phút, PhoWhisper-small (GPU) 2,8 s / phút, PhoWhisper-medium (GPU) 6,7 s / phút.

## 5. Chạy lại

```bash
# ASR (kết quả thô vào data/asr_team/runs/<config>/)
PYTHONPATH=.:BTC-Data-Vong1-TEAMS python -m eval.runners.run_asr --config core-fasterwhisper-small --subset all
PYTHONPATH=.:BTC-Data-Vong1-TEAMS python -m eval.runners.run_asr --config core-phowhisper-small --subset all
# chấm + ghi lại bảng trong file này
PYTHONPATH=.:BTC-Data-Vong1-TEAMS python -m eval.runners.score_asr --config core-fasterwhisper-small core-phowhisper-small
PYTHONPATH=.:BTC-Data-Vong1-TEAMS python -m eval.runners.asr_report
```

Cần audio trong `data/asr_team/audio/` (tải từ HF, xem `audio.md`) và các model ASR (`pip install -e ".[asr]"`; faster-whisper tự tải `small`, PhoWhisper lấy từ `../asr-models/PhoWhisper-small` hoặc Hugging Face).
