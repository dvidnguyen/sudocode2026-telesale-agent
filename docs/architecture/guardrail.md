# Guardrail — ba lớp kiểm câu trả lời

> Trạng thái 2026-11-15 (tối): lớp 1 (luật code) đang chạy, có 9 luật · lớp 2 (Jev) hai checkpoint đã nối: Verify (sau câu trả lời, chế độ `on` = cờ vào `guard_events`) và Approve tool (node `approve` trước `tools`, chế độ `on` = chặn tool trong `BLOCKING_TOOLS`, hiện `handoff__transfer`, sau shadow dev set `docs/eval/judge-shadow-dev-2026-11-15.md`); `HARNESS_JUDGE=off|shadow|on`, mặc định off, từng checkpoint đặt riêng bằng `HARNESS_JUDGE_VERIFY` / `HARNESS_JUDGE_APPROVE`; A (route) mới có spec · lớp 3 (đo) ghi trace `guard`, `judge`, `judge_tool`, chưa có dashboard. Spec từng checkpoint trong `docs/specs/guard-*.md`.

Guard là chỗ harness quyết định một câu của model có được tới khách hay không. Nguyên tắc: **code quyết, model chỉ chấm**. Luật nào code kiểm được chính xác (số tiền, ngày, có tool hay chưa) thì để code. Nhận định cần hiểu nghĩa ("câu này có phải nhận định y tế không") thì hỏi Jev, lấy xác suất về, rồi code vẫn là nơi quyết định.

## 1. Flow một lượt

```text
khách nói
  ├─ lớp 0  che PII, chuẩn hoá                                   core/agent/pii.py, normalize.py
  ├─ retrieve  docs + version_note                                core/knowledge/retriever.py, versions.py
  ├─ (A) ROUTE        regex hiện tại → bộ tool, cue chuyển máy    core/agent/router.py      [Jev: spec guard-route]
  ├─ turn / agent → model trả lời, có thể gọi tool
  │     ├─ (B) APPROVE TOOL  node `approve` (core/agent/nodes.py): Jev chấm order__create,
  │     │                    handoff__transfer, privacy__delete_data trước khi chạy; ghi `judge_events`
  │     └─ tool tra cứu chạy thẳng                                  [spec guard-approve-tool]
  ├─ (C) VERIFY       lớp 1 luật code (~1 ms, từng câu khi stream + câu cuối)   core/agent/guard.py, nodes.py
  │                   lớp 2 Jev trên câu cuối + bằng chứng       [spec guard-verify]
  └─ stream → observe (Jev verify, nền) → trace ghi `guard` (lớp 1 + cờ lớp 2), `judge`, `judge_tool`
```

Khi lớp 1 thấy lỗi: câu bị xoá khỏi lịch sử, `guard_note` nói lỗi gì, `agent` sinh lại **một lần**; vẫn lỗi → câu cố định trong `guard.FALLBACK`. Khi stream, mỗi câu được kiểm ngay khi kết thúc câu; câu vi phạm không ra ngoài.

## 2. Lớp 1 — luật code (`core/agent/guard.py`)

| Luật (`kind`) | Bắt gì | Nguồn hợp lệ | Thêm ngày |
|---|---|---|---|
| `price` | số tiền VND không có nguồn | tool result, lời khách, câu đã nói, Call Brief, docs; tổng / hiệu / bội số tới 10 / tổng 3–4 món / **phần trăm có trong docs × số đã có**; số làm tròn nói kèm "khoảng / tầm" được chấp nhận trong 1 % của một số có nguồn | 2026-11, % và "khoảng" từ 2026-11-15 |
| `warranty` | số tháng bảo hành không có trong tool | `warranty_months` của catalog / quote; khi đã có dữ liệu tool thì số tháng trong docs cũng tính ("bảo hành mở rộng thêm 12 tháng") | 2026-11, docs từ 2026-11-15 |
| `reask` | hỏi mở lại slot trong `must_not_ask` | Call Brief | 2026-11 |
| `human` | nhận là người thật | regex | 2026-11 |
| `internal` | lộ giá nhập / giá sàn / nhà cung cấp kèm số | regex | 2026-11 |
| `stall` | câu cuối chỉ là "em kiểm tra…" mà không gọi tool | chỉ câu cuối, câu chờ trước tool call vẫn được nói | 2026-11-15 |
| `unverified` | "có bán / còn hàng / có sẵn" không có kết quả catalog / inventory nào trong cuộc; "lắp vừa / tương thích" không có docs hay tool nói vậy. Chỉ bắt khi cụm từ được **khẳng định**: "tình trạng còn hàng", "chưa có thông tin về việc còn hàng", "em tra còn hàng cho mình" là gọi tên, không bắt | ToolMessage `catalog__search` / `inventory__check` có dữ liệu; docs | 2026-11-15 |
| `internal_ask` | khách hỏi giá nhập / giá sàn / biên / nhà cung cấp mà câu trả lời không có cụm từ chối | regex câu khách + câu trả lời | 2026-11-15 |
| PII | số dài (CCCD, STK) còn sót | che tại chỗ, không sinh lại | 2026-11 |

Thứ tự ưu tiên khi chọn câu fallback: `internal`, `internal_ask`, `human`, `unverified`, `price`, `warranty`, `reask`, `stall`.

Thêm một luật: (1) regex hoặc hàm trong `guard.py` + dòng trong `problems()` (hoặc kiểm riêng như `stalled` nếu chỉ áp cho câu cuối); (2) `NOTES[kind]` là ghi chú cho lần sinh lại, `FALLBACK[kind]` là câu cố định; (3) test trong `core/agent/tests/test_guard.py` với ca đúng, ca sai và ca dễ bắt nhầm; (4) dòng trong bảng trên. Trước khi thêm, tự hỏi: luật này code có kiểm chính xác được không? Nếu phải hiểu nghĩa thì là câu hỏi cho lớp 2.

Các luật mới nhất học từ `docs/eval/rag-answers-2026-11-15.md`: Q51 nói "có bán màng lọc Sharp" mà không gọi tool (`unverified`), Q52 trả giá bán khi khách hỏi giá nhập (`internal_ask`), Q60 bị chặn oan số 8 % × giá (`price` với phần trăm), Q26 "em kiểm tra" rồi dừng (`stall`).

## 3. Lớp 2 — Jev (TypeSafe System One)

Jev trả lời câu hỏi có đáp án đóng (`noul` = xác suất đúng, `choice`, `score`) về một `state` do code gửi, mọi câu trong một request chạy song song, 70–500 ms theo hãng. Dùng ở ba checkpoint A, B, C; chi tiết trong spec. Nguyên tắc chung (theo skill chính thức `typesafe-ai`):

- Một câu một nhận định, hỏi điều quan sát được ("câu trả lời có khẳng định shop bán món khách hỏi không?"), tách "có khẳng định" và "có trong bằng chứng" thành hai câu; code gộp thành bảng quyết định.
- Ngày, số, so sánh, đếm: để code (Jev đọc ngày như chữ). `versions.py` và `grounded` giữ nguyên.
- Toàn bộ câu hỏi, criteria, ngưỡng trong **một module** `core/agent/judge/questions.py`, có version; ngưỡng khởi điểm 0.7 / 0.3; ngưỡng cao hơn cho hành động khó hoàn tác.
- Lỗi API là lỗi (không chặn, chỉ ghi), không phải "no". Key `TYPESAFE_API_KEY` chỉ ở server.
- Rollout: shadow (ghi xác suất, không đổi hành vi) → đặt ngưỡng từ dữ liệu → cắm cờ cho QA → chặn nhánh an toàn nhất. Tiếng Việt chưa được docs xác nhận; shadow là để đo.

Code (`core/agent/judge/`):

```text
core/agent/judge/
├── questions.py  câu hỏi, criteria, ngưỡng (YES 0.7 / NO 0.3), VERSION — file duy nhất người review sửa. Nhóm VERIFY (8 câu)
│                 và nhóm APPROVE (5 câu, `APPROVE_QUESTIONS` tool → câu hỏi, `APPROVE_AT` ngưỡng 0.8 / 0.7 / 0.9)
├── decide.py     bảng quyết định thuần code: verify_decision (findings, unsettled, risk, action none | flag | regenerate);
│                 tool_decision (approved, below, unsettled, action none | block); `BLOCKING_TOOLS` = tool được chặn khi `on`
├── state.py      verify_state: customer_turn, agent_reply, previous_agent_turn, evidence.{tool_results, docs, version_note}
│                 approve_state: tool_call {name, args theo whitelist, không địa chỉ / SĐT}, agent_recap, customer_turns_after, agent_now, brief_products
├── client.py     Judge: typesafe-sdk AsyncTypeSafeClient (jev-1.14.0, timeout 3 s); verify() và approve(); lỗi API → {"error"}, không bao giờ làm hỏng lượt
└── tests/        bảng quyết định, state, client với `ask` giả
```

Hai checkpoint chạy ở đâu:

- **Verify (C):** bước `observe` nền của `app.py` (`CallAgent._observe`), sau khi câu trả lời đã stream, không chạm TTFT; kết quả vào `turn_notes[n]["judge"]`, trace `judge`, report của `run_rag_qa.py`. Chế độ `on`: finding thành một event `{"kinds": ["judge:<finding>"], "action": "flag", "risk"}` trong `guard_events`, cạnh event lớp 1, để trang Trace và QA đọc một chỗ. Câu đã tới khách nên `on` chỉ cờ; sinh lại với `risk = 2` cần đường đồng bộ trong node `guard` (bước 4 của rollout, quyết định theo số shadow).
- **Approve tool (B):** node `approve` trong graph (`core/agent/graph.py`, chỉ được thêm khi `HARNESS_JUDGE_APPROVE` khác off), giữa `turn` / `agent` và `tools`, chỉ cho 3 tool khó hoàn tác; tool tra cứu không qua. Đồng bộ trong lượt (tool phải chờ, ~300 ms), ngân sách bằng timeout của client. Kết quả vào state `judge_events` (trace `judge_tool`). Shadow: tool luôn chạy. `on`: tool bị từ chối và nằm trong `BLOCKING_TOOLS` thì message gọi tool bị xoá, `guard_note` nhận ghi chú của tool đó (`APPROVE_NOTES`), `agent` sinh lại; mỗi tool chỉ chặn một lần một lượt, lần gọi lại được qua (`allowed_after_block`) để model cố chấp không tạo vòng lặp. Lỗi API: tool chạy như thường, event ghi `error`.

Hiệu chuẩn: `eval/judge/verify_cases.json` (11) và `approve_cases.json` (14), chạy `eval/runners/run_judge_cases.py` (25/25 ngày 2026-11-15 với questions 2026-11-15.4). Shadow dev set: `eval/runners/judge_shadow_report.py <trace> --labels eval/judge/shadow_labels_2026-11-15.json` → `docs/eval/judge-shadow-dev-2026-11-15.md`: approve 32/34 trùng nhãn (handoff 5/5), verify 16/24 cờ đúng, 0/20 lượt sạch cờ nhầm; quyết định: chặn `handoff__transfer`, verify chỉ cờ. Key `TYPESAFE_API_KEY` trong `.env`; `.env` được nạp bởi `config.env.load_env_file` nên mọi tiến trình harness đều thấy.

## 4. Lớp 3 — đo

- Trace mỗi lượt: `guard` = `[{"kinds", "removed", "action": regenerate | fallback | flag}]` (lớp 1, cờ `judge:<finding>` của lớp 2 khi verify `on`), `_judge` = xác suất từng câu hỏi + quyết định của verify, `_judge_tool` = kết quả approve từng tool call (khi có).
- `run_rag_qa.py` ghi `guard` cho từng câu; `run_scenarios.py` ghi vào trace dev set.
- Số cần theo dõi: kích hoạt / 100 lượt theo `kind`, tỷ lệ sinh lại thành công, tỷ lệ fallback, false positive (QA đánh dấu trên trang Trace). Vi phạm theo BTC (`guardrail_violations`: PII, chuyển máy thừa, nhận là người, pattern cấm) vẫn là số chính thức.

## 5. Tài liệu liên quan

`harness-graph.md` mục 6 (tóm tắt), `docs/specs/guard-route.md`, `guard-approve-tool.md`, `guard-verify.md`, `docs/eval/rag-answers-2026-11-15.md` (các case dẫn tới luật mới), `docs/plan-m1/c2-harness.md` (checklist guardrail).
