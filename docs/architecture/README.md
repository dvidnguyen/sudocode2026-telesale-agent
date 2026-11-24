# Kiến trúc: bản đồ

Mỗi chủ đề một thư mục. Sơ đồ SVG sinh bằng `diagrams.py` cùng thư mục (dùng `overview/svgkit.py`): `python docs/architecture/<chủ-đề>/diagrams.py docs/architecture/<chủ-đề>`.

Bắt đầu ở **[overview/README.md](overview/README.md)**: toàn hệ thống, một cuộc gọi, một lượt, bộ nhớ, tool, vòng cải tiến và bảng quyết định thiết kế.

| Thư mục | Tài liệu | Sơ đồ |
|---|---|---|
| `overview/` | [README.md](overview/README.md) (kiến trúc tổng thể + quyết định thiết kế) | |
| `memory/` | [README.md](memory/README.md) (ba tầng bộ nhớ, ghi, Call Brief, đổi ý, hết hạn, truy vết nguồn, chống đầu độc, xóa dữ liệu) | |
| `pipeline/` | [pipeline.md](pipeline/pipeline.md) (một cuộc gọi), [harness-graph.md](pipeline/harness-graph.md) (graph một lượt), [guardrail.md](pipeline/guardrail.md) (guard ba lớp) | `pipeline-overview.svg` toàn cảnh cuộc gọi, `pipeline-turn.svg` một lượt respond |
| `input/` | [input-pipeline.md](input/input-pipeline.md) (audio + text vào cùng một đường; phụ lục: cập nhật xử lý đầu vào) | `input-overview.svg`, `input-sentence.svg` (một câu qua normalize_text) |
| `identity/` | [README.md](identity/README.md) (khách là ai), `bench/` số đo decider | `identity-architecture.svg`, `identity-start-call.svg`, `identity-turn.svg`, `identity-states.svg` |
| `mcp/` | [README.md](mcp/README.md) (MCP thay A2A, bảng tool) | `mcp-architecture.svg` |
| `rag/` | [README.md](rag/README.md) (chính sách, các bản đã thử) | `rag-architecture.svg`, `rag-turn.svg`, `rag-variants.svg` |
| `voice/` | [audio.md](voice/audio.md), [asr-benchmark.md](voice/asr-benchmark.md), [voicestream/](voice/voicestream/README.md) (gọi thoại realtime) | `voicestream/voice-overview.svg`, `voicestream/voice-turn.svg` |
