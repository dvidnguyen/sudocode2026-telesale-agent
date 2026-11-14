# ADR 0001: Monorepo chia theo module

**Ngày:** 2026-10-20 · **Trạng thái:** accepted, một phần bị thay bởi ADR 0002 (`contracts/`, bố cục `interface/ impl/ mock/`)

## Bối cảnh

3 người, 4 tuần, mỗi người một phần (harness, RAG, memory + data). Cần dev song song và ghép vào 2026-10-25. Chưa chọn tech stack.

## Quyết định

- Một monorepo: `apps/` (lớp ngoài), `core/` (AI core), `contracts/` (schema chung), `mcp-servers/`, `eval/`.
- Mỗi module core có `interface/`, `impl/`, `mock/`, `tests/`; module chỉ gọi nhau qua interface.
- Schema BTC dùng nguyên trong `contracts/schemas/`.

## Phương án đã cân nhắc

- **Service riêng cho từng năng lực:** scale tốt, nhưng tốn công deploy/debug và thêm network hop vào ngân sách latency (TTFT p95 ≤3s, total p95 ≤8s). Để sau, khi có tải thật.
- **Một app hexagonal:** gọn, nhưng khó chia ownership theo folder cho 3 người.

## Hệ quả

- Dev song song bằng `mock/`; ghép = thay `mock/` bằng `impl/` + contract test.
- `rag` và `memory` có thể tách thành service sau mà không đổi cấu trúc (mcp-memory là bước đầu).
