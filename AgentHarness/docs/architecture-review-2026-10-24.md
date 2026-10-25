# Review harness và thiết kế refactor

Ngày review: 2026-10-24. Nội dung bên dưới là review lịch sử. Refactor đã triển khai ngày 25/10/2026; xem [kiến trúc hiện tại](architecture.md) và [báo cáo](refactor-report-2026-10-25.md).

## Cập nhật theo yêu cầu ngày 2026-10-25

- Bỏ yêu cầu MCP trong thiết kế đích: commerce dùng LangChain tools gọi BTC trực tiếp; memory mock là class local. Bootstrap đã chuyển sang cách này. Các đề cập MCP bên dưới mô tả review ngày 24 và không còn là quyết định cho thiết kế đích.
- Dùng `create_agent` cho vòng model/tool bên trong pipeline LangGraph. Không duy trì thêm một vòng model/tool tự viết song song. Policies kiểm identity, xác nhận đơn, giới hạn và timeout vẫn bắt buộc.
- Mỗi node ngoài vòng agent có file riêng trong `graph/nodes/`; `builder.py` chỉ khai báo graph. Vòng agent đảm nhiệm lập kế hoạch, gọi tool và sinh đáp án; không cần node generate giả hoặc thêm một LLM call chỉ để đủ tên bước.
- Nguồn: [LangChain Agents](https://docs.langchain.com/oss/python/langchain/agents). Trang này hỗ trợ truyền Python callables/LangChain tools trực tiếp cho agent; không yêu cầu MCP.
- Sau thay đổi local tools, phần chuyển sang `create_agent`, tách node và thống nhất checkpoint đã được triển khai; xem báo cáo refactor hiện tại.

## 1. Kết luận

Code hiện tại có sử dụng LangGraph `StateGraph`, checkpointer và LangChain messages/model integrations. Vấn đề là tự viết thêm quá nhiều cơ chế điều phối, lưu hội thoại và chuyển đổi tool quanh framework. Việc có import framework chưa làm kiến trúc rõ trách nhiệm.

Các phần có thể giữ: schema BTC, MCP bọc tools BTC, interface memory/RAG, API contract, request idempotency và khóa session. Các phần cần thiết kế lại: state, runtime context, vòng model/tool, quản lý lịch sử, policies và observability.

## 2. Findings có bằng chứng

| Mức | Vị trí hiện tại | Vấn đề và ảnh hưởng |
| --- | --- | --- |
| P1 | `core/harness/impl/graph.py`, `orchestrator` | Kiểm tra `rounds >= max_rounds` trước khi gọi model. Sau vòng tool thứ ba, model không được đọc kết quả để trả lời, hệ thống fallback ngay. Giới hạn cần áp dụng cho việc thực thi thêm tool; vẫn phải cho phép tổng hợp câu trả lời từ evidence đã có. |
| P1 | `core/guardrails/impl/safety.py`, `extract_claims` / `check_output` | Claim giá chưa gắn SKU. Probe dùng evidence giá SKU-AP-X nhưng câu trả lời nói SKU-AP-Y cùng giá vẫn PASS. Có thể trả sai sản phẩm dù số tiền khớp. |
| P2 | `core/guardrails/impl/safety.py`, `check_output` | Denylist không hiểu phủ định: “Em không thể cung cấp giá nhập.” bị yêu cầu rewrite. Guardrail đang chặn cả câu từ chối hợp lệ. |
| P2 | `core/harness/impl/service.py`, `chat`; `graph.py`, `router` / `write_memory` | Lịch sử nằm cả ở checkpoint lẫn `self.sessions`. Mỗi request khởi tạo `messages=[]`, sau đó dựng lại từ dictionary riêng. Checkpoint không thực sự sở hữu conversation continuity. |
| P2 | `core/harness/impl/graph.py`, `TurnContext`; `service.py`, `execute` | Context chứa toàn bộ service và mutable session. Nodes vừa cập nhật graph state vừa sửa dữ liệu bên ngoài; khó hiểu trạng thái thật khi lỗi, resume hoặc test từng node. Service kiêm orchestration, tool policies, lifecycle, persistence và response assembly. |
| P2 | `core/harness/impl/graph.py`, `generate` / `repair` | `generate` không gọi model, chỉ chọn chuỗi có sẵn. `repair` dùng chuỗi “giá nhập” làm sentinel để ép guardrail fail. Tên node không thể hiện đúng việc làm; trạng thái lỗi cần biểu diễn bằng kiểu dữ liệu. |
| P2 | `core/llm/mock/fake.py`; test cross-channel | Fake model chỉ xem một phần message/tool result, không dùng Call Brief để tiếp nối cuộc gọi. Vì thế brief nhận ra Hoa nhưng answer vẫn hỏi sản phẩm nào. Test hiện tại cần kiểm tra cả câu trả lời, thay vì chỉ facts trong brief. Đây là kết luận về fake implementation; chưa chứng minh model thật có cùng nguyên nhân. |
| P2 | `core/llm/impl/`; `graph.py`, `orchestrator` | Tự dựng lại AIMessage từ content/tool_calls làm mất các trường khác của message gốc. Nên giữ message chuẩn và metadata của provider; chỉ biến đổi phần cần thiết theo policy rõ ràng. |

Hai probe guardrail ở trên đã chạy trực tiếp bằng Python local, không gọi provider. Review này không chạy lại toàn bộ test hay live benchmark.

## 3. Cơ sở từ tài liệu chính thức

- LangGraph hướng dẫn tách workflow thành các node có nhiệm vụ cụ thể, nối qua state và quyết định chuyển nhánh. Dùng nguyên tắc này để tách xử lý dữ liệu, LLM và hành động nghiệp vụ. [Thinking in LangGraph](https://docs.langchain.com/oss/python/langgraph/thinking-in-langgraph)
- Graph API có reducer cho messages và runtime context. Dùng `MessagesState`/`add_messages` cho hội thoại, nodes trả state update; dependencies được inject qua context. [Graph API](https://docs.langchain.com/oss/python/langgraph/graph-api)
- Checkpointer dành cho state theo thread; store dành cho dữ liệu xuyên thread. Trong dự án này, memory khách hàng vẫn đi qua interface của team. [Persistence](https://docs.langchain.com/oss/python/langgraph/persistence)
- LangChain cung cấp model interface thống nhất, tool calling và structured output. Không cần tự tạo giao thức `.reply()` khác nhau cho từng provider. [Models](https://docs.langchain.com/oss/python/langchain/models)
- Tool có schema, mô tả và runtime injection. Identity, quyền thao tác và ngày nghiệp vụ phải do hệ thống cấp, không tin arguments do model tự đưa vào. [Tools](https://docs.langchain.com/oss/python/langchain/tools)
- LangGraph có `ToolNode` để chạy tools trong vòng model/tool. Chọn explicit graph vì bài yêu cầu pipeline cố định, với vòng agent bên trong. [Workflows and agents](https://docs.langchain.com/oss/python/langgraph/workflows-agents)

Lưu ý phiên bản: tài liệu MCP hiện tại giới thiệu `langchain.mcp.MCPAdapter`, yêu cầu `langchain[mcp]>=1.4.0` và còn beta. Repo hiện dùng MCP SDK riêng. Trước khi chọn adapter cần kiểm tra compatibility và session lifecycle; không thay dependency chỉ vì ví dụ mới. Commerce mock giữ orders/callbacks trong process nên phải giữ kết nối/server state ổn định. [MCP](https://docs.langchain.com/oss/python/langchain/mcp)

## 4. Kiến trúc đề xuất

### Workflow

```mermaid
flowchart TD
    A[Normalize] --> B[Input guardrail]
    B --> C[Identify customer]
    C --> D[Read memory and build brief]
    D --> E[Route and select allowed tools]
    E --> F[Agent: plan or generate answer]
    F -->|Tool calls within budget| G[Validate business policies]
    G --> H[ToolNode: commerce or RAG]
    H --> F
    F -->|Draft answer| I[Output guardrail]
    I -->|Pass| J[Write memory]
    I -->|First failure| K[Repair without tools]
    K --> I
    I -->|Second failure| L[Safe fallback]
    L --> J
    J --> M[Export BTC trace]
```

Lập kế hoạch, gọi tool và sinh câu trả lời là các pha của cùng vòng agent. Model node trả tool calls hoặc draft; không thêm node mang tên generate nhưng chỉ chuyển chuỗi. Nếu cần bước generation riêng cho việc đo lường, node đó phải thực sự gọi model và phải tính thêm latency.

Sau ba vòng tool, chuyển model sang chế độ trả lời không dùng tools. Nếu thiếu evidence thì hỏi làm rõ hoặc abstain; không được suy diễn. Deadline vẫn áp dụng cho toàn lượt.

### Ranh giới trách nhiệm

| Thành phần | Trách nhiệm |
| --- | --- |
| API / CLI | Parse request, gọi application service, serialize response/SSE. |
| Application service | Khóa session, request idempotency, deadline, invoke graph. Không chứa logic từng tool. |
| Graph | Nodes, edges, per-turn state và conversation state. |
| Model factory / prompts | Tạo Gemini hoặc compatible chat model; bind tools; prompt có version. |
| Tools / policies | Tool schema, trusted argument injection, confirmation, ownership, idempotency và MCP lifecycle. |
| Memory / RAG | Ports để ghép module team; mock và implementation thật cùng contract. |
| Guardrails | PII, restricted data, action claims, evidence matching và verdict có kiểu. |
| Observability | Node events, latency, provider metadata, chuyển evidence sang trace BTC. |

### State và runtime

- Một nguồn lịch sử: graph messages với reducer và checkpointer, `thread_id=session_id`. Request tiếp theo chỉ thêm message mới; reset riêng counters/evidence/verdict của lượt.
- Messages cần giữ đúng cặp AI tool call và ToolMessage, cùng metadata cần thiết. Prompt context được dựng từ state tại thời điểm gọi model.
- State có kiểu cho identity đã xử lý, Call Brief, route, evidence, draft, verdict, counters và errors. Không dùng dictionary tự do cho mọi trường.
- Context chứa dependencies và metadata bất biến của request; không truyền cả service vào node. Vault PII là dependency runtime có phạm vi và lifecycle rõ ràng; raw identifiers không vào checkpoint/trace.
- Memory xuyên phiên vẫn qua MemoryPort. Baseline chỉ tắt phần này; checkpoint hội thoại trong phiên vẫn hoạt động.
- Session registry chỉ giữ lifecycle/binding/lock, không giữ bản sao conversation history.

### Model và tools

- Dùng chat model interface chuẩn, `bind_tools`, `ainvoke`/`astream`; giữ nguyên AIMessage và tool call IDs. Factory chỉ xử lý config/provider.
- Dùng LangChain tools có schema rõ, bọc BTC qua MCP adapter phù hợp phiên bản đã chọn. Tên trace luôn là tên BTC chuẩn; nếu provider cần alias thì ánh xạ tại một nơi.
- `ToolNode` giải quyết dispatch và ToolMessage. Policies nghiệp vụ vẫn do code dự án kiểm soát: đủ thông tin, xác nhận tạo đơn, ownership, brief hợp lệ khi handoff.
- Read tools độc lập có thể chạy song song. Mutation phải được serialize và kiểm tra idempotency; không để ToolNode mặc định chạy nhiều thao tác ghi khi chưa kiểm soát.
- Lỗi timeout khi ghi là outcome chưa rõ; không retry mù. Lỗi đọc tạm thời có thể retry có giới hạn.
- RAG là tool đọc, trả evidence có source/version/effective date/restricted flag; chỉ evidence hợp lệ được đưa vào context trả lời.

### Guardrails và trace

- Claim có subject, field, value, source và ngày hiệu lực; giá SKU-X không chứng minh giá SKU-Y. Phân biệt ngân sách khách nói với giá shop xác nhận.
- Phân biệt câu tiết lộ nội bộ và câu từ chối tiết lộ. Không dùng keyword sentinel cho lỗi.
- Repair tối đa một lần bằng verdict có kiểu; lỗi hệ thống có trạng thái degraded/fallback rõ ràng.
- Stream tiến trình bằng cơ chế graph; chỉ phát answer đã duyệt. TTFT của câu trả lời này vẫn gồm thời gian guardrail; provider first-token time ghi riêng.
- Diagnostics và BTC trace là hai output khác nhau. Trace schema hợp lệ không đồng nghĩa fact extraction đúng; cần test extraction độc lập.

## 5. Folder mục tiêu

```text
AgentHarness/
  apps/                  # Bootstrap, API, CLI
  contracts/             # API và schema BTC
  graph/
    state.py
    context.py
    builder.py
    routing.py
    nodes/               # Normalize, identity, brief, agent, guard, memory
  llm/
    factory.py
    prompts.py
  tools/
    commerce.py
    policies.py
    mcp.py
  memory/                # Port và mock
  rag/                   # Port và mock
  guardrails/
    pii.py
    claims.py
    policies.py
  observability/
    events.py
    btc_trace.py
  service.py             # Request/session lifecycle
  tests/
  docs/
```

Đây là đề xuất đích; chưa di chuyển file. Không tạo thêm tầng `interface/impl` cho mọi module. Chỉ đặt port khi thực sự có ranh giới thay thế như memory/RAG.

## 6. Thứ tự refactor và tiêu chí nghiệm thu

1. Thêm regression tests cho lỗi đã xác nhận: tool round thứ ba vẫn tổng hợp được; giá sai SKU bị chặn; câu từ chối hợp lệ được qua; khách quay lại không bị hỏi lại sản phẩm đã biết.
2. Chốt dependency versions; kiểm tra MCP discovery, persistent session và business errors bằng client/server thật.
3. Thay model wrapper và vòng tool bằng chuẩn LangChain/ToolNode. Giữ public API và schema BTC.
4. Chuyển lịch sử về checkpoint; tách typed state/context và các node. Kiểm tra reset dữ liệu từng lượt, không lẫn session.
5. Tách policies, guardrails và trace exporter. Kiểm tra timeout/mutation idempotency khi graph lỗi hoặc resume.
6. Chạy suite offline, sau đó smoke với model thật và public evaluation full/baseline cùng tham số. Báo kết quả thực tế, không dùng tỷ lệ pass schema thay cho chất lượng hội thoại.

Hoàn thành khi: cùng request/response demo vẫn chạy; khách đổi kênh được nhận diện an toàn và tiếp nối đúng; tool mutations đúng xác nhận; guardrail phân biệt đúng evidence; trace hợp lệ; test kiểm cả câu trả lời cuối cùng.
