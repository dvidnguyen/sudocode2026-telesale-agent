# C.4 Đánh giá hệ thống — tình trạng và khung kế hoạch

> Tiêu chí 4 (15%): script đánh giá chạy được, tái lập được · bộ test đa phiên + ca khó · đủ 5 chỉ số M1 · có baseline không bộ nhớ · phân tích lỗi nghiêm túc. Đề: "Không có baseline → mất phần lớn hạng mục 4"; "số liệu không tái lập được bằng code → coi như không có".
> Cập nhật: 2026-11-07. **Làm sau khi xong C.2 và C.3.** File này ghi tình trạng và khung plan để khi bắt tay vào không phải rà lại.

**Đọc nhanh trong một phút**
- Hôm nay **0/5 chỉ số M1 tính được**: `run_eval.py` import `AgentHarness.run_eval` không tồn tại (đã xác minh), chưa có trace writer, chưa có bộ test riêng, chưa chạy baseline.
- Thứ BTC cần từ team chỉ là: `python run_eval.py --scenarios <dir> --config full|baseline_no_memory --out trace.jsonl` và file trace đúng `trace_log.schema.json`. Mọi con số do `eval/reference_eval.py` của BTC tính.
- Phần khó nhất của trace (`questions[]`, `claims[]`, `facts_used`, `memory_writes`) được làm ở C.1 mục B; C.4 chủ yếu là runner + ghi file + bộ test.

---

## Checklist M1 (yêu cầu đề ↔ đã làm)

Script và trace
- [ ] `python run_eval.py --scenarios <dir> --config full|baseline_no_memory --out trace.jsonl` chạy được (README phải ghi lệnh này — `BTC README` quy trình chấm chéo bước 1)
- [ ] Trace mỗi lượt đủ 11 field bắt buộc của `trace_log.schema.json`
- [ ] `questions[]` (slot, open / confirm) — C.1-B
- [ ] `claims[]` (field, value theo tên `ground_truth_facts`) — C.1-B
- [ ] `facts_used` (CCR) — C.1-B
- [ ] `memory_writes` (bắt buộc với kịch bản có `memory_expectation`) — C.1-B
- [ ] `latency.ttft_ms`, `latency.total_ms` đo tại ranh giới harness; `call_brief_latency_ms` ở lượt 1 của call_2/3
- [ ] `customer_input_mode`; nhận `customer_turns_asr` khi có
- [ ] Tên tool trong trace dạng `order.create` (harness dùng `order__create`, phải map)
- [x] Hai cấu hình: `CallAgent(memory_enabled=False)` = baseline — `app.py:63`; chưa có runner chạy cả hai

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
- [ ] Latency p50 / p95 trên ≥ 100 lượt, bỏ 3 lượt warm-up
- [ ] Bảng A.6 in từ script, baseline và hệ thống cùng model + tham số
- [ ] Phân tích ≥ 10 ca hệ thống làm sai (báo cáo)

Đã có để tái dùng
- [x] `eval/reports/rag_*`: Recall@3 / @5 theo `reference_eval.py --rag` cho 4 biến thể RAG (M2, nhưng đã có số)
- [x] `core/identity/bench`: 44 ca nhận diện

## Khung kế hoạch (chi tiết hóa khi tới lượt)

1. **Runner** `eval/runners/run_scenarios.py` (và `run_eval.py` gọi vào): với mỗi kịch bản, mỗi `call_n`: tính ngày (`call_date` hoặc cộng dồn `days_later`, call_1 mặc định 2026-10-15); `start_call(session, identity theo channel / channel_identity, on)`; lặp `customer_turns` (hoặc `customer_turns_asr`); `end_call`. `seed_history` nạp vào long-term memory trước call_1. Baseline: Postgres sạch mỗi kịch bản hoặc `memory_enabled=False`.
2. **Trace writer** `eval/runners/trace.py`: một dòng JSONL mỗi lượt từ checkpoint + `turn_notes` + `ConsolidateResult`; validate bằng `trace_log.schema.json` trước khi ghi.
3. **Bộ test riêng**: chọn 25 journey trong `data/dev` (ưu tiên `da_kenh_tiep_noi`, `khach_cu_quay_lai`, `hai_nguoi_chung_sdt`, `so_gia_roi_mua`), gán `must_not_ask` / `must_carry_over` / `success_if` / `ground_truth_facts` từ transcript và `generation_facts_json`; 5 ca khó theo 4 loại đề liệt kê. Script `eval/testsets/build_from_dev.py` để tái lập.
4. **Chạy hai cấu hình** trên 7 mẫu + 25 kịch bản riêng; `reference_eval.py --scenarios … --trace full.jsonl --baseline baseline.jsonl --out report.json`.
5. **Phân tích lỗi**: từ `report.json.failures` + `hallucination_rate.examples` + `guardrail_violations.examples`, viết ≥ 10 ca.
6. Thêm metric riêng nếu có công thức và script: tỷ lệ chuyển máy thừa (BTC khuyến khích), số lần gọi LLM / lượt, chi phí / cuộc (tiêu chí 7).

Phụ thuộc: C.1-B (extractor, `ConsolidateResult`), C.3 (MCP làm thay đổi cách khởi động server trong runner), C.2 mục 5 (stream để có TTFT thật; không có thì ghi TTFT = Total và nói rõ).
