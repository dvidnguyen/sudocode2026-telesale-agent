# Đóng gói và ghép module

## Public API

```python
from AgentHarness import ChatRequest, create_service

async with create_service(provider="deepseek") as harness:
    response = await harness.chat(ChatRequest(
        session_id="demo", channel="hotline", channel_identity="0984726714",
        call_date="2026-10-15", text="Giá SKU-AP-X bao nhiêu?",
    ))
```

API HTTP và CLI giữ nguyên. `apps/bootstrap.py` là nơi chọn implementation. Team có thể truyền `memory=...`, `rag=...`, `tools=...` vào `create_service()`; mỗi implementation đáp ứng Protocol và JSON schema của module tương ứng. Không cần sửa node để đổi backend đúng contract.

## Module sở hữu dữ liệu của mình

| Module | Contract | Implementation hiện tại |
| --- | --- | --- |
| Memory | `memory/models.py` | `memory/mock.py` |
| RAG | `rag/models.py` | `rag/mock.py`, dữ liệu `rag/fixtures.json` |
| Commerce | `contracts/models.py::ToolPort`, schemas BTC | `tools/btc.py`; policy ở `tools/policy.py` |
| API | `contracts/models.py::ChatRequest/ChatResponse` | `apps/api/main.py` |

Schema được xuất bằng `python -m AgentHarness.contracts.export_schemas`. Schema BTC gốc không bị ghi đè. Schema nội bộ vẫn là draft cần thống nhất với team trước khi ghép backend thật.

## Memory

`read(customer_id, session_id, cross_session)` trả JSON đúng `MemoryResult`: `facts`, `sessions`, `mock`. Mỗi fact giữ `source`, `source_kind`, `source_session_id`, ngày nghiệp vụ `on`, ID event, thứ tự event và thời điểm ghi. Không bỏ trường provenance khi validate/serialize.

`write(...)` nhận events và messages đã xử lý PII. Events có thao tác `set`, `supersede`, `delete`. Caller có thể cấp `event_id`; mock tạo ID ổn định từ payload và request metadata nếu chưa có. Ghi lại cùng event không append trùng; dùng lại ID với nội dung khác trả `event_id_conflict`. Response thành công phải có `ok=true`, `count>=0`.

Mock kiểm toàn bộ batch trước khi cập nhật, tạo thứ tự event ở backend và đọc facts theo thứ tự đó, kể cả hai session cập nhật xen kẽ. Thứ tự này là thứ tự tiếp nhận trong process; không phải hệ thống truy vấn lịch sử theo thời gian. `on` là ngày cuộc gọi mô phỏng, không phải thời gian commit.

`end_session(session_id)` trả `ok=true`, `closed>=0`. Nếu backend báo lỗi, harness không đánh dấu session đã đóng. Mock chỉ lưu RAM và tóm tắt vài messages cuối; không triển khai semantic search hay memory consolidation.

## RAG

`retrieve(query, on)` trả JSON đúng `RetrieveResult`. Mỗi chunk có `chunk_id`, `text`, `source`, `version`, `valid_from`, `valid_to`, `restricted`, `outdated`. Khoảng hiệu lực sai bị từ chối. Điểm confidence/score mới cần được thống nhất trong schema thay vì tự thêm ở một phía.

Harness validate result rồi gọi `usable(on)` trước khi đưa vào model. Nó tôn trọng `abstained`, chặn restricted/outdated và kiểm khoảng hiệu lực bằng ngày yêu cầu. Query không có evidence hợp lệ phải abstain. Fixtures dùng ID `MOCK-*` và nguồn `fixture://`, không giả làm kết quả retrieval được chấm bằng QA BTC.

Fixture JSON được đóng trong wheel và đọc bằng `importlib.resources`, nên không phụ thuộc thư mục chạy. RAG thật của team vẫn chưa được ghép.

## Áp dụng LangChain/LangGraph

Agent dùng `create_agent`; tool trả `Command` chứa ToolMessage và state update. `AgentTurnState` dùng reducer để ghép evidence/RAG/errors của các tools. Counters được cập nhật qua middleware state. Raw identity, vault, action idempotency và telemetry ở runtime riêng tư.

Orchestrator đọc native stream `values`. Runtime có completion journal chỉ dùng cho recovery: kết quả tool được ghi đồng bộ vào journal trước khi ToolNode commit cả batch, tránh mất kết quả khi batch bị huỷ trước lúc stream consumer đọc event. Lượt chạy bình thường lấy evidence từ AgentTurnState. Snapshot/journal đã che PII và không bền vững qua restart; không thay thế checkpoint hoặc transaction log của backend thật. Agent không bật checkpointer riêng; checkpoint hội thoại vẫn thuộc graph ngoài.

Nguồn đã áp dụng: [Tools và Command](https://docs.langchain.com/oss/python/langchain/tools), [middleware](https://docs.langchain.com/oss/python/langchain/middleware/custom), [LangGraph workflow](https://docs.langchain.com/oss/python/langgraph/thinking-in-langgraph), [persistence](https://docs.langchain.com/oss/python/langgraph/persistence).

## Build và cài

Từ repo root:

```powershell
uv pip install --python .venv/Scripts/python.exe -e '.[dev]'
.venv/Scripts/python.exe -m pytest -q
uv build --out-dir outputs/package
```

`uv build` tạo sdist, sau đó tạo wheel từ sdist sạch. Distribution chung của repo chứa AgentHarness và simulator; tests và `.env` không được đưa vào wheel. Package có JSON schemas và RAG fixtures.

Tools BTC là đầu vào ngoài package. Khi cài wheel ở máy/thư mục khác:

```powershell
$env:BTC_DATA_DIR='D:\sudocode2026-telesale-agent\BTC-Data-Vong1-TEAMS'
$env:HARNESS_PROVIDER='deepseek'
# Cấp DeepseekKey hoặc DEEPSEEK_API_KEY qua môi trường của máy chạy.
harness-chat --provider deepseek
```

## Kiểm chứng 25/10/2026

- 86 tests + 128 subtests đạt; trong đó parity kiểm 2.548 kết quả tools BTC.
- Kiểm event ordering/deduplication, provenance roundtrip, schema và write receipts, ngày hiệu lực RAG, custom module injection, reducer/Command, timeout giữa batch, shared-phone ownership, callback opt-out và token đầu của tool call.
- Wheel đã cài vào thư mục tạm, import từ bản cài thật và chạy ngoài repo bằng fake model; có fixtures/schemas, không chứa tests hoặc `.env`.
- Runner full offline chạy 7 scenarios/39 lượt, không lỗi pipeline. Đây không phải kết luận TSR của model thật.
- DeepSeek thật: tra giá `ok` trong 2.396 ms; hỏi policy qua RAG mock `ok` trong 2.151 ms. Artifacts ở `outputs/maintainability-2026-10-25/live/`. Chưa chạy full benchmark DeepSeek sau thay đổi.
- Build artifacts ở `outputs/package-2026-10-25/`, gồm wheel, sdist và `verification.json`.
