# Kiến trúc: bản đồ

Mỗi chủ đề một thư mục: `README.md` mô tả sơ đồ, `<tên>.drawio` (mở bằng draw.io để sửa) và `<tên>.png` (ảnh xuất ra). Xuất lại ảnh: `drawio -x -f png -s 1.5 -b 20 -o <tên>.png <tên>.drawio`. Riêng `identity/` và `input/` còn sơ đồ SVG cũ sinh bằng `diagrams.py` (dùng `overview/svgkit.py`).

Bắt đầu ở **[overview/README.md](overview/README.md)**: toàn hệ thống, một cuộc gọi, một lượt, bộ nhớ, tool, vòng cải tiến và bảng quyết định thiết kế.

| Thư mục | Tài liệu | Sơ đồ |
|---|---|---|
| `overview/` | [README.md](overview/README.md) (kiến trúc tổng thể + quyết định thiết kế) | `harness-overview` |
| `aws/` | [Triển khai trên AWS](aws/README.md) (WebSocket, AgentCore Runtime, API nghiệp vụ và nhà cung cấp LLM) | `alomi-aws` |
| `memory/` | [README.md](memory/README.md) (ba tầng bộ nhớ, ghi, Call Brief, đổi ý, hết hạn, truy vết nguồn, chống đầu độc, xóa dữ liệu) | `memory-system` |
| `harness/` | [README.md](harness/README.md), [pipeline.md](harness/pipeline.md) (một cuộc gọi), [harness-graph.md](harness/harness-graph.md) (graph một lượt), [guardrail.md](harness/guardrail.md) (guard ba lớp) | `harness-turn` |
| `input/` | [input-pipeline.md](input/input-pipeline.md) (audio + text vào cùng một đường; phụ lục: cập nhật xử lý đầu vào) | `input-overview.svg`, `input-sentence.svg` (một câu qua normalize_text) |
| `identity/` | [README.md](identity/README.md) (khách là ai), `bench/` số đo decider | `identity-architecture.svg`, `identity-start-call.svg`, `identity-turn.svg`, `identity-states.svg` |
| `mcp/` | [README.md](mcp/README.md) (MCP thay A2A, bảng tool) | `mcp` |
| `rag/` | [README.md](rag/README.md) (chính sách, các bản đã thử) | `rag`, `rag-variants.svg` (biểu đồ so sánh) |
| `voice/` | [README.md](voice/README.md), [audio.md](voice/audio.md), [asr-benchmark.md](voice/asr-benchmark.md), [voicestream/](voice/voicestream/README.md) (gọi thoại realtime) | `voice` |
