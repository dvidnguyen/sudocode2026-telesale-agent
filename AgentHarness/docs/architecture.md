# Kiến trúc harness — LangGraph + LangChain

Cập nhật 25/10/2026. Code refactor đã chạy; memory và RAG vẫn là mock.

## Bản đơn giản hoá

Source dùng module trực tiếp, không còn các tầng `core/*/interface/impl/mock` hoặc file chỉ re-export. `llm/` chứa provider config. Ba folder ngang hàng `tools/`, `memory/`, `rag/` tách phần nghiệp vụ để ghép team; implementation hiện tại là `tools/btc.py`, `memory/mock.py`, `rag/mock.py`. `guardrails.py` và `briefs.py` chứa các hàm xử lý chung. Mỗi node vẫn giữ file riêng theo yêu cầu.

`build_graph()` trả graph đã compile; không cần lớp HarnessGraph bọc thêm. Mọi provider, kể cả fake cho test, đều có `.client`, nên service không cần nhánh đặc biệt nhận diện fake model. Memory/RAG sở hữu model và Protocol trong `memory/models.py`, `rag/models.py`; ToolPort và API models ở `contracts/models.py`. [Public API và hướng dẫn ghép module](modules.md).

`normalization.py` chỉ chuẩn hoá văn bản. `guardrails.py` kiểm PII, hành động và claims theo evidence, không làm ITN. `briefs.py` dựng brief qua các hàm riêng cho facts, lịch sử và sản phẩm. `service.py` giữ luồng `chat()` ngắn: đọc cache → chạy graph → tạo response → cache kết quả → ghi log → trả lời.

Kiểm chứng mới nhất có 86 tests + 128 subtests đạt. Các regression bao phủ lỗi review trước, memory event ordering, ngày hiệu lực RAG, quyền đơn hàng theo khách chung SĐT, callback opt-out và token đầu của tool call.

## Đọc source theo thứ tự này

1. `apps/bootstrap.py`: chọn Gemini/gateway/fake, tạo commerce và memory/RAG.
2. `service.py`: session lock, request idempotency, deadline, gọi graph và trả response.
3. `graph/builder.py`: nodes, edges và compile. Đây là bản đồ pipeline ngoài.
4. `graph/state.py`: dữ liệu checkpoint; `graph/context.py`: dependencies và dữ liệu runtime riêng tư.
5. `graph/nodes/`: mỗi bước có một file riêng.
6. `graph/agent.py`: tạo agent bằng `langchain.agents.create_agent` và đăng ký middleware.
7. `tools/policy.py`: kiểm quyền, thời gian callback, brief và xác nhận đơn trước khi gọi BTC.

## Workflow

```mermaid
flowchart TD
    A[normalize] --> B[input_guardrail]
    B --> C[identify_customer]
    C --> D[build_call_brief]
    D --> E[router]
    E --> F[orchestrator: invoke create_agent]
    subgraph Agent[LangChain quản lý vòng lặp]
        G[generate_answer: model middleware] -->|Tool calls| H[execute_tools: ToolRuntime + policy]
        H --> G
    end
    F --> G
    G -->|Draft cuối| I[output_guardrail]
    I -->|Pass| J[write_memory]
    I -->|Fail lần đầu| K[repair_answer]
    K --> I
    I -->|Vẫn fail| L[fallback]
    L --> J
    J --> M[write_trace]
```

`orchestrator.py` gọi agent một lần cho mỗi lượt. LangChain quản lý các lần gọi model, dispatch tools, ToolMessage và điều kiện lặp. `generate_answer.py` là middleware quanh model call thật; `execute_tools.py` cung cấp các tools để ToolNode của framework chạy. Hai file này thuộc vòng agent, không phải hai node giả để thêm tên bước vào graph ngoài.

Không có vòng `while` agent tự viết hoặc một node generate chỉ chuyển chuỗi.

## Trách nhiệm từng file node

| File trong `graph/nodes/` | Công việc |
| --- | --- |
| `normalize.py` | Unicode, teencode, tiền, SĐT, ngày; che dữ liệu trước khi checkpoint. |
| `input_guardrail.py` | Kiểm tra/redact tiếp và thêm HumanMessage đã xử lý vào lịch sử. |
| `identify_customer.py` | CRM theo metadata kênh; xác nhận tên khi chung SĐT. |
| `build_call_brief.py` | Đọc memory; dựng brief; kiểm giá/KM/tồn kho hiện hành cho sản phẩm cũ. |
| `router.py` | Chọn route bằng luật, nhận biết xác nhận của proposal đang chờ. |
| `orchestrator.py` | Dựng context gồm brief, memory, ngày và evidence; invoke agent. |
| `generate_answer.py` | Middleware model: lọc tools theo route, giới hạn vòng tool, đo thời gian, giữ metadata. |
| `execute_tools.py` | Tool bindings với runtime ẩn; serialize nghiệp vụ; lọc RAG restricted/outdated. |
| `output_guardrail.py` | Kiểm draft theo evidence và PII; trả verdict có kiểu. |
| `repair_answer.py` | Một lần gọi model để sửa; không cấp tools. |
| `fallback.py` | Câu fallback cố định và trạng thái rõ ràng. |
| `write_memory.py` | Ghi facts có nguồn; chỉ append câu trả lời được giao cho khách vào checkpoint. |
| `write_trace.py` | Chuyển kết quả lượt thành schema BTC. |

## State, memory và runtime

- `HarnessState` kế thừa `MessagesState`: reducer chuẩn của LangGraph quản lý messages.
- Checkpointer là nguồn hội thoại duy nhất, `thread_id=session_id`. Lượt mới reset evidence/counters nhưng không reset messages.
- Checkpoint chỉ chứa messages khách/agent đã xử lý. Draft hỏng và tool traffic của agent không được đưa vào lịch sử hội thoại chuẩn.
- Agent trong dùng `checkpointer=False`. Lịch sử được cấp từ graph ngoài; không có checkpointer thứ hai sở hữu hội thoại.
- Memory xuyên phiên qua MemoryPort riêng. Baseline tắt phần này nhưng giữ checkpoint trong phiên.
- `SessionRuntime` chỉ giữ binding, vault, proposal, xác minh khách và action idempotency; không chứa history messages.
- Context inject model, tools, memory, RAG và executor; không truyền toàn bộ service vào các node.
- Agent dùng `AgentTurnState`, reducer và `Command` cho evidence/RAG/counters. Native state stream cung cấp tiến độ. Runtime chỉ giữ completion journal đã che PII cho recovery khi batch bị huỷ trước lúc ToolNode commit; journal không làm nguồn dữ liệu của lượt chạy bình thường.
- InMemorySaver và MockMemory đều mất dữ liệu khi process khởi động lại.

## Tools và lỗi

Commerce import trực tiếp file BTC không sửa. Không còn MCP server/client/stdio hoặc dependency MCP trong runtime. LangChain tool names dùng alias `pricing__get_quote`; trace giữ `pricing.get_quote`.

Tool schema cấp cho model không chứa identity, ngày nghiệp vụ hoặc `runtime`. `ToolRuntime` được framework inject; policy thêm trusted identity/ngày và kiểm quyền. Route quyết định cả tools model nhìn thấy lẫn quyền thực thi.

Tối đa ba vòng tool, sau đó model vẫn có một lần tổng hợp không cấp tools. Nếu model vẫn yêu cầu tool thì fallback; không thực thi vòng thứ tư.

Tác vụ ghi được serialize; các tool calls giống nhau trong cùng request được deduplicate. Deadline không replay graph/tools. Kết quả tool đã hoàn thành trước timeout được giữ trong trace. Lỗi memory được báo fallback thay vì trả ok im lặng.

Sau graph timeout, bước ghi memory fallback có timeout riêng tối đa 100 ms (hoặc bằng deadline nếu deadline nhỏ hơn). Checkpoint recovery hiện dùng InMemorySaver. Response được cache trước ghi trace/diagnostics; lỗi file I/O phát warning, không thực thi lại nghiệp vụ. Luật xác nhận đơn từ chối phủ định và câu trả lời có điều kiện; handoff được ưu tiên hơn proposal đang chờ.

SSE chỉ phát stage/brief trước khi duyệt; chỉ gửi answer sau guardrail. `provider_first_token_ms` đo bằng callback nếu provider phát token, có thể null. TTFT của answer đã duyệt gồm cả thời gian kiểm guardrail.

## Tương thích và giới hạn

API/CLI và schema BTC được giữ. Source không còn đường import `AgentHarness.core`; client Python nội bộ dùng các module trực tiếp hiện tại. Các ghi chú demo cũ được giữ ở `original-demo-walkthrough.md`.

Guardrail vẫn là bộ luật có phạm vi giới hạn, chưa phải bộ kiểm chứng mọi claim ngôn ngữ tự nhiên. Fake model là fixture cho kiểm thử, chưa giải được các nhiệm vụ bán hàng trong public evaluation. Xem báo cáo refactor để phân biệt test kỹ thuật và chất lượng agent thật.

## Tài liệu framework đã đối chiếu

- [LangChain Agents](https://docs.langchain.com/oss/python/langchain/agents)
- [Custom middleware](https://docs.langchain.com/oss/python/langchain/middleware/custom)
- [Tools và runtime injection](https://docs.langchain.com/oss/python/langchain/tools)
- [LangGraph Graph API](https://docs.langchain.com/oss/python/langgraph/graph-api)
- [Persistence](https://docs.langchain.com/oss/python/langgraph/persistence)
