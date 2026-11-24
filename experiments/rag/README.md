# RAG: các bản thử nghiệm

Hai bản RAG chỉ còn để so sánh. Bản agent dùng nằm ở `core/knowledge/sparse_colbert/` (mặc định) và `experiments/rag/rag_hybrid_colbert/`,
cách cài và lệnh chạy ở `docs/architecture/rag/README.md` phụ lục B. Cả 4 bản chấm bằng chung `core/knowledge/rag_eval.py` (công thức
`rag_eval` của BTC `reference_eval.py`), nên số đo so được với nhau. Kết quả: `eval/reports/rag_comparison_report.md`.

```bash
docker compose up -d --wait qdrant

# Dense BGE-M3 → ColBERT MaxSim (chỉ encode dense + ColBERT, không có vector sparse)
.venv/bin/python -m experiments.rag.rag_dense.impl.ingest
.venv/bin/python -m experiments.rag.rag_dense.impl.indexer
.venv/bin/python -m experiments.rag.rag_dense.impl.evaluate     # → eval/reports/rag_*_dense_ver*.json

# BM25 (PyVi) + dense BGE-M3, mỗi bên 15 ứng viên, hợp nhất bằng Qdrant Fusion.RRF, không rerank
.venv/bin/python -m experiments.rag.rag_hybric.impl.ingest
.venv/bin/python -m experiments.rag.rag_hybric.impl.indexer
.venv/bin/python -m experiments.rag.rag_hybric.impl.evaluate \
  --out eval/reports/rag_results_hybric_ver.json --report-out eval/reports/rag_eval_hybric_ver_report.json
```

Với Hybrid RRF, phần lấy diagnostics của từng nhánh chỉ chạy sau khi đã đo xong mọi câu, nên không nằm trong
`retrieval_time_ms`.
