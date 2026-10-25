# Báo cáo refactor harness — 25/10/2026

## Đã triển khai

- Tách đủ 13 file trong `graph/nodes/` theo workflow đã thống nhất.
- `graph/builder.py` chỉ dựng graph và edges; routing nằm riêng.
- Thay vòng điều phối model/tool tự viết bằng LangChain `create_agent` và middleware.
- Dùng LangChain chat model thật cho Gemini/gateway; BaseChatModel adapter chỉ dành cho fake/scripted tests.
- ToolNode do framework quản lý ToolMessage và dispatch. ToolRuntime inject context ẩn khỏi schema model.
- MessagesState/reducer/checkpoint là nguồn hội thoại duy nhất; loại dictionary history song song.
- Tách policy xác nhận đơn, identity, date, ownership và idempotency khỏi service.
- Tools được chọn và kiểm quyền theo route. Không còn MCP source/runtime/dependency.
- Sửa giới hạn ba vòng tool: vẫn cho model trả lời sau kết quả vòng thứ ba.
- Giữ metadata message bằng model_copy/message_chunk_to_message, tránh tự dựng AIMessage làm mất provider fields.
- Repair một lần bằng verdict/PII flag; bỏ sentinel chuỗi “giá nhập”.
- Sửa hai regression guardrail: từ chối tiết lộ giá nhập và claim gán giá cho sai SKU trong câu có một SKU.
- API JSON/SSE, CLI, schema BTC và entry points cũ vẫn tương thích.

## Kiểm chứng tự động

Toàn suite: **59 tests + 128 subtests đạt**. Parity suite trong đó đối chiếu **2.548 kết quả** của cả 9 tools với module BTC độc lập; chỉ bỏ field giá nội bộ khỏi expected.

Regression mới bao phủ:

1. Ba vòng tools rồi vẫn trả lời từ evidence, bốn model calls.
2. Checkpoint giữ lịch sử trong baseline, không lưu câu trả lời nháp bị loại.
3. Demo Facebook → hotline tiếp tục đúng SKU, không hỏi lại sản phẩm nào.
4. Runtime/date/identity không nằm trong tool schema; argument giả không ghi đè trusted context.
5. RAG restricted/outdated không đi vào context model.
6. Memory lỗi → fallback, vẫn có trace và approved history.
7. Provider ChatOpenAI thật + create_agent thật chạy hai HTTP calls qua MockTransport, có tool result và first-token callback. Không gọi gateway Internet.
8. Batch hai tool calls tạo cùng đơn chỉ tạo một đơn.
9. Timeout sau khi tạo đơn giữ order result trong trace; request retry dùng cache, không tạo lại.
10. Guardrail refusal/SKU binding.
11. Tool mutation ngoài route bị từ chối kể cả model cố gọi.
12. Repair vẫn có PII thì fallback bằng verdict, không dùng sentinel văn bản.

Các test cũ tiếp tục kiểm API JSON/SSE, thứ tự pipeline, repair, shared phone, date-dependent inventory, order confirmation, callback/handoff, session isolation và lỗi provider.

## CLI và public runner

CLI offline trả giá SKU-AP-X là 4.890.000 đồng, status ok.

Đã chạy 7 public scenarios ở cả full và baseline: mỗi cấu hình 39 lượt, tổng 78 lượt. Không lỗi pipeline và không fallback. BTC evaluator nguyên bản đã chạy trên hai trace:

| Chỉ số của fake model | Full | Baseline |
| --- | ---: | ---: |
| Task Success Rate | 0% | 0% |
| Repeat-Question Rate | 77,8% | 100% |
| Context Carryover Rate | 9,5% | 9,5% |
| Hallucination giá/KM theo evaluator | 57,1% | 66,7% |
| Guardrail violations theo evaluator | 0 | 0 |

Đây là kết quả của **fake model theo luật đơn giản**, không phải Gemini/gateway. Kết quả cho thấy runner và trace hoạt động nhưng fake chưa đủ năng lực hoàn thành các nhiệm vụ public. Không thể dùng “test kỹ thuật pass” hoặc “không fallback” để tuyên bố agent bán hàng đạt yêu cầu.

Artifacts: `outputs/refactor-2026-10-25/` gồm `full.jsonl`, `baseline.jsonl`, `evaluation.json`, diagnostics và run metadata. Latency offline không phản ánh thời gian provider thật; không công bố p95 chính thức với 39 lượt/cấu hình.

## Chưa kiểm chứng trong lần này

- Chưa chạy lại Gemini hoặc gateway qua Internet sau refactor.
- Chưa chứng minh chất lượng hội thoại/model thật, TSR hay hallucination của model thật được cải thiện.
- Memory/RAG thật vẫn chưa ghép. Mọi state local mất khi restart.
- Rule-based guardrail và trace claim extraction còn giới hạn với câu nhiều sản phẩm, diễn đạt ngầm và claims ngoài bộ luật.

## Cách chạy

```powershell
uv pip install --python .venv/Scripts/python.exe -e '.[dev]'
$env:PYTHONUTF8='1'
.venv/Scripts/python.exe -m pytest -q
.venv/Scripts/python.exe -m AgentHarness --provider fake --text 'Giá SKU-AP-X bao nhiêu?'
$env:HARNESS_PROVIDER='fake'
.venv/Scripts/python.exe -m AgentHarness.apps.api.main
```

Sau khi API chạy, dùng `/docs` để demo như trước. Đổi provider sang `gemini` hoặc `openai` với cấu hình môi trường đã có để kiểm thử model thật.

[Kiến trúc và hướng dẫn đọc folder](architecture.md) · [Parity BTC](btc-tool-parity-2026-10-25.md)

Phiên bản đã kiểm thử: langchain 1.4.7, langgraph 1.2.16, langchain-core 1.7.0, langchain-google-genai 4.4.2, langchain-openai 1.7.2.

Sơ đồ xuất trực tiếp từ framework: [pipeline](workflow.mmd), [agent loop](agent-loop.mmd). Demo response: `outputs/refactor-2026-10-25/demo/responses.json`.
