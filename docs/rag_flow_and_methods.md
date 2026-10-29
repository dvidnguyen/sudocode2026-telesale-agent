# Flow và so sánh các phương pháp RAG

## Phạm vi

Repo có hai pipeline retrieval: **Sparse BM25** trong `core/rag_sparse` và **Hybrid dense + sparse** trong `core/rag`. Cả hai chỉ lấy các chunk liên quan để đánh giá retrieval; chưa sinh câu trả lời bằng LLM hay quyết định abstain thực chất.

## 1. Sparse BM25 (`core/rag_sparse`)

- `ingest.py` đọc Markdown ở `BTC-Data-Vong1-TEAMS/policy`, tách nội dung theo header ID dạng `[XX-nn]`, chuẩn hóa ID bằng cách bỏ ngoặc vuông và ghi `chunk_id`, `source_file`, `title`, `text` vào `core/rag/impl/chunks.jsonl` (file dùng chung).
- `indexer.py` đọc chunks, kiểm tra field và ID trùng, mã hóa `title + text` bằng `Qdrant/bm25`, rồi lưu sparse vector tên `bm25` và payload vào collection `telesale_policy_sparse`.
- `retriever.py` mã hóa query bằng BM25 query encoder, tìm trực tiếp top-k trong collection sparse và trả score Qdrant. Không có dense search, fusion hay reranking.
- `evaluate.py` chạy retriever trên `qa_labeled.json`, ghi results và report, đo Recall@3/5 và multi-hop full recall cùng các metric phân nhóm.

Lỗi đã sửa: evaluator trước đó import `SparseRetriever` nhầm từ `core.rag.impl.retriever` (module đó chỉ khai báo `HybridRetriever`); nay import đúng từ `core.rag_sparse.impl.retriever`. Sparse indexer/retriever cũng dùng `SPARSE_COLLECTION_NAME`, tách riêng khỏi collection hybrid. Ingest và indexer cấu hình stdout UTF-8 để tránh `UnicodeEncodeError` trên Windows.

## 2. Hybrid dense + sparse (`core/rag`)

`core/rag/impl/ingest.py` tạo chunks theo header ID. `indexer.py` mã hóa `title + text` bằng BM25 `Qdrant/bm25` (sparse vector `bm25`) và multilingual embedding `sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2` (dense vector `dense`, 384 chiều), lưu vào `telesale_policy_hybrid`.

`HybridRetriever` mã hóa query bằng cả hai encoder, truy vấn mỗi nhánh tối đa `top_k × 4`, hợp nhất ứng viên bằng Reciprocal Rank Fusion (RRF), rồi xếp hạng lại theo cosine similarity dense và trả top-k. Đây là dense-similarity reranking, không phải cross-encoder. Collection hybrid và sparse hiện tách riêng, nên có thể giữ đồng thời hai index.

## So sánh phương pháp

Sparse dựa trên khớp từ/ngữ BM25, thường phù hợp khi query nêu đúng thuật ngữ, mã, tên hoặc số liệu. Hybrid thêm tín hiệu tương đồng ngữ nghĩa để có cơ hội lấy nội dung được diễn đạt khác từ query, nhưng tăng chi phí embedding, fusion và rerank. Lợi thế ngữ nghĩa không đảm bảo tăng recall; cần đo trên bộ query mục tiêu.

| Chỉ số | Sparse BM25 | Hybrid dense + sparse | Hybrid trừ Sparse |
| --- | ---: | ---: | ---: |
| Recall@3 | 83.1% (49/59) | 78.0% (46/59) | -5.1 điểm phần trăm |
| Recall@5 | 86.4% (51/59) | 83.1% (49/59) | -3.3 điểm phần trăm |
| Multi-hop full recall@3 | 41.7% (5/12) | 33.3% (4/12) | -8.4 điểm phần trăm |
| Multi-hop full recall@5 | 50.0% (6/12) | 41.7% (5/12) | -8.3 điểm phần trăm |
| Số câu hỏi | 60 | 60 | — |

Số liệu lấy từ artifacts đã lưu trong `eval/reports`; chưa phải kết quả chạy mới sau các sửa đổi. Trong artifacts này, sparse có recall cao hơn ở các metric được báo cáo. Để so sánh chắc chắn hơn, cần chạy lại cả hai trên cùng chunks, query và top-k. Evaluator ghi `abstained=false`, `answer=""` cho mọi câu hỏi nên abstain accuracy bằng 0 không đo khả năng abstain; `version_accuracy` để null và chất lượng câu trả lời chưa được đánh giá.

## Chạy đánh giá

Qdrant cần chạy tại `localhost:6333`; model FastEmbed cần có trong cache hoặc tải được.

### Sparse BM25

```powershell
python -m core.rag_sparse.impl.ingest
python -m core.rag_sparse.impl.indexer
python -m core.rag_sparse.impl.evaluate `
  --out eval/reports/rag_results_sparse_ver.json `
  --report-out eval/reports/rag_eval_sparse_ver_report.json
```

### Hybrid dense + sparse

```powershell
python -m core.rag.impl.ingest
python -m core.rag.impl.indexer
python -m core.rag.impl.evaluate `
  --out eval/reports/rag_results_hybrid_ver.json `
  --report-out eval/reports/rag_eval_hybrid_ver_report.json
```
