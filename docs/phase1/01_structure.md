# Phase 1: Cấu trúc dự án

**Cập nhật 2026-10-23:** MVP harness của Huy hiện nằm trong `AgentHarness/` (API, core,
contracts draft, mocks và tests). Cây bên dưới là thiết kế chia module ban đầu để tham chiếu khi ghép team.
Xem `AgentHarness/README.md` để chạy implementation hiện tại.


Telesale call-center agent có memory nhiều session (SUDO CODE 2026, Vòng 1).
Monorepo chia theo module. Chưa chọn tech stack, vai trò và input/output từng folder xem `02_modules.md`, contract xem `03_contracts.md`.

## Cấu trúc

```
app.py           Wiring: lắp config → db → memory → tools → llm thành `CallAgent`
config/          Đọc `.env`, cấu hình LLM provider, dùng chung cho mọi module
gateway/         Cửa vào: nhận event/call, session, streaming, chỉ gọi `app.CallAgent`. Không chứa logic AI
core/            AI core, không biết HTTP/UI
  harness/       Router, orchestrator, step loop, state
  memory/        Working / episodic / semantic + consolidation
  rag/           Ingest, chunk, index, retrieve, abstain
  guardrails/    Kiểm tra giá/promo, chặn restricted, PII
  tools/         Tool registry + adapter (mock_tools BTC, MCP client)
  briefs/        Call brief, handoff brief
  llm/           Lớp chung cho các provider
contracts/       Schema dùng chung giữa các module (xem `03_contracts.md`)
mcp-servers/     Bọc core thành MCP server: mcp-memory, mcp-commerce
eval/            Test set, baseline_no_memory, runner, report
data/            Fixtures (data BTC hiện ở `BTC-Data-Vong1-TEAMS/`, read-only)
BTC-Data-Vong1-TEAMS/simulator/  Sinh hội thoại C-A (package `simulator`, cạnh spec + persona của BTC)
infra/           Container, env template, deploy
docs/            Architecture, ADR, runbook
scripts/         Script tiện ích
```

Mỗi module trong `core/` có cùng khung:

```
interface/   Hàm public, khớp với contracts/
impl/        Bản thật
mock/        Bản giả để module khác dev song song
tests/
```

## Luật phụ thuộc

1. `core/*` chỉ import `contracts/` và `interface/` của module khác, không import `impl/` của nhau.
2. `gateway/`, `mcp-servers/*`, `eval/*` gọi `core/` qua `interface/`.
3. Không module nào được gọi thẳng `data/btc/` ngoài `core/tools`, `core/rag`, `eval/`, `simulator/`.
4. Đổi `contracts/` là đổi chung: cần cả team đồng ý và bump version trong `docs/phase1/03_contracts.md`.

## Owner

| Người | Folder chính |
|---|---|
| Huy | `core/harness`, `core/tools`, `core/briefs`, `gateway/` |
| Thy | `core/rag`, phần RAG trong `eval/` |
| _(điền tên)_ | `core/memory`, `mcp-servers/mcp-memory`, `BTC-Data-Vong1-TEAMS/simulator/`, `data/`, `eval/` multi-session |
| Chung | `contracts/`, `core/guardrails`, `core/llm`, `infra/` |

## Mốc

- 2026-10-20 → 21: chốt `contracts/` v0.1.
- 2026-10-25 (CN): mỗi module ~70%, ghép: thay `mock/` bằng `impl/`, chạy contract test.

## Quy ước

- Conventional commits, scope theo module: `feat(rag): ...`, `fix(memory): ...`.
- Mỗi thay đổi đáng kể ghi vào `CHANGELOG.md`.
- Quyết định kiến trúc ghi ADR trong `docs/adr/`.
- Không commit secret; `.env` bị ignore.
