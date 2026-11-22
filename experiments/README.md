# experiments/

Code đã thử nhưng **không nằm trên đường chạy của agent**. Giữ lại để tái lập số đo và so sánh; agent, CLI và
`run_eval.py` không import gì từ đây. Thứ gì được dùng lại thì chuyển vào `core/` kèm test.

| Folder | Nội dung | Vì sao không ở `core/` |
|---|---|---|
| `rag/rag_dense/` | Dense BGE-M3 lấy ứng viên → ColBERT xếp lại | Thua `rag_sparse_colbert` ở Recall@5 và multi-hop (`docs/architecture/rag/README.md` mục 3) |
| `rag/rag_hybric/` | BM25 + dense, hợp nhất bằng RRF (`REPORT.md`) | RRF đẩy trang đúng xuống dưới: Recall@3 81,4% |
| `normalization/` | Playground seq2seq yammdd (`benchmark_playground_yammdd.py`, `try_samples.py`, `smoke_test.py`), evaluator text-only cũ (`evaluate.py`), hai bản ITN thay thế (`itn.py`, `structured_itn.py`) | Pipeline dùng `core.speech.itn` (99,8% so với 53,9% của `StructuredITN` trên 586 giá trị entity, commit `b3d6878`); số đo ASR + chuẩn hóa hiện hành là `eval/runners/normalize_check.py` |

Test của `normalization/` vẫn chạy trong `pytest` (`testpaths`), để code ở đây không hỏng âm thầm.
