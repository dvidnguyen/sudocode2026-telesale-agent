# CLAUDE.md — callcenter-agent-data (SUDO CODE 2026)

Đóng gói và CI/CD ở `infra/`, adapter ở `adapters/`. Xem `docs/architecture/aws/README.md` trước khi thay đổi triển khai.

Agent telesale tiếng Việt có long-term memory. Đọc `docs/REPO_GUIDE.md` trước khi sửa gì: mỗi thư mục để làm gì, muốn sửa X thì mở file nào. Luồng một cuộc gọi: `docs/architecture/harness/pipeline.md`. Kế hoạch và tiến độ M1: `docs/plan-tracking/m1/`.

## Ba nhóm, không trộn

- **Code agent:** `app.py` (`CallAgent`: `start_call` → `respond` / `respond_stream` → `end_call`), `gateway/`, `config/`, `core/`, `mcp_servers/`.
  `core/` chia theo việc (lý do: `docs/REPO_GUIDE.md` mục "Vì sao sắp như vậy"): `agent/` graph một lượt, `llm/` model, `memory/`, `identity/`, `knowledge/` RAG,
  `mcp/`, `integrations/`, `btc/`, `observability/`; `backoffice/` (auth, ops, improve = C.5) là backend UI, code chạy trong cuộc gọi không import nó.
- **Data:** `BTC-Data-Vong1-TEAMS/` là gói BTC phát, **không sửa**. Data team tự tạo ở `data/`.
- **Đo và thử:** `eval/`, `simulator/`, `experiments/` (agent không import từ `experiments/`).
- **Web UI:** `ui/` (Next.js) + gateway API trong `gateway/` (`api.py`, `auth_routes.py`, `deps.py`) + auth nhân viên trong `core/backoffice/auth/`. Xem `ui/CLAUDE.md`.

## Lệnh

```bash
docker compose up -d --wait                                  # Postgres 17 (memory) + Qdrant (RAG)
uv pip install --python .venv/bin/python -e '.[dev]'         # editable, entry points harness-chat / harness-api / harness-user / sim-*
.venv/bin/python -m pytest -q                                # test (testpaths trong pyproject)
.venv/bin/ruff check .                                       # lint, CI chạy đúng lệnh này
.venv/bin/harness-chat --phone 0901234567                    # một cuộc gọi trên terminal, /quit để kết thúc
.venv/bin/harness-api                                        # gateway HTTP cho web UI (cần AUTH_JWT_SECRET); harness-user add … tạo tài khoản
.venv/bin/python scripts/check_env.py --ping                 # đủ key / dịch vụ chưa (không in key); smoke_e2e.py chạy một cuộc qua UI. Cài và chạy: README mục 2, 3
```

Python 3.11+, venv ở `.venv/`. Cấu hình qua `.env` (mẫu `.env.example`); không commit `.env`, không dán key vào chat hay file.

## Quy ước

- Comment / docstring tiếng Anh, ngắn. Tài liệu trong `docs/` và CLAUDE.md tiếng Việt, thuật ngữ giữ tiếng Anh.
- Tên slot / field / tool theo từ vựng BTC (`BTC-Data-Vong1-TEAMS/schemas/`), vì `reference_eval.py` so chuỗi.
- Conventional commits (`feat(loop): …`, `docs(plan): …`); PR title cũng phải đúng dạng (CI `pr-title.yml`). Cập nhật `CHANGELOG.md` khi có thay đổi đáng kể.
- Không có logic AI ngoài `core/` và `app.py`; gateway và UI chỉ gọi `CallAgent`.
- Chạy test / build trước khi báo xong. Số liệu eval ghi vào `docs/eval/` kèm ngày và lệnh chạy.
