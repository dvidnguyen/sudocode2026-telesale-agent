# Hybrid RAG — PyVi BM25 + BGE-M3 + RRF

## Mục tiêu và phạm vi

Pipeline kết hợp lexical retrieval BM25 và semantic dense retrieval. Qdrant lấy ứng viên riêng từ mỗi nhánh, hợp nhất thứ hạng bằng Reciprocal Rank Fusion (RRF), rồi trả trực tiếp top 5 theo thứ tự fused ranking. Pipeline không chạy MiniLM hoặc Bi-Encoder reranking sau RRF.

## Luồng xử lý

### 1. Ingest

Đọc Markdown trong `BTC-Data-Vong1-TEAMS/policy/`, chia chunk theo heading có ID như `[DT-03]`, rồi lưu `chunk_id`, `source_file`, `source_note`, `title`, `text` vào `experiments/rag/rag_hybric/impl/chunks.jsonl`. `source_note` là phần đầu tài liệu trước chunk ID đầu tiên.

### 2. Indexing

Mỗi chunk được xử lý thành hai vectors và lưu cùng payload trong collection `telesale_policy_hybrid`:

| Vector | Cách tạo | Mục đích |
| --- | --- | --- |
| Sparse `bm25` | PyVi tokenize `source_note + title + text` → FastEmbed `Qdrant/bm25`; stemming và stopword removal tắt; Qdrant IDF modifier bật | Lexical matching |
| Dense `dense` | `BAAI/bge-m3`, `max_seq_length=512`, normalized embedding | Semantic matching |

Dense document embeddings được tính từ `source_note + title + text` trong indexing và lưu bền vững trong Qdrant. Dense dimension là 1024, distance metric là cosine. Payload mỗi point gồm `chunk_id`, `source_file`, `source_note`, `title`, `text`.

### 3. Retrieval hai nhánh

- **BM25:** query được tokenize bằng PyVi rồi lấy tối đa 20 chunks theo sparse score.
- **Dense:** query được encode bằng BGE-M3 rồi lấy tối đa 20 chunks theo cosine similarity với document embeddings đã lưu.
- Mỗi nhánh có giới hạn candidate độc lập là `RETRIEVAL_CANDIDATE_LIMIT=20`; cùng một chunk có thể xuất hiện trong cả hai danh sách.

### 4. RRF và kết quả

Qdrant hợp nhất sparse và dense prefetch bằng `Fusion.RRF`, rồi trả trực tiếp tối đa 5 kết quả cuối. Các chunk trùng giữa hai nhánh được hợp nhất theo point; không có vòng rerank thứ hai.

$$
RRF(d)=\sum_{r\in R}\frac{1}{k+rank_r(d)}
$$

`d` là document, `R` là các danh sách nhánh, `rank_r(d)` là vị trí document trong nhánh. Code không truyền tham số smoothing `k` riêng nên dùng mặc định Qdrant; con số 60 chỉ thường được dùng làm giá trị thử nghiệm và không nên xem là cấu hình xác nhận ở đây.

Report lưu `bm25_candidate_chunk_ids`, `dense_candidate_chunk_ids`, `rrf_top_k_chunk_ids` cho từng câu để xem ID từng giai đoạn mà không lưu nội dung chunk lặp lại.

## Cấu hình triển khai

| Tham số | Giá trị đang dùng | Ý nghĩa |
| --- | --- | --- |
| `QDRANT_URL` | `http://localhost:6333` mặc định | Qdrant endpoint; override qua environment |
| `COLLECTION_NAME` | `telesale_policy_hybrid` | Collection sparse + dense + payload |
| Sparse vector | `bm25` | `Qdrant/bm25` với PyVi segmentation |
| BM25 stemming / stopwords | Tắt / tắt | Dùng từ đã segment tiếng Việt |
| Qdrant sparse modifier | `IDF` | IDF tính trên collection |
| Dense vector | `dense` | Tên vector BGE-M3 trong Qdrant |
| `DENSE_MODEL_NAME` | `BAAI/bge-m3` | Encoder cho dense query/document embeddings |
| `DENSE_MAX_SEQ_LENGTH` | `512` | Giới hạn input khi indexing và encode query |
| Dense dimension / distance | `1024` / cosine | Schema vector Qdrant |
| `RETRIEVAL_CANDIDATE_LIMIT` | `20` mỗi nhánh | Tối đa 20 BM25 + tối đa 20 dense candidates |
| `DEFAULT_TOP_K` / evaluator `--top-k` | `5` | Số kết quả sau RRF |
| Fusion | `Qdrant Fusion.RRF` | Qdrant default; không truyền `k` riêng |
| Score threshold | Không áp dụng | Hai nhánh lấy candidates bằng giới hạn top 20 |
| Reranker sau fusion | Không có | Trả top 5 theo thứ tự RRF |

Indexer xóa và tạo lại collection `telesale_policy_hybrid`; chạy indexer sẽ thay thế dữ liệu hiện có trong collection. Document embedding và model load không thuộc latency truy vấn.

Lần index gần nhất tạo **99 points** từ các policy chunks; upload theo batch 64 points.

## Đánh giá BTC

Evaluator dùng `BTC-Data-Vong1-TEAMS/rag/qa_labeled.json`. Metric hiện có gồm Recall@3/@5, multi-hop full recall@3/@5, by-type Recall@5, các metric abstain, `version_accuracy` và retrieval latency.

- **Recall@k:** có ít nhất một relevant chunk trong top-k. Có 59/60 câu có relevant IDs để tính Recall.
- **Multi-hop full recall@k:** toàn bộ relevant chunks của câu multi-hop nằm trong top-k; mẫu có 12 câu.
- **by_type_recall@5:** Recall@5 cho `single`, `multi_hop`, `version_conflict`, `numeric`.
- **Abstain metrics:** Hybrid retriever hiện luôn trả `abstained=false`; các chỉ số abstain không đánh giá được hành vi từ chối.
- **Version accuracy:** `null`, cần judge câu trả lời theo `expected_answer`; evaluator hiện chỉ chấm retrieval.

Latency trong report được đo riêng quanh `retriever.retrieve(...)`: query BM25 encoding, BGE-M3 query encoding, Qdrant hai nhánh và RRF. Không gồm khởi tạo/tải model, ingest hoặc indexing. Evaluator thực hiện thêm truy vấn nhánh độc lập để ghi candidate IDs sau khi dừng đồng hồ latency; phần debug này không nằm trong latency báo cáo. Lần query đầu tiên có thể có thời gian khởi động cao, do đó report kèm median/p95.

### Kết quả gần nhất

Chạy trên 60 câu với BM25 top 20 + dense top 20 → RRF top 5. Chi tiết theo câu và chunk IDs nằm trong [rag_eval_hybric_ver_report.json](../../../eval/reports/rag_eval_hybric_ver_report.json); output qid nằm trong [rag_results_hybric_ver.json](../../../eval/reports/rag_results_hybric_ver.json).

| Metric | Kết quả |
| --- | ---: |
| Recall@3 | 84,7% (50/59) |
| Multi-hop full recall@3 | 41,7% (5/12) |
| Recall@5 | 96,6% (57/59) |
| Multi-hop full recall@5 | 66,7% (8/12) |
| by_type_recall@5 — single | 100,0% |
| by_type_recall@5 — multi_hop | 100,0% |
| by_type_recall@5 — version_conflict | 100,0% |
| by_type_recall@5 — numeric | 100,0% |
| Mean retrieval latency | 499,872 ms |
| Median / p95 latency | 378,183 / 1.142,080 ms |
| Min / max latency | 277,381 / 3.787,742 ms |
| Abstain accuracy / false abstain | 0,0% / 0,0% |
| Abstain rate — unanswerable / restricted | 0,0% / 0,0% |
| Version accuracy | `null` |

Max latency là câu query đầu tiên trong lượt đo (3.787,742 ms), cao hơn đáng kể so với median; model đã khởi tạo trước vòng query. Từng latency có thể dao động theo máy, trạng thái Qdrant và tải hệ thống.

## Chạy pipeline

Từ thư mục gốc repository, bật Qdrant trước. Ingest và indexer sẽ làm mới chunk data và rebuild Hybrid collection.

```powershell
python -m experiments.rag.rag_hybric.impl.ingest
python -m experiments.rag.rag_hybric.impl.indexer
python -m experiments.rag.rag_hybric.impl.evaluate `
  --qa BTC-Data-Vong1-TEAMS/rag/qa_labeled.json `
  --out eval/reports/rag_results_hybric_ver.json `
  --report-out eval/reports/rag_eval_hybric_ver_report.json `
  --top-k 5
```
