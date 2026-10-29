# AgentHarness

## Cấu trúc

```text
AgentHarness/
├── app.py          # CLI, nơi bắt đầu workflow
├── graph.py        # State, các node và workflow LangGraph
├── agent.py        # DeepSeek và LangChain agent
├── tools.py        # Các tool của BTC
├── memory.py       # Long term memory mock
├── rag.py          # RAG policy mock
├── normalize.py    # Chuẩn hóa input
├── guardrails.py   # Che và kiểm tra PII
├── trace.py        # Tạo trace đơn giản
└── data/
    └── short_term_memory.sqlite
```

## Workflow

```text
app.py
  → graph.py
  → normalize
  → input guardrail
  → nhận diện khách
  → tạo Call Brief
  → router
  → DeepSeek agent
  → gọi tool BTC hoặc RAG khi cần
  → output guardrail
  → lưu short term memory
  → ghi trace
```

## Short term memory

Short term memory là lịch sử của một cuộc hội thoại.

LangGraph lưu lịch sử trong field `messages` của state. Mỗi lượt có thể thêm:

- Tin nhắn của khách hàng
- Câu trả lời của agent
- Kết quả tool nếu agent gọi tool

Graph dùng `SqliteSaver`. Dữ liệu được lưu trong:

```text
AgentHarness/data/short_term_memory.sqlite
```

Mỗi cuộc hội thoại có một `thread_id`. `app.py` dùng `session_id` làm `thread_id`.

```python
config = {
    "configurable": {
        "thread_id": session_id
    }
}
```

Cùng `thread_id` thì agent đọc lại được lịch sử cũ. Khác `thread_id` thì tạo một cuộc hội thoại riêng.

SQLite giúp lịch sử vẫn còn sau khi process khởi động lại.

## Long term memory mock

`memory.py` là long term memory mock.

Nó lưu profile và facts của khách hàng theo `customer_id`, ví dụ:

```python
{
    "name": "Hoa",
    "budget_vnd": 5000000,
    "product_advised": "SKU-AP-X"
}
```

Dữ liệu hiện chỉ nằm trong dictionary ở RAM. Nó chưa dùng database và sẽ mất khi process khởi động lại.

## RAG mock

`rag.py` lưu một số policy mẫu trong list `POLICIES`.

RAG tìm policy bằng keyword. Các policy hiện có:

- COD
- Đổi trả
- Bảo hành

RAG trả về nội dung policy và source mock. Nó chưa dùng embedding hoặc vector database.

## Tools

`tools.py` nạp file gốc:

```text
BTC-Data-Vong1-TEAMS/eval/mock_tools.py
```

File này bọc toàn bộ 9 tool BTC thành LangChain tools:

```text
crm.get_customer
catalog.search
inventory.check
pricing.get_quote
order.create
order.status
order.update
schedule.callback
handoff.transfer
```

Logic giá, khuyến mãi, tồn kho và đơn hàng vẫn lấy từ file mock của BTC.

## Agent

`agent.py` tạo LangChain agent và kết nối DeepSeek.

Key được đọc từ biến môi trường:

```text
DeepSeekAgentKey
DeepseekKey
DEEPSEEK_API_KEY
```

Agent nhận các tools từ `tools.py`. Khi cần dữ liệu nghiệp vụ, agent tự gọi tool rồi dùng kết quả để trả lời.

## Giới hạn hiện tại

- Agent đang dùng DeepSeek thật.
- Short term memory đã lưu bằng SQLite.
- Long term memory vẫn là mock trong RAM.
- RAG vẫn là mock bằng keyword.
- CRM và Call Brief hiện là bản mô phỏng đơn giản.
- Guardrail hiện chỉ kiểm tra PII cơ bản.
- Chưa có API HTTP.

## Cách chạy demo

Chạy CLI từ thư mục gốc:

```powershell
.venv/Scripts/python.exe AgentHarness/app.py --phone 0918924918
```

`--phone` mô phỏng số điện thoại được gửi kèm trong metadata của kênh chat.

Sau đó thử:

```text
Bạn: hi
Bạn: Bạn còn nhớ ngân sách của tôi không?
Bạn: Giá SKU-AP-X bao nhiêu?
Bạn: /quit
```

Với số `0918924918`, agent nhận diện profile mock của khách Hoa và có thể dùng lại các fact đã có.

Để kiểm tra lại một session đã chạy, dùng lại session ID được in ở đầu chương trình:

```powershell
.venv/Scripts/python.exe AgentHarness/app.py `
  --phone 0918924918 `
  --session-id "SESSION_ID_CU"
```

## Dữ liệu mock nằm ở đâu

Profile long term mock nằm trong `memory.py`, biến `SEED_MEMORY`.

```text
customer-hoa
phone: 0918924918
name: Hoa
budget_vnd: 5000000
room_area_m2: 25
product_advised: SKU-AP-X
```

Policy RAG mock nằm trong `rag.py`, biến `POLICIES`. Hiện có policy về COD, đổi trả và bảo hành.

Tools BTC được nạp từ file gốc:

```text
BTC-Data-Vong1-TEAMS/eval/mock_tools.py
```

Short term memory không nằm trong `memory.py`. LangGraph lưu lịch sử messages vào:

```text
AgentHarness/data/short_term_memory.sqlite
```

Trong CLI, `session_id` được dùng làm `thread_id`. Cùng thread ID thì đọc lại được lịch sử hội thoại. `--phone` dùng để tìm profile long term mock theo metadata.
