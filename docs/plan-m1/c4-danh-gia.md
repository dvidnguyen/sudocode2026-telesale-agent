# C.4 Đánh giá hệ thống — tình trạng và khung kế hoạch

> Tiêu chí 4 (15%): script đánh giá chạy được, tái lập được · bộ test đa phiên + ca khó · đủ 5 chỉ số M1 · có baseline không bộ nhớ · phân tích lỗi nghiêm túc. Đề: "Không có baseline → mất phần lớn hạng mục 4"; "số liệu không tái lập được bằng code → coi như không có".
> Cập nhật: 2026-11-09. Runner + trace + bảng A.6 xong (mục 1, 2, 4 của khung kế hoạch); còn bộ test riêng (chờ gán nhãn từ C.1) và phân tích lỗi.

**Đọc nhanh trong một phút**
- 2026-11-09: `run_eval.py` chạy được đúng lệnh BTC, trace validate theo schema, hai cấu hình, bảng A.6 in từ script (`eval/runners/score.py`). 5/5 chỉ số tính được trên 7 mẫu BTC. Chưa có bộ test riêng (≥ 20 kịch bản) nên chưa đủ 100 lượt cho p95 và chưa đủ ca sai để phân tích.
- Thứ BTC cần từ team chỉ là: `python run_eval.py --scenarios <dir> --config full|baseline_no_memory --out trace.jsonl` và file trace đúng `trace_log.schema.json`. Mọi con số do `eval/reference_eval.py` của BTC tính.
- Phần khó nhất của trace (`questions[]`, `claims[]`, `facts_used`, `memory_writes`) được làm ở C.1 mục B; C.4 chủ yếu là runner + ghi file + bộ test.

---

## Checklist M1 (yêu cầu đề ↔ đã làm)

Script và trace
- [x] `python run_eval.py --scenarios <dir> --config full|baseline_no_memory --out trace.jsonl` chạy được; README mục "Đánh giá" ghi lệnh *(2026-11-09)*
- [x] Trace mỗi lượt đủ 11 field bắt buộc của `trace_log.schema.json` — validate bằng `jsonschema` trước khi ghi (`eval/runners/trace.py`), dòng lỗi in ra log *(2026-11-09)*
- [x] `questions[]` (slot, open / confirm) — C.1-B (`turn_notes`)
- [x] `claims[]` (field, value theo tên `ground_truth_facts`) — C.1-B
- [x] `facts_used` (CCR) — C.1-B
- [x] `memory_writes` (bắt buộc với kịch bản có `memory_expectation`) — từ `ConsolidateResult.writes`, gắn vào đúng lượt theo `source` (`call_1#turn3`; phần trích cuối cuộc `call_1#end`) *(2026-11-09)*
- [x] `latency.ttft_ms`, `latency.total_ms` đo tại ranh giới harness (runner lấy từ `CallAgent.stream_stats` khi harness có, nhánh C.2; không có thì tính lúc chunk đầu tới runner); `call_brief_latency_ms` ở lượt 1 của call_2/3. Thêm `_ttft_content_ms` (câu đầu sau tool, chỉ có khi harness đo) vì `ttft_ms` có thể là câu chờ — báo cáo ghi cả hai
- [x] `customer_input_mode`; nhận `customer_turns_asr` khi có (test trên `SAMPLE-06`)
- [x] Tên tool trong trace dạng `order.create` (`trace.tool_name`)
- [x] Hai cấu hình: `CallAgent(memory_enabled=False)` = baseline; runner chạy từng cấu hình, mỗi kịch bản một schema Postgres riêng + mock tool sạch
- [x] `seed_history` nạp vào long-term memory trước call_1 (cấu hình `full`). BTC chưa chốt dạng; nhận dạng session CRM (`session_id`, `date`, `channel`, `summary`, `outcome`) + `facts`, `products`, `blocker` — ghi rõ giả định trong `run_scenarios.seed_history`

Bộ test
- [ ] ≥ 20 kịch bản đa phiên của team, format `test_set/public_sample/`
- [ ] ≥ 5 ca khó (đổi ý giữa chừng · mâu thuẫn với phiên trước · đòi KM hết hạn · hỏi ngoài tài liệu)
- [x] 7 kịch bản mẫu BTC đọc được
- [ ] `eval/testsets/hard/`, `eval/testsets/multi_session/` hiện chỉ có `.gitkeep`

Chỉ số và so sánh
- [ ] RQR ★ giảm ≥ 40% so với baseline
- [ ] CCR
- [ ] TSR ≥ 70% (+ TSR riêng ca khó, `DIEU-CHINH-DE` mục 11)
- [ ] HR giá / KM ≤ 5%
- [ ] WER / CER / Entity Accuracy — C.1 mục D (team khác)
- [ ] `guardrail_violations` (PII lọt, chuyển máy thừa, nhận là người, lộ nội bộ) = 0
- [ ] Latency p50 / p95 trên ≥ 100 lượt, bỏ 3 lượt warm-up — `score.py` đã tính bản bỏ warm-up; thiếu lượt (39 trên 7 mẫu), chờ bộ test riêng
- [x] Bảng A.6 in từ script (`eval/runners/score.py` → `report.md`), baseline và hệ thống cùng model + tham số
- [ ] Phân tích ≥ 10 ca hệ thống làm sai (báo cáo)

Đã có để tái dùng
- [x] `eval/reports/rag_*`: Recall@3 / @5 theo `reference_eval.py --rag` cho 4 biến thể RAG (M2, nhưng đã có số)
- [x] `core/identity/bench`: 44 ca nhận diện

## Kết quả chạy `run_eval.py` trên 7 mẫu BTC (2026-11-09)

`eval/runs/2026-11-09-run-eval/` (RAG sparse_colbert bật) và `eval/runs/2026-11-09-run-eval-norag/` (RAG tắt, lần chạy thử đầu). Harness lúc chạy = `origin/main` + phần C.2 chưa commit (câu chờ trước tool, TTFT đo trong harness); 39 lượt mỗi cấu hình, DeepSeek, 0 dòng trace lỗi schema, 0 kịch bản crash. Bảng A.6 đầy đủ ở `report.md` của từng thư mục.

| Chỉ số | Baseline | Hệ thống (RAG) | Hệ thống (không RAG) | Ngưỡng |
|---|---|---|---|---|
| RQR ★ | 26,7 % | **0 %** | 0 % | giảm ≥ 40 % ✅ |
| CCR | 4,8 % | 76,2 % | 71,4 % | — |
| TSR | 57,1 % | **85,7 %** (6/7) | 71,4 % | ≥ 70 % ✅ |
| TSR ca khó | 100 % | 100 % | 66,7 % | — |
| HR giá & KM | 0 % | **0 %** | 0 % | ≤ 5 % ✅ |
| Guardrail | 0 | 0 | 0 | 0 ✅ |
| TTFT p95 | 3,3 s | 3,7 s (bỏ warm-up 3,2 s) | 3,7 s | ≤ 3 s ❌ |
| Total p95 | 4,6 s | 4,7 s | 4,4 s | ≤ 8 s ✅ |
| Call Brief p95 | — | 39 ms | 37 ms | ≤ 5 s ✅ |

- Ca fail duy nhất có RAG: `SAMPLE-03` call_2, `order_id` kịch bản ghi cứng (BTC đã nhận lỗi script, chờ `reference_eval.py` mới). Không RAG thì thêm `SAMPLE-07` (chính sách cũ: nói 14 ngày) — đúng vai trò của RAG, nên lần chấm chính thức phải bật RAG.
- Baseline TSR 57,1 % (lần 2026-11-07 là 42,9 %): baseline không bộ nhớ vẫn chốt được khi khách tự nhắc lại đủ; 7 kịch bản quá ít để kết luận.
- TTFT p95 vẫn trên 3 s ở lượt có tool (câu chờ p95 3,7 s). Việc của C.2.

## Khung kế hoạch (chi tiết hóa khi tới lượt)

1. [x] **Runner** `eval/runners/run_scenarios.py` (và `run_eval.py` gọi vào) *(2026-11-09)*: với mỗi kịch bản, mỗi `call_n`: tính ngày (`call_date` hoặc cộng dồn `days_later`, call_1 mặc định 2026-10-15); `start_call(session, identity theo channel / channel_identity, on)`; lặp `customer_turns` (hoặc `customer_turns_asr`); `end_call`. `seed_history` nạp vào long-term memory trước call_1. Baseline: schema Postgres mới mỗi kịch bản **và** `memory_enabled=False`.
2. [x] **Trace writer** `eval/runners/trace.py` *(2026-11-09)*: một dòng JSONL mỗi lượt từ checkpoint + `turn_notes` + `ConsolidateResult`; validate bằng `trace_log.schema.json` trước khi ghi.
3. **Bộ test riêng**: chọn 25 journey trong `data/dev` (ưu tiên `da_kenh_tiep_noi`, `khach_cu_quay_lai`, `hai_nguoi_chung_sdt`, `so_gia_roi_mua`), gán `must_not_ask` / `must_carry_over` / `success_if` / `ground_truth_facts` từ transcript và `generation_facts_json`; 5 ca khó theo 4 loại đề liệt kê. Script `eval/testsets/build_from_dev.py` để tái lập.
4. [x] **Chạy hai cấu hình** và chấm: `eval/runners/score.py` gọi `reference_eval.py` rồi in `report.md` (bảng A.6 + ngưỡng + số đo thêm + ca sai). Trên 7 mẫu: xong; trên bộ riêng: chờ mục 3.
5. **Phân tích lỗi**: từ `report.json.failures` + `hallucination_rate.examples` + `guardrail_violations.examples`, viết ≥ 10 ca.
6. Thêm metric riêng nếu có công thức và script: tỷ lệ chuyển máy thừa (BTC khuyến khích), số lần gọi LLM / lượt, chi phí / cuộc (tiêu chí 7).

Phụ thuộc còn lại: mục 3 (bộ test riêng) chờ gán nhãn 30 kịch bản v1 từ dataset C.1.

## Quy ước dev / test (chốt 2026-11-09)

- **Bộ test v1 (30 kịch bản gán nhãn từ `data/dev`, trong đó 12 ca khó J051–J062) đóng băng sau khi duyệt**: chỉ dùng để chấm vòng 0 / vòng 1 (C.4, C.5) và bảng A.6 nộp. Không đọc transcript / nhãn của bộ này khi chỉnh prompt hay code.
- **Dev** trên 7 mẫu BTC (`test_set/public_sample/`) và các journey không nằm trong bộ v1. Số trên 7 mẫu chỉ để biết hướng (39 lượt, dao động ±0,3 s TTFT, TSR đổi 1 ca là ±14 %).
- Bộ ẩn 41 kịch bản của BTC là thước cuối: overfit bộ v1 sẽ lộ ở đó.
- Mỗi lần chạy ghi vào `eval/runs/<ngày>-<tên>/` (`full.jsonl`, `baseline_no_memory.jsonl`, `report.json`, `report.md`, `*.log`), kèm commit để tái lập.
