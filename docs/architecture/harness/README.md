# Harness: một lượt khách

![Một lượt harness](harness-turn.png)

Sơ đồ vẽ một lần gọi `respond`: lời khách vào, câu trả lời ra.

- **Prepare** (`app.py`, trước graph): chuẩn hóa tiếng Việt nói, che SĐT và địa chỉ bằng token, gửi câu chờ nếu lượt cần tool.
- **LangGraph** (`core/agent/graph.py`): Perceive → Retrieve (RAG trên Qdrant) → Route → Turn (LLM viết nháp).
- **Route** chọn bằng luật, không gọi LLM (`core/agent/router.py`): 14 route, mỗi route quyết định model được thấy tool nào trong lượt này. Tool `handoff__transfer` chỉ có khi khách đòi gặp người hoặc hỏi chuyện y tế, pháp lý (câu khớp `handoff_cues` trong `config/playbook.md`).
- **tool?** Có thì vào **Agent loop**: Approve hỏi Jev trước tool khó hoàn tác, gọi tool qua MCP, Agent đọc kết quả. Không thì đi thẳng tới Guard.
- **Approve · Jev** (`core/agent/judge/questions.py`): Jev trả P(yes | state, câu hỏi, tiêu chí); dưới ngưỡng thì tool bị chặn. Ngưỡng: tạo đơn 0,8 · sửa đơn 0,7 · chuyển máy 0,7 · xoá dữ liệu 0,9.
- **Guard** (`core/agent/guard.py`): 9 luật code, ~1 ms. Giá và bảo hành phải lấy từ kết quả tool; không nhận là người; không lộ giá vốn. Sai thì Agent viết lại một lần (nét đứt "rewrite"), vẫn sai thì trả câu an toàn cố định. Khi bật, guard còn hỏi Jev kiểm câu trả lời; ba lớp đầy đủ ở [guardrail.md](guardrail.md).
- **Observe** chạy nền sau khi đã trả lời, không cộng vào TTFT.

Toàn cảnh cả cuộc gọi (kênh vào, bộ nhớ, LLM Ops): [../overview/](../overview/README.md).

| Đọc thêm | Nội dung |
|---|---|
| [pipeline.md](pipeline.md) | Một cuộc gọi: `start_call`, `respond`, `end_call` |
| [harness-graph.md](harness-graph.md) | Từng node, luật route, prompt, tool wrapper |
| [guardrail.md](guardrail.md) | Guard ba lớp và Jev |

Sửa sơ đồ: mở `harness-turn.drawio` bằng draw.io, xuất lại `harness-turn.png` (`drawio -x -f png -s 1.5 -b 20 -o harness-turn.png harness-turn.drawio`).
