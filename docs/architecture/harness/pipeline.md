# Pipeline: một cuộc gọi chạy thế nào

Một cuộc gọi gồm ba lời gọi trên `CallAgent` (`app.py`): `start_call` nhận ra khách và nạp Call Brief, `respond` chạy một lượt khách, `end_call` ghi long-term memory. CLI, runner eval và gateway của web UI chỉ gọi ba hàm này.

![Một cuộc gọi, toàn cảnh](../overview/harness-overview.png)

```mermaid
flowchart TB
    GW["Gateway: CLI · eval · web UI"] --> SC
    subgraph SC["start_call — app.py"]
        RES["resolve: khách là ai<br/>core/identity/resolve.py"] --> BR["Call Brief<br/>core/memory/brief.py"]
    end
    SC --> RP
    subgraph RP["respond (mỗi lượt khách) — app.py"]
        PRE["normalize → che PII<br/>core/agent/normalize.py · pii.py"] --> G
        subgraph G["graph — core/agent/graph.py"]
            PER["perceive"] --> RET["retrieve (RAG)"] --> ROU["route"] --> TUR["turn"]
            TUR -->|tool_calls| APP["approve (Jev)"] --> TL["tools"] --> AG["agent"]
            TUR -->|không tool| GD["guard"]
            AG --> GD
        end
        G --> OBS["observe (chạy nền)<br/>core/agent/observe.py"]
    end
    RP --> EC
    subgraph EC["end_call — core/memory/consolidate.py"]
        EX["extract_call (1 lần LLM)"] --> MEM[("Postgres: episodes · events · profile")]
    end
    MEM -.->|cuộc sau| BR
```

## Bốn điều cần nhớ

- **Khách gọi lại thì không bị hỏi lại.** `end_call` lần trước ghi vào Postgres, `start_call` lần sau đọc ra thành Call Brief, và agent mở đầu bằng câu nối tiếp.
- **Số điện thoại thật không vào checkpoint.** SĐT và địa chỉ thành token `[PHONE_n]`, `[ADDRESS_n]` trước khi vào graph. Số thật nằm trong `state.pii` và chỉ được điền lại khi gọi tool. CCCD và STK bị che vĩnh viễn (`****1234`).
- **Mỗi câu trả lời qua guard trước khi tới khách.** Guard lớp 1 là luật code (~1 ms). Jev (guard lớp 2) duyệt tool nguy hiểm trước khi chạy và chấm câu trả lời sau lượt. Chi tiết: [guardrail.md](guardrail.md).
- **`observe` chạy sau khi câu trả lời đã gửi.** Bước này trích intent, claims và facts của lượt, nên không cộng vào TTFT.

## `start_call(session_id, identity, on, channel)`

| Bước | Code | Kết quả |
|---|---|---|
| Nhận ra khách | `core/identity/resolve.py` | `state.customer` là `known`, `ambiguous` hoặc `unknown`. Không gọi LLM |
| Dựng Call Brief (chỉ khi `known`) | `core/memory/brief.py` | `products_advised`, `orders`, `open_blockers`, `must_not_ask`, `stale_warnings`, `suggested_opening` |

`build_brief` đọc long-term memory và CRM seed, rồi tra lại giá, KM, tồn kho theo ngày gọi `on` để cảnh báo thông tin cũ. Bước này mất 4–17 ms vì chỉ gọi DB và tool mock.

## `respond(session_id, text)`

**Trước graph** (`app.py`): chuẩn hóa lời khách (teencode, số đọc bằng chữ), che PII, rồi gửi câu chờ nếu lời khách cần tool (hỏi giá, tồn kho, lên đơn). Lời khách rỗng là lượt chốt cuộc.

**Trong graph** (`core/agent/nodes.py`):

| Node | Việc | LLM |
|---|---|---|
| `perceive` | Che lại lần nữa, xóa ghi chú guard của lượt trước | không |
| `retrieve` | Tìm tài liệu chính sách (BM25 + ColBERT) theo câu khách, gắn ghi chú phiên bản theo ngày đơn | không |
| `route` | Chọn bộ tool model được thấy, bằng luật trên lời khách | không |
| `turn` | Viết nháp trả lời; song song, nhận diện lại khách nếu cần | 1–2 |
| `approve` | Jev duyệt `order__create`, `handoff__transfer`, `privacy__delete_data` trước khi chạy | Jev |
| `tools` | Gọi tool qua `mcp-catalog`, điền `on`, SĐT, địa chỉ từ vault | không |
| `agent` | Trả lời sau khi có kết quả tool, hoặc viết lại theo ghi chú guard | 1 mỗi vòng |
| `guard` | Kiểm giá, số tháng bảo hành, slot đã biết, từ chối giá nhập. Sai thì viết lại 1 lần, vẫn sai thì dùng câu cố định | không |

Từng luật của `route`, `approve` và `guard`, cùng cách fallback khi LLM lỗi: [harness-graph.md](harness-graph.md) và [guardrail.md](guardrail.md).

**Sau graph** (`core/agent/observe.py`, chạy nền): trích `intent`, `questions`, `claims`, `facts`; ghi địa chỉ khách vừa nói vào vault; Jev chấm câu trả lời (chế độ `on` thì gắn cờ `judge:<finding>` vào `guard_events`); lưu vào `state.turn_notes`.

## `end_call(session_id)`

`extract_call` gọi LLM một lần để trích summary, outcome, rào cản, sản phẩm đang cân nhắc. `mcp-memory` nhận kết quả và chỉ ghi, không gọi LLM.

| Nguồn | Ghi vào |
|---|---|
| Kết quả tool (`product_advised`, `price_quoted`, `order_created`, `callback_scheduled`, `handoff`) | `episode_events` |
| `turn_notes[*].facts` (khách nói về mình) | `profile_facts`; cùng slot đổi giá trị thì `supersede` |
| Summary, outcome, rào cản từ LLM | `episodes`, `episode_events` |
| `privacy__delete_data` trong cuộc | Xóa profile và episodes |

Chỉ ghi khi khách `known` và không `provisional`. SĐT dùng chung mà chưa rõ ai thì không ghi, để tránh memory poisoning. Server lỗi thì cuộc gọi vào `logs/pending_consolidate.jsonl`, và `python -m core.memory.sweep --pending` ghi lại sau.

## Ví dụ: SAMPLE-01, chị Hoa (C001)

**Cuộc 1 (15/10).** `resolve` nhận ra C001. Khách nói "phòng ngủ 25m², có bé nhỏ, tầm 5 triệu". Agent gọi `catalog__search` rồi `pricing__get_quote` và báo 5.200.000đ; guard cho qua vì số này có trong kết quả tool. `observe` ghi `room_area_m2=25`, `has_children=true`, `budget_vnd=~5000000`. Khách nói "để hỏi ông xã" nên agent hẹn gọi lại bằng `schedule__callback`. `end_call` ghi 3 event, 3 fact và blocker "cần hỏi ý chồng".

**Cuộc 2 (17/10).** Call Brief có `must_not_ask=[room_area_m2, has_children, budget_vnd, …]` và `suggested_opening="Dạ em chào chị Hoa ạ. Hôm 15/10 chị có trao đổi…"`. Khách chốt đơn, agent báo lại giá hôm nay rồi gọi `order__create` với địa chỉ lấy từ vault. `end_call` ghi `order_id`, địa chỉ và outcome `chot_don`.

## Liên quan

- Graph, route, fallback: [harness-graph.md](harness-graph.md)
- Ba lớp guard, Jev: [guardrail.md](guardrail.md)
- Khách là ai: [../identity/README.md](../identity/README.md)
- RAG chính sách: [../rag/README.md](../rag/README.md)
- Đầu vào audio và text: [../input/input-pipeline.md](../input/input-pipeline.md)
- Gọi thoại bọc hai đầu luồng này: [../voice/voicestream/README.md](../voice/voicestream/README.md)
- Lỗi còn mở và số đo: [../../plan-tracking/m1/c2-harness.md](../../plan-tracking/m1/c2-harness.md)

Sơ đồ: `../overview/harness-overview.drawio` và `harness-turn.drawio` (draw.io), xuất lại PNG cùng tên.
