# ADR 0003: `core/` chia theo việc, mỗi thư mục một việc

**Ngày:** 2026-11-21 · **Trạng thái:** accepted (đợt A làm xong; đợt B chờ) · **Bổ sung:** ADR 0002

## Bối cảnh

- `core/` có 17 thư mục nằm ngang hàng và 6 file lẻ, trộn bốn loại việc: agent chạy trong cuộc gọi, backend cho web UI, công cụ offline, giọng nói.
- Tên đặt theo framework hoặc theo mục của đề, không nói thư mục làm gì: `core/loop` thật ra là graph LangGraph (vòng `tools ⇄ agent` chỉ là một phần); `core/c5` là vòng cải tiến (phản hồi, lỗ hổng kiến thức, answer regression).
- Một việc nằm rải ở nhiều chỗ. RAG ở 5 chỗ (`core/rag_sparse_colbert`, `core/loop/knowledge.py`, `core/loop/versions.py`, `core/kb`, `core/rag_eval.py`). Model ở 3 chỗ (`config/llm_config.py`, `core/loop/llm.py`, `core/llm_registry`).
- `core/rag_hybric_colbert` là bản dự phòng không ai chọn (team chốt `sparse_colbert` ngày 2026-11-03), nhưng vẫn nằm trong `core/` và tên gõ sai.
- Rà soát đầy đủ: `docs/architecture/review-2026-11-21.md`.

## Quyết định

**Đợt A (2026-11-21):** chỉ dời và đổi tên, không đổi logic.

| Thư mục | Việc |
|---|---|
| `core/agent/` | graph một lượt: graph, nodes, state, context, prompts, router, tools, observe, pii, normalize, guard (lớp 1), judge/ (lớp 2) |
| `core/llm/` | mọi thứ về model: `factory.py` (dựng chat model), `settings.py` (provider đọc từ `.env`), `providers.py`, `runtime.py`, `store.py`, `db.py` |
| `core/knowledge/` | RAG chính sách: `retriever.py`, `versions.py`, `sparse_colbert/`, `chunk_meta/`, `rag_eval.py` |
| `core/memory/`, `core/identity/`, `core/mcp/`, `core/integrations/` | giữ nguyên |
| `core/btc/` | mock tool + trạng thái chung của BTC |
| `core/observability/` | tracing, token theo vai |
| `core/backoffice/` | backend cho web UI, ngoài đường gọi: `auth/`, `ops/`, `improve/` (C.5) |

- **Luật phụ thuộc:** các thư mục chạy trong cuộc gọi (`agent`, `llm`, `memory`, `identity`, `knowledge`, `mcp`, `integrations`, `btc`, `observability`) không import `core/backoffice/`. `app.py` là composition root nên được import cả hai. Gateway chỉ gọi `app` và `core/backoffice/*`.
- `core/integrations/` không vào backoffice vì agent dùng nó lúc gọi (`schedule__callback` đọc lịch qua `core/integrations/slots.py`).
- Đổi tên package nhưng giữ nguyên mọi thứ bên ngoài nhìn thấy: route `/c5/*`, env `C5_*`, schema Postgres `c5`, bảng và collection Qdrant. Checkpoint LangGraph chỉ chứa dict / TypedDict / message nên cuộc gọi cũ vẫn đọc lại được.
- `core/rag_hybric_colbert` → `experiments/rag/rag_hybrid_colbert`. Agent không import `experiments/`, nên bỏ lựa chọn `--rag hybrid_colbert`.
- `GPU_VLLM/` → `tools/gpu_vllm/`: công cụ vận hành máy GPU, không thuộc agent.

**Đợt B (chờ):** gom `core/speech` + `core/normalization` + `core/agent/normalize.py` → `core/text/`, `core/asr` + `core/input_processing` → `core/voice/`. Hoãn vì nhánh `update-Input_processing_TTS` đang sửa 41 file trong các thư mục này; dời bây giờ sẽ làm nhánh đó dính conflict lớn.

## Phương án đã cân nhắc

- **Giữ tên, chỉ ghi chú trong docs:** không phải sửa import, nhưng người mới vẫn phải đọc docs mới biết `loop` là graph và `c5` là gì. Không giải quyết được việc một chủ đề nằm rải ở nhiều chỗ.
- **Để lại shim (`core/loop/__init__.py` re-export sang `core/agent`):** nhánh cũ đỡ gãy, nhưng hai tên cùng tồn tại thì code mới vẫn có người dùng tên cũ. Không làm: dời một lần, sửa hết import.
- **Gộp logic LLM vào một factory ngay trong đợt này:** đổi hành vi (eval sẽ đọc runtime config giống UI). Để PR riêng (P1 trong bản rà soát) cho dễ review.

## Hệ quả

- Nhánh đang mở cần sửa import khi merge main. Git nhận ra file được dời, nên conflict chủ yếu nằm ở dòng import. Bảng đổi tên nằm trong `CHANGELOG.md`.
- Lịch sử trong `CHANGELOG.md` và ADR cũ giữ đường dẫn cũ.
