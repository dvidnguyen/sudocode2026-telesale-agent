# Phase 1: Contracts

Schema dùng chung giữa các module. Đây là chỗ duy nhất cả team phụ thuộc vào, nên chốt sớm và đổi có kiểm soát.

**Version:** v0.1 (draft, chưa chốt)

## Nguyên tắc

- Schema BTC đã có thì **dùng nguyên**, không tự định nghĩa lại (copy vào `schemas/`, giữ tên file).
- Schema nội bộ viết dạng trung lập (JSON Schema), chưa gắn ngôn ngữ.
- Đổi field: thêm field optional thì bump minor; đổi/xoá field thì bump major và báo cả team.

## Danh sách cần chốt

| Contract | Nguồn | Producer → Consumer | Trạng thái |
|---|---|---|---|
| `call_event` | nội bộ | apps/api → harness | cần viết |
| `session_context` | nội bộ | harness ↔ memory, briefs | cần viết |
| `tool_call` / `tool_result` | BTC `schemas/tools.schema.json` | harness → tools | đã copy |
| `trace_log` | BTC `schemas/trace_log.schema.json` | harness → eval, console | đã copy |
| `call_brief` | BTC `schemas/call_brief.schema.json` | briefs → console | đã copy |
| `handoff_brief` | BTC `schemas/handoff_brief.schema.json` | briefs → tools (`handoff.transfer`) | đã copy |
| `retrieve_request` / `retrieve_result` | nội bộ | harness → rag | cần viết |
| `memory_read` / `memory_write` | nội bộ | harness → memory (qua mcp-memory) | cần viết |
| `guardrail_verdict` | nội bộ | guardrails → harness | cần viết |
| `llm_request` / `llm_result` | nội bộ | mọi module → llm | cần viết |

## Gợi ý field tối thiểu cho contract nội bộ

- **retrieve_result:** danh sách chunk (`chunk_id` dạng `[XX-nn]`, text, `version`, flags như restricted/outdated, score), `abstained`, `latency_ms`. Phải map được sang format `rag_results.json` của `eval/reference_eval.py --rag`.
- **memory_read:** theo layer (`working` / `episodic` / `semantic`), khoá theo customer + session, có `source_session_id` để truy vết.
- **memory_write:** fact, layer, nguồn (turn/tool), thời điểm, độ tin cậy.
- **call_event:** kênh, định danh kênh (phone/zalo/fb), thời điểm, nội dung turn.
- **guardrail_verdict:** pass/block/rewrite, lý do, field vi phạm (giá, promo, restricted, PII).
