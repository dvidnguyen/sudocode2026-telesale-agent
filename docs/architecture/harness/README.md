# Harness: một lượt khách

![Một lượt harness](harness-turn.png)

Sơ đồ vẽ một lần gọi `respond`: lời khách vào, câu trả lời ra.

- **Prepare** (`app.py`, trước graph): chuẩn hóa tiếng Việt nói, che SĐT và địa chỉ bằng token, gửi câu chờ nếu lượt cần tool.
- **LangGraph** (`core/agent/graph.py`): Perceive → Retrieve (RAG trên Qdrant) → Route (chọn bộ tool bằng luật) → Turn (LLM viết nháp).
- **tool?** Có thì vào **Agent loop**: Jev duyệt tool nguy hiểm, gọi tool qua MCP, Agent đọc kết quả. Không thì đi thẳng tới Guard.
- **Guard**: kiểm câu trả lời so với kết quả tool; sai thì Agent viết lại một lần (nét đứt "rewrite").
- **Observe** chạy nền sau khi đã trả lời, không cộng vào TTFT.

Toàn cảnh cả cuộc gọi (kênh vào, bộ nhớ, LLM Ops): [../overview/](../overview/README.md).

| Đọc thêm | Nội dung |
|---|---|
| [pipeline.md](pipeline.md) | Một cuộc gọi: `start_call`, `respond`, `end_call` |
| [harness-graph.md](harness-graph.md) | Từng node, luật route, prompt, tool wrapper |
| [guardrail.md](guardrail.md) | Guard ba lớp và Jev |

Sửa sơ đồ: mở `harness-turn.drawio` bằng draw.io, xuất lại `harness-turn.png` (`drawio -x -f png -s 1.5 -b 20 -o harness-turn.png harness-turn.drawio`).
