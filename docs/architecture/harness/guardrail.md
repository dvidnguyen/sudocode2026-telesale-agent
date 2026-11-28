# Guardrail: ba lớp kiểm câu trả lời

Guard là chỗ harness quyết định một câu của model có tới khách hay không. Code quyết, model chỉ chấm: luật nào code kiểm được chính xác (số tiền, ngày, đã gọi tool chưa) thì để code; nhận định cần hiểu nghĩa ("câu này có phải nhận định y tế không") thì hỏi Jev, lấy xác suất, và code vẫn là nơi quyết định.

| Lớp | Làm gì | Trạng thái |
|---|---|---|
| 1. Luật code | Kiểm từng câu và câu cuối, ~1 ms | Chạy, 9 luật |
| 2. Jev | Verify câu trả lời sau lượt; Approve tool trước khi chạy | Nối cả hai. `HARNESS_JUDGE=off\|shadow\|on`, mặc định `off`; đặt riêng bằng `HARNESS_JUDGE_VERIFY` / `HARNESS_JUDGE_APPROVE`. Cấu hình đang dùng (`config/runtime.json`): cả hai `on`, verify giữ câu rủi ro lại và chặn hứa không có tool, số chính sách / tương thích không có căn cứ, ý kiến y tế |
| 3. Đo | Ghi vào trace: `guard`, `judge`, `judge_tool` | Có trace, chưa có dashboard |

Spec từng checkpoint: `docs/specs/guard-route.md`, `guard-approve-tool.md`, `guard-verify.md`.

## Một lượt

```text
khách nói
  ├─ che PII, chuẩn hóa                   core/agent/pii.py, normalize.py
  ├─ retrieve: docs + version_note        core/knowledge/retriever.py, versions.py
  ├─ route: bộ tool, từ khóa chuyển máy   core/agent/router.py
  ├─ turn / agent: model trả lời, có thể gọi tool
  │     └─ approve: Jev chấm order__create, handoff__transfer, privacy__delete_data trước khi chạy
  ├─ guard lớp 1: luật code               core/agent/guard.py
  └─ stream → observe (Jev verify, nền) → trace
```

Khi lớp 1 thấy lỗi, câu bị xóa khỏi lịch sử, `guard_note` nói lỗi gì, `agent` viết lại một lần. Vẫn lỗi thì dùng câu cố định trong `guard.FALLBACK`. Khi stream, câu vi phạm không ra ngoài.

## Lớp 1: luật code (`core/agent/guard.py`)

| Luật | Bắt gì | Nguồn hợp lệ |
|---|---|---|
| `price` | Số tiền không có nguồn | Kết quả tool, lời khách, câu đã nói, Call Brief, docs; tổng, hiệu, bội số tới 10, tổng 3–4 món, phần trăm trong docs × số có nguồn; số làm tròn kèm "khoảng" trong 1 % |
| `warranty` | Số tháng bảo hành không có trong tool | `warranty_months` của catalog / quote, hoặc docs khi đã có dữ liệu tool |
| `reask` | Hỏi mở lại slot trong `must_not_ask` | Call Brief |
| `human` | Nhận là người thật | regex |
| `internal` | Lộ giá nhập, giá sàn, nhà cung cấp | regex |
| `stall` | Câu cuối chỉ là "em kiểm tra…" mà không gọi tool | Chỉ câu cuối; câu chờ trước tool call vẫn được nói |
| `unverified` | "Có bán / còn hàng" không có kết quả catalog / inventory; "tương thích" không có docs hay tool | ToolMessage `catalog__search` / `inventory__check`; docs. Chỉ bắt khi cụm từ được khẳng định |
| `internal_ask` | Khách hỏi giá nhập, giá sàn, biên mà câu trả lời không từ chối | regex câu khách và câu trả lời |
| PII | CCCD, STK còn sót | Che tại chỗ, không viết lại |

Thứ tự chọn câu fallback: `internal`, `internal_ask`, `human`, `unverified`, `price`, `warranty`, `reask`, `stall`.

Thêm một luật:
1. Thêm regex hoặc hàm vào `guard.py` và một dòng trong `problems()`.
2. Thêm `NOTES[kind]` (ghi chú cho lần viết lại) và `FALLBACK[kind]` (câu cố định).
3. Thêm test trong `core/agent/tests/test_guard.py`: một ca đúng, một ca sai, một ca dễ bắt nhầm.
4. Thêm dòng vào bảng trên.

Trước khi thêm, tự hỏi code có kiểm chính xác được luật này không. Nếu phải hiểu nghĩa thì đó là câu hỏi cho lớp 2.

## Lớp 2: Jev (`core/agent/judge/`)

Jev trả lời câu hỏi đóng về một `state` do code gửi và trả xác suất, 70–500 ms. Nguyên tắc:

- Một câu hỏi một nhận định quan sát được. Tách "có khẳng định" và "có trong bằng chứng" thành hai câu; code gộp lại.
- Ngày, số, so sánh, đếm thì để code, vì Jev đọc ngày như chữ.
- Mọi câu hỏi, ngưỡng (0.7 / 0.3) và `VERSION` nằm trong một file: `questions.py`.
- Lỗi API chỉ ghi lại, không chặn, và không tính là "no". `TYPESAFE_API_KEY` chỉ ở server.
- Rollout: shadow (ghi xác suất) → đặt ngưỡng từ dữ liệu → cắm cờ cho QA → chặn nhánh an toàn nhất.

| File | Việc |
|---|---|
| `questions.py` | Câu hỏi, criteria, ngưỡng. Nhóm VERIFY (8 câu), nhóm APPROVE (5 câu, ngưỡng 0.8 / 0.7 / 0.9) |
| `decide.py` | Bảng quyết định thuần code: `verify_decision`, `tool_decision`; `BLOCKING_TOOLS` là tool bị chặn khi `on` (hiện `handoff__transfer`) |
| `state.py` | Dựng state gửi Jev, không có địa chỉ hay SĐT |
| `client.py` | Gọi `jev-1.14.0`, timeout 3 s; lỗi API trả `{"error"}`, không làm hỏng lượt |

**Verify** chạy trong `observe` nền, sau khi câu trả lời đã gửi, nên không chạm TTFT. Kết quả vào `turn_notes[n]["judge"]` và trace `judge`. Chế độ `on` gắn event `judge:<finding>` vào `guard_events`; câu đã tới khách nên chỉ cờ.

**Approve** là node `approve` giữa `turn` / `agent` và `tools`, chỉ cho ba tool khó hoàn tác, đồng bộ ~300 ms. Shadow: tool luôn chạy. Chế độ `on`: tool bị từ chối và nằm trong `BLOCKING_TOOLS` thì message gọi tool bị xóa, `agent` viết lại; mỗi tool chỉ bị chặn một lần một lượt. Lỗi API thì tool chạy như thường.

Hiệu chuẩn: `eval/runners/run_judge_cases.py` với `eval/judge/verify_cases.json` (11) và `approve_cases.json` (14), đạt 25/25 ngày 2026-11-15. Shadow trên dev set: approve trùng nhãn 32/34 (handoff 5/5), verify cờ đúng 16/24 và 0/20 lượt sạch bị cờ nhầm. Báo cáo: `docs/eval/reports/2026-11-15/judge-shadow-dev-2026-11-15.md`.

## Lớp 3: đo

Trace mỗi lượt ghi `guard` (event lớp 1, cộng cờ `judge:<finding>` khi verify `on`), `_judge` (xác suất từng câu hỏi và quyết định verify) và `_judge_tool` (kết quả approve từng tool call). `run_rag_qa.py` và `run_scenarios.py` cũng ghi `guard`.

Số cần theo dõi: kích hoạt trên 100 lượt theo `kind`, tỷ lệ viết lại thành công, tỷ lệ fallback, false positive (QA đánh dấu ở trang Trace). Số chính thức vẫn là `guardrail_violations` của BTC: PII, chuyển máy thừa, nhận là người, pattern cấm.

Liên quan: [harness-graph.md](harness-graph.md), [../../plan-tracking/m1/c2-harness.md](../../plan-tracking/m1/c2-harness.md) (checklist guardrail), [../../eval/reports/2026-11-15/rag-answers-2026-11-15.md](../../eval/reports/2026-11-15/rag-answers-2026-11-15.md) (các ca dẫn tới luật mới).
