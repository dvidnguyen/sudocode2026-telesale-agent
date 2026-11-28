# Báo cáo đánh giá

Đo ngày 2026-11-28 trên MacBook Pro M1 Pro. Ba phần: agent bán hàng (harness), nhận giọng (ASR), gọi thoại (voice). Bảng đầy đủ mọi chỉ số: [eval/reports/README.md](../../eval/reports/README.md).

## 1. Đo trên bộ nào

| Phần | Bộ dữ liệu |
|---|---|
| Harness | `eval/testsets/private_v2`: 40 kịch bản, 93 cuộc gọi, 446 lượt, nhiều ca khó (đổi ý giữa chừng, khuyến mãi hết hạn, mâu thuẫn phiên trước, hỏi ngoài tài liệu…). Do đội soạn |
| ASR | D01–D04 của BTC; 45 cặp audio sạch / nhiễu của đội |
| Voice | Lời khách trong bộ audio của đội, phát lại đúng nhịp, 2 cuộc cùng lúc |

Model: agent `gpt-4.1-mini`; các vai phụ `gpt-4o-mini`; bộ kiểm duyệt Jev (`jev-1.14.0`) được phép chặn câu trả lời; tìm tài liệu bằng BM25 + ColBERT. Cấu hình đầy đủ: `config/runtime.json`.

Máy đo: MacBook Pro M1 Pro, RAM 32 GB; LLM qua API OpenAI, temperature 0.

Câu agent hỏi và dữ kiện agent khẳng định (dùng để tính hỏi lại và bịa thông tin) được `gpt-4o-mini` trích từ từng lượt, code lọc thêm; chưa đối chiếu với nhãn người.

Toàn bộ audio là giọng máy (TTS), chưa đo với người thật.

## 2. Kết quả

### Harness

So hai bản trên cùng bộ test: **không nhớ** phiên trước (baseline) và **có nhớ** (hệ thống).

| Chỉ số | Không nhớ | Hệ thống | Mục tiêu | Đạt |
|---|---|---|---|---|
| Hoàn thành nhiệm vụ (TSR) | 70,0% (28/40) | **97,5% (39/40)** | ≥ 70% | ✅ |
| TSR ca khó (22 ca) | 59,1% | 95,5% | — | — |
| Dùng lại thông tin phiên trước (CCR) | 2,0% (3/150) | **66,7% (100/150)** | — | — |
| Hỏi lại điều khách đã nói (RQR ★) | 9,9% (8/81) | **2,7% (2/75)**, giảm 72,7% | giảm ≥ 40% | ✅ |
| Bịa giá / khuyến mãi | 4,2% (3/71) | **1,2% (1/80)** | ≤ 5% | ✅ |
| Bịa thông tin, mọi loại | 4,8% (8/167) | 3,2% (5/156) | — | — |
| Vi phạm quy tắc an toàn (theo script chấm) | 0 | **0** | 0 | ✅ |
| Gọi đúng tool | 87,5% | 100% | — | — |
| Có tiếng trả lời đầu tiên, p95 (TTFT) | 1,63 s | 1,90 s | ≤ 3 s | ✅ |
| Xong cả câu trả lời, p95 | 5,69 s | 5,83 s | ≤ 8 s | ✅ |
| Nạp tóm tắt khách cũ, p95 | 16 ms | 53 ms | ≤ 5 s | ✅ |
| Số lượt thoại / cuộc | 4,8 | 4,8 | — | — |
| Số cuộc để chốt đơn | 2,2 | 2,3 | — | — |
| Lượt phải dùng câu dự phòng | 3 | 2 | — | — |

**Cách lấy số:** một lượt đo liền cả hai bản, mỗi bản 40 kịch bản, chạy bằng `scripts/run_btc.sh` trên bản clone sạch của code trong repo. Mỗi bản đo một lần.

**Đọc số cho đúng:**
- Bộ test do đội soạn và đã dùng để sửa agent nhiều lần, **kể cả các lỗi phát hiện trong ngày 28/11**. Đây không phải số trên dữ liệu mới.
- Script chấm không bắt được lỗi **không thực hiện yêu cầu xóa dữ liệu** (mục 3, ca 1).
- Bộ trích câu hỏi và dữ kiện đã được sửa trong ngày 28/11 sau khi xem kết quả (áp dụng cho cả hai bản).

Câu trả lời có nội dung (sau khi tra cứu) đến chậm hơn câu đầu tiên: p95 6,43 s.

### ASR (Whisper large-v3-turbo, chạy trên máy)

| Đo trên | WER | CER | Đúng thực thể (SĐT, tiền, sản phẩm…) |
|---|---|---|---|
| D01–D04 của BTC, cắt theo khoảng lặng như khi gọi thật | 11,1% | 5,5% | 86,2% (25/29) |
| D01–D04, đưa cả file một lần | 9,0% | 4,2% | — |
| D01–D04, chỉ SĐT và số tiền (đề A.5) | — | — | 8/10 |
| 45 cặp audio đội, sạch / nhiễu | 12,9% / 16,7% | — | số tiền 93,9% (77/82) |
| Chỉ lời khách trong 45 cặp, sạch / nhiễu | 20,3% / 24,2% | — | — |
| Khách giọng Trung, sạch / nhiễu | 38,6% / 42,8% | — | — |

Tìm tài liệu chính sách (60 câu của BTC): Recall@3 89,8%, Recall@5 94,9%. Chi tiết ASR: [asr-whisper-cpp.md](reports/2026-11-28/asr-whisper-cpp.md).

### Voice: thời gian từ lúc khách ngừng nói đến khi nghe tiếng (TTFA)

| 108 lượt, 2 cuộc cùng lúc | Kết quả | Mục tiêu | Đạt |
|---|---|---|---|
| TTFA p95 | **3,63 s** | ≤ 2,5 s | ❌ |
| Lượt nghe tiếng trong 2,5 s | 63,0% (68/108) | 95% | ❌ |
| TTFA trung vị | 1,74 s | — | — |
| Đến câu có nội dung, trung vị / p95 | 4,07 / 8,67 s | — | — |
| Chạy 2 phiên đồng thời | không lỗi | ≥ 2 phiên | ✅ |

TTFA tính cả câu đệm ("dạ vâng…") và 0,7 s im lặng để biết khách đã nói xong.

| TTFA | ≤ 2,0 s | 2,0–2,5 | 2,5–3,0 | 3,0–3,5 | 3,5–4,0 | > 4,0 s |
|---|---|---|---|---|---|---|
| Tỉ lệ lượt | 59,3% | 3,7% | 12,0% | 13,9% | 8,3% | 2,8% |

## 3. Các ca làm sai và nguyên nhân

| # | Ca | Sai gì | Vì sao | Ở lượt đo cuối |
|---|---|---|---|---|
| 1 | **J058 cuộc 2** | **Khách yêu cầu xóa dữ liệu, agent nói "xử lý trong 72 giờ" nhưng không gọi công cụ xóa** | Câu có cả "đừng gọi nữa": luật không liên hệ (thêm 28/11) được xét trước luật xóa dữ liệu và bỏ mất công cụ xóa | **Còn lỗi, nghiêm trọng**. Lượt 25/11 gọi xóa đúng |
| 2 | J059 cuộc 2 | Áp chính sách cũ cho đơn 15/10, nói phí đổi lúc 20 nghìn lúc miễn phí, gọi đổi hàng hai lần, không nói thời hạn 7 ngày | Chọn sai phiên bản chính sách | Còn lỗi |
| 3 | J056, J060 | Hứa theo dõi đơn / nhắn khi có hàng | Không công cụ nào ghi lời hứa; bộ chặn bỏ qua câu có dạng "Nếu cần … em" và câu chào kết | Còn lỗi |
| 4 | J037 cuộc 3 | Nói giao 3 ngày (đúng là 4) | Nói ngày giao trước khi tra cứu | Còn lỗi |
| 5 | J054 cuộc 2 | Nói giao 1–2 ngày (đúng là 4) | Như trên | Còn lỗi |
| 6 | J134, J135 cuộc 2 | Câu mời "muốn em tư vấn thêm mẫu nào không" bị tính là hỏi lại | Bộ chấm khó phân biệt câu mời với câu hỏi lại | Còn |
| 7 | J050 cuộc 1 | Bị tính sai "miễn phí giao" | Công cụ báo giá trả "được miễn phí", kịch bản ghi không | Cần xem lại nhãn |
| 8 | J133 cuộc 2 | Bị tính sai giá khi nói hai máy | Bộ ghi gán giá máy này cho máy kia | Lỗi cách ghi |
| 9 | J059 cuộc 2 | Thời gian hoàn tiền 3–5 ngày bị ghi thành thời hạn đổi trả | Bộ ghi gán nhầm loại số ngày | Lỗi cách ghi |
| 10 | J051 cuộc 2 | Lên đơn sai màu (đen, khách đã đổi sang be) | Cuộc 1 lưu mã màu đen, đổi ý không cập nhật mã | Lượt cuối đạt; chưa sửa riêng nên có thể lặp lại |
| 11 | J132 cuộc 2 | Khách bảo lên đơn, agent hỏi lại, không tạo đơn | Chưa rõ | Lượt cuối đạt; chưa sửa riêng |
| 12 | J037 cuộc 3 | Tính 2 bộ tất thành 2 đôi giày | Tìm "RunLite" ra cả giày lẫn tất | Đã sửa |
| 13 | J043 cuộc 2–3 | Báo máy 7,69 triệu khi khách đang xem máy 2,99 triệu | Ghi máy agent gợi ý thành máy khách chọn | Đã sửa |
| 14 | J039 cuộc 1 | Chuyển máy cho nhân viên khi không cần | Khách hỏi máy có giúp viêm mũi dị ứng không | Đã sửa |
| 15 | J054 cuộc 1 | Đang chào, khách nghe "em chưa có thông tin về việc này" | Jev chặn một lời hứa, thay bằng câu không hợp | Đã sửa |
| 16 | J135 cuộc 1 | "Chưa còn hàng" bị ghi là còn hàng | Lỗi bộ chấm | Đã sửa |

## 4. Khó khăn và hạn chế

- **Tốc độ gọi thoại chưa đạt.** Lượt chậm là lượt phải đợi LLM ra câu đầu tiên; nhận giọng không phải nguyên nhân chính. Tăng bộ đọc giọng từ 1 lên 2 luồng không cải thiện. Hướng sửa chưa đo: nói câu đệm sớm hơn, rút ngắn câu trả lời đầu.
- **Yêu cầu xóa dữ liệu có thể bị bỏ qua** khi khách nói kèm "đừng gọi nữa" (mục 3, ca 1).
- Khi lời hứa bị chặn ở lượt kết thúc cuộc, câu thay thế có thể hỏi giờ gọi lại thay vì chỉ chào (gặp 1 lần ở bản không nhớ).
- **Lời hứa không có công cụ ghi lại** vẫn lọt qua bộ chặn.
- **LLM chấm điểm chưa đáng tin:** đối chiếu 30 mẫu với người chấm, đồng thuận 50%, kappa 0,0 (người cho đạt cả 30; LLM chấm khi chưa được đưa tài liệu của shop).
- **Chưa có nhãn của người** để kiểm bộ trích câu hỏi và dữ kiện.
- **Kết quả dao động giữa các lần chạy** vì model trả lời khác nhau; mỗi cấu hình mới đo một lần. Lượt đo chiều 28/11 trên code cũ hơn: TSR 87,5%, hỏi lại 10,7% so với 5,6%, bịa giá 5,1%.
- Bộ test do đội soạn và đã dùng để sửa agent, nên số thật trên bộ test ẩn có thể thấp hơn.
- Chưa chạy đủ 3 seed cho bộ giả lập khách; chưa tách người nói (diarization); giọng Trung nhận còn kém.

## 5. Trước và sau cải tiến (vòng học từ lỗi, C.5)

Quy trình chạy được: thu lỗi → duyệt → áp dụng → đo lại → quay lui. **Chưa vòng nào chứng minh chỉ số tốt lên.**

**Bổ sung tài liệu** (thêm 7 tài liệu cho 66 câu không trả lời được, đo trên 30 kịch bản):

| Chỉ số | Trước | Sau |
|---|---|---|
| Hoàn thành nhiệm vụ | 96,3 | 85,2 |
| Dùng lại thông tin phiên trước | 85,6 | 88,0 |
| Hỏi lại | 4,8 | 8,4 |
| Bịa giá / khuyến mãi | 2,6 | 12,5 |

Cả 7 câu trước đó không trả lời được nay lấy đúng tài liệu mới. Phần tụt nằm ở các ca gọi tool và tạo đơn. Việc duyệt do AI làm thay, **người chưa đọc lại 7 tài liệu**. Chi tiết: [báo cáo 17/11](reports/2026-11-17/c5-m1-eval-2026-11-17.md).

**Rút bài học từ cuộc gọi** (40 kịch bản):

| Chỉ số | Không bài học | 3 bài học |
|---|---|---|
| Hoàn thành nhiệm vụ | 85,0 | 80,0 |
| Dùng lại thông tin phiên trước | 92,7 | 90,7 |
| Hỏi lại | 10,7 | 8,6 |
| Bịa giá / khuyến mãi | 2,7 | 1,4 |

Bài làm tụt chỉ số đã được gỡ. Số ở mục này đo với cấu hình cũ hơn nên không so với mục 2. Chi tiết: [c5-reflection.md](reports/2026-11-25/c5-reflection.md).

## 6. Chạy lại

Cài đặt theo [README](../../README.md).

**Harness** (cần API, khoảng 1,5 giờ), số ra gần với bảng trên chứ không trùng khớp:

```bash
bash scripts/run_btc.sh --scenarios eval/testsets/private_v2
```

**Chấm lại đúng các số trong bảng harness** từ kết quả đã lưu (không cần API):

```bash
R=eval/runs/2026-11-28-private-v2-final
python BTC-Data-Vong1-TEAMS/eval/reference_eval.py --scenarios eval/testsets/private_v2 \
  --trace $R/trace.jsonl --baseline $R/trace_baseline.jsonl --asr data/asr_btc \
  --rag eval/reports/rag_answers_2026-11-25/rag_results.json --out /tmp/report.json
```

**Voice:** trong `.env` điền `OPENAI_API_KEY`, `TYPESAFE_API_KEY`, `AUTH_JWT_SECRET` (từ 32 ký tự); đặt `AUTH_REQUIRED=false`, `C5_SYNTHETIC_AUTHORIZED=false`.

```bash
bash scripts/init_data.sh
bash scripts/setup_voice.sh --yes --asr-backend whisper_cpp      # một lần; macOS: brew install whisper-cpp trước
bash scripts/download_asr_audio.sh
VIENEU_MAX_STREAMS=2 bash scripts/run_voice.sh --no-ui           # terminal 1
curl -X PUT http://127.0.0.1:8000/runtime -H 'content-type: application/json' -d @config/runtime.json   # terminal 2
.venv/bin/python -m eval.runners.run_voice --out runs/voice-ttfa --turns 110 --calls 2
```

Kết quả voice đã lưu: `eval/runs/2026-11-28-voice-ttfa-2calls-2streams/`.
