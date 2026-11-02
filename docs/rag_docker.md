# Qdrant Docker

Docker chỉ chạy Qdrant. Các pipeline Python chạy trực tiếp trên máy host,
kết nối tới `http://localhost:6333`.

```powershell
docker compose up -d qdrant
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m pip install "FlagEmbedding>=1.3.5,<2"
```

Để chạy các pipeline, cài dependency vào môi trường Python local một lần:

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt

.\.venv\Scripts\python.exe -m core.rag_hybric.impl.ingest
.\.venv\Scripts\python.exe -m core.rag_hybric.impl.indexer
.\.venv\Scripts\python.exe -m core.rag_hybric.impl.evaluate --qa BTC-Data-Vong1-TEAMS/rag/qa_labeled.json --out eval/reports/rag_results_hybric_ver.json --report-out eval/reports/rag_eval_hybric_ver_report.json

```

Các lệnh Python ở trên chạy từ thư mục gốc repository. Mỗi pipeline giữ file chunks và collection riêng.
Qdrant lưu dữ liệu trong Docker volume `qdrant-data`.

Báo cáo evaluator ghi `offline_efficiency` ở đầu file, gồm thời gian ingestion,
chunking, embedding và indexing (ms). Mỗi query có `retrieval_time_ms` riêng,
đo từ lúc gọi retriever với query đến khi danh sách kết quả được trả về (ms), không
bao gồm khởi tạo model/client hay các bước offline. Đây là thời gian retrieval nội
bộ, không tính network/HTTP hoặc bước sinh câu trả lời. Evaluator chạy một truy vấn
warm-up trước khi đo (không tính vào kết quả) để tránh cold-start làm Q01 có latency
cao bất thường. Với Hybrid RRF, việc lấy branch diagnostics chỉ chạy sau khi đã đo
xong tất cả query và không nằm trong `retrieval_time_ms`.

## ColBERT MaxSim variants

Các biến thể ColBERT dùng collection, chunks và report riêng. BGE-M3 tạo dense,
sparse lexical weights và ColBERT token vectors trong cùng một lần encode cho
mỗi query ở các pipeline hybrid. Phiên bản `rag_dense` chỉ encode dense và
ColBERT, không tạo vector sparse. Qdrant dùng multi-vector `MAX_SIM` để rerank
ứng viên.

- `rag_sparse_colbert`: giữ PyVi + FastEmbed BM25 làm bước candidate retrieval,
  sau đó xếp hạng ứng viên bằng BGE-M3 ColBERT MaxSim.
- `rag_hybric_colbert`: lấy candidates từ nhánh dense và sparse BGE-M3, bỏ RRF,
  rồi dùng ColBERT MaxSim để xếp hạng hợp nhất.
- `rag_dense`: chỉ dùng BGE-M3 dense để lấy candidates, rồi dùng BGE-M3 ColBERT
  MaxSim rerank; collection, chunks và report được tách riêng.

ColBERT vectors có payload lớn, vì vậy indexer gửi từng point riêng và đặt timeout
Qdrant mặc định 300 giây (`QDRANT_TIMEOUT_SECONDS` có thể override). Evaluator báo
lỗi nếu collection rỗng, thay vì tạo report toàn query không có kết quả.
Trước khi đo, evaluator chạy một truy vấn warm-up không tính vào kết quả.

```powershell
.\.venv\Scripts\python.exe -m core.rag_sparse_colbert.impl.ingest
.\.venv\Scripts\python.exe -m core.rag_sparse_colbert.impl.indexer
.\.venv\Scripts\python.exe -m core.rag_sparse_colbert.impl.evaluate

.\.venv\Scripts\python.exe -m core.rag_hybric_colbert.impl.ingest
.\.venv\Scripts\python.exe -m core.rag_hybric_colbert.impl.indexer
.\.venv\Scripts\python.exe -m core.rag_hybric_colbert.impl.evaluate

.\.venv\Scripts\python.exe -m core.rag_dense.impl.ingest
.\.venv\Scripts\python.exe -m core.rag_dense.impl.indexer
.\.venv\Scripts\python.exe -m core.rag_dense.impl.evaluate
```
