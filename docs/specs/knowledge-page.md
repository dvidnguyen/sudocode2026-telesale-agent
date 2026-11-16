# Spec: trang Tri thức (quản lý tri thức của agent)

Trạng thái: bản thử 2026-11-16 theo kiểm kê trong chat; phần đọc + metadata đã code, phần nối metadata vào agent chờ mở lại C2.

## Tri thức là gì trong repo này

| Nguồn | Vào agent bằng | Quản lý ở đâu |
|---|---|---|
| 14 file `BTC-Data-Vong1-TEAMS/policy/*.md` → 99 chunk `## [XX-nn]` (ingest `core/rag_sparse_colbert`) | RAG mỗi lượt + tool `policy__search` | tab **Tài liệu**: lớp metadata riêng trong Postgres `kb_chunk_meta` |
| `config/playbook.md` (biên từ PB-01…11, QT-06, KM, `data/huong-dan-agent.md` HD-00…07) | system prompt, version ghi vào trace | tab **Playbook**: chỉ đọc (M1); sửa + phát hành version là M2 |
| `catalog/` 40 sản phẩm, 13 KM, tồn theo ngày, 50 khách CRM | tool qua `mcp-catalog` | tab **Catalog & KM**: chỉ đọc |
| `rag/qa_labeled.json` 60 câu có `relevant_chunk_ids` | bộ đo, không vào agent | `eval/runners/run_rag_qa.py` |
| `core/knowledge_gap.py`, `core/feedback/` | vòng C.5 | trang Lỗ hổng kiến thức (chưa làm) |

Gói BTC không bao giờ bị sửa. Mọi "chỉnh" là metadata của mình đè lên.

## Metadata chunk (`core/kb`)

```sql
kb_chunk_meta (chunk_id PK, status hieu_luc|het_hieu_luc|noi_bo|an, effective_from, effective_to,
               rewrite_text, note, source seed|manual, updated_at, updated_by)
```

Seed lần đầu làm rõ những gì harness đang suy từ tên file: `*-NOI-BO.md` → `noi_bo`; `*-HET-HIEU-LUC.md` → `het_hieu_luc` với `effective_to` = ngày hiệu lực sớm nhất trong changelog liên quan file đó; chunk của file hiện hành cùng chủ đề nhận `effective_from`; `KM-06` nhận `rewrite_text` từ `knowledge.RESTRICTED`. Chunk không có gì đặc biệt không có row (mặc định `hieu_luc`).

## Gateway (`gateway/knowledge_routes.py`)

| Method | Path | Trả về |
|---|---|---|
| GET | `/knowledge/docs` | 99 chunk + metadata, `summary` theo trạng thái / file, số đã sửa tay |
| PATCH | `/knowledge/docs/{chunk_id}` | sửa status, ngày hiệu lực, đoạn thay thế, ghi chú (`clear: [...]` để xoá); cần `supervisor` khi gate bật |
| GET | `/knowledge/search?q=` | chạy đúng `QdrantRetriever` của agent: `kept` (agent nhận) + 12 ứng viên với điểm, lý do loại (nội bộ / bản cũ không cue / dưới ngưỡng / ngoài top_k), trạng thái metadata; 503 `rag_off` khi RAG tắt |
| GET | `/knowledge/playbook` | front matter (version, effective, handoff_cues), intro, từng mục |
| GET | `/knowledge/changelog` | bảng `versions.py` đã parse |
| GET | `/knowledge/catalog` | products, promotions, inventory timeline |

## Chỗ nối vào agent (C2, chưa làm)

- `core/loop/knowledge.py: QdrantRetriever._search` đọc trạng thái từ metadata thay vì `INTERNAL` / `SUPERSEDED` trong tên file; `an` bị loại; `rewrite_text` thay `RESTRICTED`.
- `core/loop/versions.py: version_note` dùng `effective_from / to` của chunk thay vì chỉ changelog.
- Cách nối ít rủi ro: gateway đưa `app.state.kb.list_meta()` vào retriever qua một callback `meta_of(chunk_id)`; eval runner không có metadata thì chạy như cũ.

## M2

Playbook sửa trên UI với nháp → phát hành (bump version, ghi file), Lỗ hổng kiến thức nối `knowledge_gap.py` (Trace → đề xuất → duyệt → ghi chú chunk hoặc mục playbook + câu hồi quy), index lại từ UI khi BTC phát bản mới.
