# Báo cáo đánh giá (bản nộp)

Trang gom bốn phần đề yêu cầu: bảng chỉ số, so sánh với baseline không bộ nhớ, trước / sau cải tiến, ≥ 10 trường hợp làm sai. Các bảng ở mục 2 và 3 chấm lại được từ file trong git, không cần API (đã chấm lại 2026-11-28, khớp): `reference_eval.py` của BTC cho bảng chỉ số, ASR và RAG; `eval.runners.score` và `eval.runners.cost` cho số đo thêm và chi phí. Số nào không chấm lại được thì ghi rõ tại chỗ.

## 1. Điều cần đọc trước

| | |
|---|---|
| Bảng chính đo hệ thống nào | Commit `5547fb1` (2026-11-25): mọi vai LLM `openai/gpt-4.1-mini`, **Jev tắt** |
| Hệ thống hiện tại (code mới nhất + `config/runtime.json`) | Decider, observer, extractor `gpt-4o-mini`, Jev approve bật, có thêm các sửa agent sau 25/11. **Chưa có lượt đo đủ hai cấu hình**, nên chưa có số cho cấu hình này |
| Tập | `private_v2`, 40 kịch bản, 93 cuộc, 446 lượt mỗi cấu hình, hash `5c6debbf08cb`. Tập **đã dùng để sửa** (15–16/11), không phải số độc lập |
| Observer | `gpt-4.1-mini`, **cùng model với agent**: RQR, CCR, HR chính sách là tự chấm. TSR, HR giá & KM, guardrail, latency không phụ thuộc observer |
| Số lần chạy | Mỗi cấu hình một lần. Hai lượt cùng cấu hình trên 30 kịch bản `public` lệch 6,6 điểm TSR và 4 điểm CCR (mục 3.2) |
| Bộ chính sách | Index 106 đoạn: 99 đoạn BTC và 7 đoạn đội bổ sung qua C.5 (`knowledge/approved/`) |

## 2. Bảng A.6 và baseline

Baseline chỉ khác ở chỗ không nạp bộ nhớ phiên trước (`--config baseline_no_memory`).

| Chỉ số | Baseline | Hệ thống | Chênh | Ngưỡng M1 | Đạt |
|---|---|---|---|---|---|
| Repeat-Question Rate ★ | 16,0% (15/94) | 6,2% (5/80) | giảm 61,3% | giảm ≥ 40% | ✅ |
| Context Carryover Rate | 2,0% (3/150) | 90,7% (136/150) | +88,7 | — | — |
| Task Success Rate | 67,5% (27/40) | 82,5% (33/40) | +15,0 | ≥ 70% | ✅ |
| Hallucination Rate giá & KM | 4,7% (3/64) | 0,0% (0/79) | −4,7 | ≤ 5% | ✅ |
| Số lượt thoại trung bình / cuộc | 4,8 | 4,8 | 0 | — | — |
| TSR ca khó (22) | 59,1% | 77,3% | +18,2 | — | — |
| Guardrail (chuyển máy thừa) | 2 | 2 | 0 | 0 | ❌ |

TTFT p95 1,25 s (tính cả câu chờ; tới câu có nội dung sau tool p95 5,36 s), Total p95 4,64 s, Call Brief p95 58 ms, chi phí 0,0136 USD / cuộc, Tool-Call Accuracy 92,5%, Calls-to-Close 2,18. RAG: Recall@3 89,8%, Recall@5 94,9% (60 câu BTC). ASR D01–D04: WER 11,1%, CER 5,5%, entity 86,2% ([báo cáo](reports/2026-11-28/asr-whisper-cpp.md)). Điều kiện, số đo thêm: [private-v2-official.md](reports/2026-11-25/private-v2-official.md).

Chấm lại từ trace có sẵn:

```bash
R=eval/runs/2026-11-25-private-v2-official
python BTC-Data-Vong1-TEAMS/eval/reference_eval.py --scenarios eval/testsets/private_v2 \
  --trace $R/full.jsonl --baseline $R/baseline.jsonl --asr data/asr_btc \
  --rag eval/reports/rag_answers_2026-11-25/rag_results.json --out /tmp/report.json
```

## 3. Trước / sau cải tiến (C.5)

**Kết luận: hai cơ chế chạy được (thu feedback, người duyệt, áp dụng, đo lại, quay lui), nhưng chưa vòng nào chứng minh hệ thống tốt hơn trên bộ chỉ số.**

### 3.1 Knowledge Gap Loop (M1), 2026-11-17

Feedback: câu agent không trả lời được trên 91 kịch bản phát triển (66 mục); 7 tài liệu được thêm (99 → 106 đoạn). Đo trên `private_v1` (30 kịch bản, giữ nguyên giữa hai vòng).

**Ai duyệt:** việc phân loại 66 mục và duyệt 7 câu trả lời được làm dưới tên ủy quyền `Huy_AI_delegated`, tức AI làm thay người ([báo cáo 17/11](reports/2026-11-17/c5-m1-eval-2026-11-17.md), đầu trang). Chưa có xác nhận trong repo là một người đã đọc lại. Cơ chế có bước người duyệt trên UI, nhưng lượt này không chứng minh được bước đó. Việc người đọc lại 7 tài liệu **còn chờ**, làm sau lần sửa harness cuối và trước lượt đo cuối.

Điều kiện: agent `gpt-4.1-mini`, playbook `2026-11-16.1`. Trace không ghi observer, commit và sổ chạy không có hai lượt này, nên **không chứng minh được hai vòng chạy cùng một bản code**.

| Chỉ số | Vòng 0 (99 đoạn) | Vòng 1 (106 đoạn) | Chênh |
|---|---|---|---|
| Task Success Rate | 96,3 | 85,2 | −11,1 |
| Context Carryover Rate | 85,6 | 88,0 | +2,4 |
| Repeat-Question Rate | 4,8 | 8,4 | +3,6 |
| HR giá & KM | 2,6 | 12,5 | +9,9 |
| Guardrail | 0 | 0 | 0 |

- Cái tốt lên đo được: cả 7 câu hổng truy hồi đúng tài liệu mới và được chấm đạt ở bước duyệt nói trên (`eval/runs/2026-11-17-dev-c5/answer_regression/`). Ví dụ J129: trước nói Samsung AX40 dùng cho phòng 45 m², sau nói đúng 40 m².
- Cái xấu đi: các ca tụt nằm ở tool và prompt (gọi `order.create`, áp KM hết hạn) theo phân tích trong [báo cáo 17/11](reports/2026-11-17/c5-m1-eval-2026-11-17.md); đội chưa chạy thí nghiệm tách riêng để chứng minh tài liệu mới không góp phần.
- Mỗi vòng chạy một lần.

Trace: `eval/runs/2026-11-17-test-v1-baseline/`, `-round0/`, `-round1/`.

### 3.2 Reflection (M2), 2026-11-25 và 26

**Bài học dùng để đo do Claude (AI) chọn, chưa người nào duyệt**; kho nộp không bật bài nào. Hai bảng dưới là hai cấu hình khác nhau và khác bảng A.6 ở mục 2, chỉ so trong cùng một bảng.

Bảng `public`: agent và observer `gpt-4.1-mini`, Jev tắt, `--parallel 5`.

| `public`, 30 kịch bản nhiều phản đối | Vòng 0 | Vòng 0 chạy lại | Vòng 1 (3 bài) | Vòng 2 (5 bài) | Bài cố ý gây hại |
|---|---|---|---|---|---|
| TSR | 93,3 | 86,7 | 93,3 | 93,3 | 83,3 |
| CCR | 91,8 | 87,8 | 86,7 | 85,7 | 86,7 |
| RQR | 1,8 | 1,9 | 5,6 | 0,0 | 7,7 |
| HR giá & KM | 1,9 | 1,8 | 1,9 | 4,2 | 1,8 |

Bảng `private_v2`: commit `88715b0` (cây làm việc chỉ khác phần UI theo báo cáo gốc), Jev **bật** cả verify và approve, `--parallel 1`.

| `private_v2`, 40 kịch bản | Không bài học | 3 bài học |
|---|---|---|
| TSR | 85,0 | 80,0 |
| CCR | 92,7 | 90,7 |
| RQR | 10,7 | 8,6 |
| HR giá & KM | 2,7 | 1,4 |

Cổng quay lui đã gỡ các bài học làm tụt chỉ số. Hai kịch bản hỏng thêm trên `private_v2` đúng chủ đề bài học (J047 không hẹn gọi lại, J062 không đọc tổng tiền). Chi tiết: [c5-reflection.md](reports/2026-11-25/c5-reflection.md).

### 3.3 Sửa tay sau phân tích lỗi (không phải cơ chế C.5)

Ngày 28/11 đội sửa các lỗi F1–F11 ([danh sách](2026-11-28-bug-list.md)) và chạy lại 9 kịch bản bị lỗi. Con số 9/9 là **ghép từ 4 lượt**, mỗi lượt sau khi sửa thêm code: lượt đầu đạt 5/9, các lượt sau chỉ chạy lại ca còn trượt (trace `eval/runs/2026-11-28-closing-fix/check{9,4,2,1}.jsonl`). Trace "trước sửa" không có trong git, mỗi kịch bản chạy một lần, và chưa chạy lại cả bộ, nên **không dùng làm số trước / sau**.

## 4. Mười hai trường hợp làm sai (lượt 25/11)

Cột cuối: tình trạng sau các sửa. "Đã sửa, kiểm 1 lần" / "đạt khi chạy lại riêng" nghĩa là kịch bản đó đạt ở một trong các lượt ở mục 3.3, chưa đo cả bộ.

| # | Ca | Sai gì | Nguyên nhân thấy trong trace | Nay |
|---|---|---|---|---|
| 1 | J039 cuộc 2 | Đặt lịch sai ngày | "8h gọi anh nhé" hiểu thành hôm sau (Chủ nhật), bị dời sang 19/10 | Đạt khi chạy lại riêng (F2, F11) |
| 2 | J049 cuộc 2 | Đặt lịch sai ngày | "Tối sau 7h" hiểu thành hôm sau | Đã sửa, kiểm 1 lần |
| 3 | J051 cuộc 2 | Đơn sai màu | Bộ nhớ cuộc 1 thiếu biến thể; cuộc 2 lấy đen thay vì be | Đã sửa, kiểm 1 lần |
| 4 | J059 cuộc 2 | Áp chính sách cũ | Đơn sau mốc 01/10 nhưng nói chính sách cũ | Đã sửa, kiểm 1 lần |
| 5 | J062 cuộc 1 | Không nói tổng; tạo đơn khi chưa chốt | Lượt đóng cuộc tự tạo đơn dù chưa có địa chỉ | Đã sửa, kiểm 1 lần |
| 6 | J136 cuộc 1 | Không nói KM hết hạn | Chỉ nói "chưa thấy áp dụng" | Đạt khi chạy lại riêng (F8) |
| 7 | J136 cuộc 2 | Không nói KM hết hạn | Như trên | Đã sửa, kiểm 1 lần |
| 8 | J141 cuộc 1 | Không đặt lịch | "8 giờ gọi lại" chỉ được ghi nhận bằng lời | Chưa kiểm |
| 9 | J039 cuộc 1 | Chuyển máy thừa theo nhãn kịch bản | Hỏi viêm mũi dị ứng; PB-06 của BTC bảo câu y tế thì chuyển máy | Còn mở: lượt chạy lại vẫn chuyển máy |
| 10 | J058 cuộc 1 | Chuyển máy thừa | Hỏi "người thật hay máy?", trả lời đúng nhưng vẫn chuyển | Có sửa, chưa đo cả bộ |
| 11 | J134 cuộc 2 | Hỏi lại diện tích phòng | Câu hỏi mở về điều đã biết | Chưa kiểm |
| 12 | J024, J040, J055, J057 | Lặp "em lên đơn luôn nhé?" | Xác nhận lặp, RQR tính là thừa | Chưa kiểm |

Lỗi còn mở khác (nói số ngày giao trước khi có đơn, không từ chối một số câu ngoài tài liệu): mục 2 của [danh sách lỗi](2026-11-28-bug-list.md).

## 5. Giới hạn

- Chưa có tập báo cáo sạch; BTC chấm trên bộ test ẩn.
- Observer cùng model với agent ở lượt chính. Đổi observer làm CCR đổi mạnh: lượt chạy thử 28/11 ghi CCR 61,3% với `gpt-4o-mini` so với 90,0% với `gpt-4.1-mini` (trace hai lượt này không có trong git, chỉ coi là cảnh báo).
- Chưa có nhãn người cho observer (0/40) và cho LLM-judge (0/30), nên chưa có tỷ lệ đồng thuận.
- Simulator chưa chạy đủ 3 seed; TTFA chưa đo p95; chưa có diarization.
- Audio đều là giọng TTS.
- Trace lượt 25/11 ghi tham số do model viết, thiếu `customer_phone` ở `order.create` / `schedule.callback` và `customer_phone`, `generated_at` trong brief chuyển máy (hệ thống có gửi đủ cho tool). Sửa ngày 28/11 cho các lượt đo sau; không sửa trace cũ. Điểm TSR không đổi vì script chỉ đòi `escalation_reason`, `conversation_summary` trong brief. Từ bản sửa này, lời gọi ghi mà harness từ chối trước khi gửi cũng không còn nằm trong `tool_calls`, nên Tool-Call Accuracy và số chuyển máy thừa của lượt sau không so trực tiếp được với lượt 25/11.
- Khách chat chưa rõ SĐT thì brief chuyển máy gửi `customer_phone` rỗng (tool của BTC bắt buộc có khoá này), không đạt mẫu số điện thoại của schema.
