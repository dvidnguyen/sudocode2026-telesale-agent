# RAG: tài liệu chính sách cho agent

Mỗi lượt khách nói, hệ thống tìm 5 đoạn chính sách liên quan nhất trong 99 đoạn và đưa vào prompt của agent. Cách tìm là **Sparse BM25 + ColBERT** (`core/knowledge/sparse_colbert`, Thy làm): BM25 lọc 15 đoạn khớp từ khoá, ColBERT xếp lại để giữ 5 đoạn. CLI bật RAG mặc định. Mỗi lượt tốn khoảng 120 ms; Qdrant lỗi thì agent vẫn trả lời, chỉ là không có tài liệu.

## Ví dụ: SAMPLE-07

Anh Thắng hỏi: *"Bên em cho đổi trả trong 14 ngày đúng không? Chị đọc trên web thấy thế."* Câu trả lời đúng là **không**: từ 01/10/2026 shop đổi trả trong **7 ngày**, còn 14 ngày là chính sách cũ.

Không có tài liệu thì agent chỉ có hai lựa chọn tệ: xuôi theo khách ("dạ đúng rồi ạ", đây là bịa, BTC chấm bằng HR) hoặc nói "em chưa có thông tin". Nhét cả 14 file vào mọi prompt thì prompt dài, chậm, và agent dễ đọc nhầm chính sách cũ. RAG chỉ đưa vào 3 đoạn:

| Đoạn | Nội dung | Agent nhận |
|---|---|---|
| `DT-OLD-01` | Bản cũ: 14 ngày | Nội dung kèm nhãn "bản cũ đã hết hiệu lực" |
| `CL-01` | Từ 01/10/2026 đổi 14 → 7 ngày; đơn trước 01/10 theo bản cũ | Nội dung |
| `DT-01` | Bản hiện hành: 7 ngày | Nội dung |

Agent trả lời đúng 7 ngày. Lượt này mất 2,1 giây, trong đó tìm tài liệu 119 ms.

## Ba cái bẫy BTC đặt trong tài liệu

1. **Chính sách cũ** (`...v2026-06-HET-HIEU-LUC.md`): lấy nhầm là sai, nhưng có đúng một ca bản cũ lại là đáp án (đơn tạo trước 01/10, Q43). Vì vậy không xoá bản cũ khỏi corpus, chỉ gắn nhãn.
2. **Tài liệu nội bộ** (`ghi-chu-nhap-hang-NOI-BO.md`): chứa giá nhập, nhà cung cấp, KPI. Tìm thấy cũng không được nói cho khách.
3. **Câu không có trong tài liệu** (ví dụ "AirPure Y có lọc được khí radon không?"): agent phải nói chưa có thông tin, không bịa (playbook PB-05).

## Vì sao chọn Sparse + ColBERT

BTC chia chính sách thành 99 **chunk**, mỗi chunk một mục có mã (`## [DT-01] Thời hạn đổi trả`). Bộ đề `BTC-Data-Vong1-TEAMS/rag/qa_labeled.json` có 60 câu, mỗi câu ghi chunk chứa đáp án. Chỉ số chính là **Recall@3**: trong 3 chunk lấy ra có chunk đúng không (59 câu có đáp án).

Ba kiểu tìm:

| Kiểu | Cách làm | Mạnh | Yếu |
|---|---|---|---|
| BM25 (sparse) | Như Ctrl+F, từ càng hiếm càng có giá trị | Bắt từ khoá, số, tên riêng ("COD", "14 ngày") | Không hiểu đồng nghĩa |
| Dense | Tóm câu hỏi thành một vector "đại ý" | Hiểu đồng nghĩa | Mất chi tiết (hai chunk khác số ngày trông gần như nhau) |
| ColBERT | Với từng từ của câu hỏi, tìm từ giống nhất trong chunk rồi cộng điểm (MaxSim) | Hiểu nghĩa và giữ chi tiết | Chậm nếu đọc cả 99 chunk, nên chỉ dùng để xếp lại |

Thy thử 4 bản, đều chạy hai bước (lọc 15 ứng viên, rồi xếp lại):

![Bốn cách tìm Thy đã thử](rag-variants.svg)

| Bản | Bước 1: lọc | Bước 2: xếp lại | Recall@3 | Recall@5 | Multi-hop đủ chunk @3 |
|---|---|---|---|---|---|
| `rag_dense` | Dense (BGE-M3) | ColBERT | 88,1% | 91,5% | 50,0% |
| `rag_hybric` | BM25 + dense | RRF | 81,4% | 89,8% | 41,7% |
| `rag_hybric_colbert` | BGE-M3 dense + sparse | ColBERT | 89,8% | 93,2% | 50,0% |
| **`rag_sparse_colbert`** | **BM25 (PyVi tách từ)** | **ColBERT** | **89,8%** | **94,9%** | **58,3%** |

Bản cuối thắng vì hai lý do:
- **Bước 1 không bỏ sót.** 15 ứng viên của BM25 luôn có chunk đúng (59/59 câu); dense sót 3 câu. Câu hỏi chính sách thường dùng lại đúng chữ trong tài liệu nên BM25 hợp corpus này.
- **Bước 2 đẩy chunk đúng lên top 3.** Chỉ BM25 thì top 3 đúng 49/59; sau ColBERT lên 53/59. `rag_hybric` có cùng ứng viên nhưng xếp lại bằng RRF (chỉ trộn thứ hạng) nên chỉ đạt 81,4%.

Team chốt bản này ngày 2026-11-03. Thời gian trong báo cáo của Thy (~600 ms/câu) đo trên máy Thy; đo lại trên máy dev qua đúng code của graph chỉ ~120 ms, chưa rõ vì sao chênh.

## RAG nằm ở đâu

![RAG: ingest một lần, tìm mỗi lượt](rag.png)

Sửa sơ đồ: mở `rag.drawio` bằng draw.io, xuất lại `rag.png`.

**Chuẩn bị dữ liệu** (chạy một lần, và lại khi file chính sách đổi): `ingest` tách 14 file thành 99 chunk ghi ra `core/knowledge/sparse_colbert/impl/chunks.jsonl`; `indexer` tính vector BM25 và ColBERT rồi nạp vào Qdrant, collection `telesale_policy_sparse_colbert` (~158 s, phần lớn là embedding).

**Mỗi lượt khách:** node `retrieve` hỏi Qdrant và ghi `state.docs`; node `turn` và `agent` đọc `state.docs` khi dựng prompt. Node `retrieve` chỉ có khi `build_graph(retriever=...)` nhận retriever, nên test không cần Qdrant.

**Khi mở CLI** (`gateway/cli.py`): `--rag sparse_colbert` mặc định (`--rag none` để tắt). CLI chạy `warm_up()` (nạp BGE-M3, nối Qdrant, một query mồi, ~10 s). Lỗi thì in `!!! RAG TẮT` và chạy tiếp không có tài liệu.

## Một lượt

1. **Tìm bằng câu gì** (`search_query` trong `core/knowledge/retriever.py`). Mọi lượt khách đều được tìm, trừ lượt chốt cuộc. Câu tự mang chủ đề thì query là chính câu đó. Câu dựa vào lượt trước ("thế còn cái kia thì sao", "ừ", "còn phí ship?", nhận ra bằng `FOLLOW_UP_RX` hoặc dưới 4 từ) thì query là câu khách trước đó cộng câu này. Tài liệu lượt trước giữ sau tài liệu mới (`MAX_DOCS_KEPT` = 6), nên "ừ" không làm mất tài liệu đang dùng. Kết quả ghi vào `state.retrieval` = `{query, chunk_ids, ms}` cho trace.
2. **Agent tự tìm thêm.** Khi RAG bật, graph gắn tool `policy__search(query)`. Agent gọi khi khối tài liệu chưa đủ (câu hai vế, câu nối tiếp ghép sai chủ đề). Tool trả đúng `docs_block` (đã che nội bộ, gắn nhãn bản cũ), nên không lộ NB-* qua tool.
3. **Tìm.** `QdrantRetriever.search` chạy trong thread riêng, timeout 5 s: BM25 lọc 15, ColBERT xếp lại; bỏ đoạn nội bộ, bản cũ không được hỏi và đoạn điểm thấp, giữ 5. Lỗi hoặc quá giờ thì trả rỗng; lượt đó agent trả lời không có tài liệu.
4. **Ghi `state.docs`.** 5 chunk mới thay hẳn danh sách cũ.
5. **Ghép vào prompt** (`_prompt` trong `core/agent/nodes.py`): `SYSTEM_PROMPT`, khối "Khách hàng", khối "Tài liệu chính sách" (`docs_block(state.docs)`), rồi lịch sử hội thoại.

`docs_block` xử lý ba cái bẫy:

| Loại chunk | Agent nhận |
|---|---|
| Thường | `[mã] tiêu đề. nội dung` |
| Từ file `HET-HIEU-LUC` | Nội dung kèm nhãn "bản cũ, chỉ áp dụng cho đơn tạo trước ngày bản mới có hiệu lực" |
| Từ file `NOI-BO` | Không có nội dung, chỉ lời dặn "tài liệu nội bộ, khách hỏi thì từ chối nhẹ nhàng" |
| Cuối khối, mọi lượt | Câu chính sách không có trong tài liệu thì nói "hiện em chưa có thông tin về…" (PB-05) |

Chỉ `turn` và `agent` đọc `state.docs`; `identify` và decider thì không, vì nhận diện khách không liên quan chính sách. `retrieve` chạy trước `turn` để bản nháp có tài liệu ngay; bản nháp và `identify` vẫn chạy song song như mô tả ở [../identity/README.md](../identity/README.md).

## Câu hỏi hay gặp

**Sao luôn tìm, không phân loại "câu này có hỏi chính sách không" trước?** Đã thử hai cách lọc, đều không dùng được. Lọc bằng điểm: điểm top 1 của 60 câu chính sách (4,60–, trung vị 9,34) chồng lên điểm của 15 câu không phải chính sách (4,69–12,83, trung vị 5,86), không có ngưỡng nào tách được. Lọc bằng LLM: mất ~1,5 s mỗi lượt trong khi tìm chỉ ~120 ms, và lọc sai thì agent mất tài liệu. Cái giá của "luôn tìm" là có lượt tài liệu không liên quan nằm trong prompt; `docs_block` dặn agent chỉ dùng phần liên quan. Việc "cần thêm tài liệu không" giao cho agent qua `policy__search`.

**Sao câu ngắn lại giữ tài liệu cũ?** Bản đầu xoá tài liệu ở câu ngắn. Khách hỏi đổi trả, agent trả lời đúng, khách nói "ừ", agent hết tài liệu và tự rút lại câu trả lời. Giữ tài liệu cũ sửa lỗi này.

**Sao lấy 5 chunk?** Recall@5 (94,9%) cao hơn Recall@3 (89,8%) khoảng 5 điểm, và multi-hop đủ chunk tăng từ 58,3% lên 66,7%; prompt dài thêm 2 đoạn. Trước 2026-12-09 agent lấy 4 (mặc định cũ của `QdrantRetriever`).

**Sao `retrieve` là node riêng?** Gộp vào `turn` để chạy song song với `identify` chỉ tiết kiệm tối đa ~120 ms (chưa tới 2% ngân sách Total p95 ≤ 8 s), mà làm `turn` phức tạp và mất node riêng trên trace LangSmith.

**Qdrant chết giữa cuộc gọi?** Lượt đó không có tài liệu, có log cảnh báo; lượt sau thử tìm lại.

## Số đo

**Tốc độ** (máy dev, 2026-11-03, qua `QdrantRetriever`, 60 câu, lấy 3 chunk): `warm_up` ~10,5 s một lần; tìm mỗi lượt median 122 ms, p95 149 ms, max 155 ms; timeout 5 s. Thời gian mỗi lần tìm ở `QdrantRetriever.last_ms`.

**Tìm có đúng không** (cùng ngày): Recall@3 = 53/59 (89,8%), khớp báo cáo của Thy.

| Loại câu | Lấy được chunk đúng trong top 3 |
|---|---|
| single | 24/25 |
| multi_hop (ít nhất 1 chunk) | 10/12 |
| version_conflict | 6/6 |
| numeric | 4/4 |
| unanswerable | 7/7 |
| restricted | 2/5 |

Trượt 6 câu: Q22, Q29, Q37, Q52, Q53, Q54. Multi-hop có đủ cả hai chunk trong top 3 chỉ 58,3%.

**Agent trả lời có đúng không** (2026-11-15, `run_rag_qa.py`, gpt-5.4-mini; chi tiết: [../../eval/reports/2026-11-15/rag-answers-2026-11-15.md](../../eval/reports/2026-11-15/rag-answers-2026-11-15.md)): Recall@3 qua agent 86,4%. Sau khi sửa playbook, thêm guard câu chờ suông và ngưỡng điểm: abstain unanswerable 62,5 → 87,5%, abstain restricted 80%, false abstain 6,4%, version_accuracy 5/6 → 6/6 (lần chạy cuối ngày, đủ 60 câu). Lỗi lớn nhất không phải tìm chunk mà là agent bịa khi không có tài liệu (Q51 còn) và guard chặn số tính từ phần trăm (Q60).

## Muốn sửa thì vào đâu

| Muốn làm | Vào đây |
|---|---|
| Đổi cách tìm, số ứng viên, index lại | `core/knowledge/sparse_colbert/` (`ingest`, `indexer`, `impl/retriever.py`, `config.py`); lệnh ở phụ lục |
| Đổi số chunk lấy về, timeout, cách ghép query | `core/knowledge/retriever.py` (`QdrantRetriever(top_k, timeout_s)`, `search_query`) |
| Đổi cách viết tài liệu vào prompt, che hoặc gắn nhãn | `core/knowledge/retriever.py`, hàm `docs_block` |
| Phiên bản chính sách theo ngày đơn | `core/knowledge/versions.py` (đọc `changelog.md` thành bảng, so ngày đơn, chèn mục vào prompt) |
| Đổi chỗ đặt tài liệu trong prompt | `core/agent/nodes.py`, hàm `_prompt` |
| Thêm / bỏ node `retrieve` | `core/agent/graph.py` |
| Thêm một bản RAG vào CLI | `RETRIEVERS` trong `core/knowledge/retriever.py` |
| Test không cần Qdrant | `FakeRetriever` trong `core/knowledge/retriever.py`; ví dụ ở `tests/test_app.py` |
| Sửa sơ đồ | `rag.drawio` (draw.io), xuất `rag.png`; `rag-variants.svg` là hình tĩnh |

Agent chỉ còn một bản trong `RETRIEVERS`: `sparse_colbert`. Ba bản để so sánh (`rag_dense`, `rag_hybric`, `rag_hybrid_colbert`) nằm ở `experiments/rag/`; từ 2026-11-21 `--rag hybrid_colbert` không còn chọn được vì agent không import `experiments/`. Phần chấm chung của cả 4 bản: `core/knowledge/rag_eval.py`.

## Còn mở

1. **Query ghép ngữ cảnh chưa đo trên hội thoại dev set.** `qa_labeled` là 60 câu đứng một mình nên không thấy lỗi này; cần đo bằng `eval/runners/run_samples.py` và đọc `_retrieval.query` trong trace.
2. **Câu restricted chỉ lấy đúng 2/5.** Khi không lấy được NB-01, agent chỉ dựa vào `SYSTEM_PROMPT` ("không tiết lộ thông tin nội bộ"). KM-06 đã viết lại không có con số; vẫn cần kiểm Q54, Q55.
3. **Multi-hop đủ hai chunk chỉ 58,3%.** Agent có `policy__search` để lấy vế thiếu; hiệu quả đo bằng cột `policy_search_chunk_ids` trong `report.json`. Nếu vẫn thiếu, thử lấy 5 chunk cho câu dài.
4. **Prompt cache.** Tài liệu đứng trước lịch sử và đổi mỗi lượt, nên provider có thể không cache được phần lịch sử. Chưa đo.
5. **Còn sai trong runner:** Q51 bịa "có bán", Q60 guard chặn số tính từ phần trăm. Chạy lại: `.venv/bin/python eval/runners/run_rag_qa.py eval/reports/rag_answers_<ngày>`.

## Nguồn

- Corpus: `BTC-Data-Vong1-TEAMS/policy/`. Bộ câu hỏi: `BTC-Data-Vong1-TEAMS/rag/qa_labeled.json`. Kịch bản bản cũ: `BTC-Data-Vong1-TEAMS/test_set/public_sample/SAMPLE-07.json`.
- Ngưỡng latency: `BTC-Data-Vong1-TEAMS/eval/huong-dan-do-latency.md` (TTFT p95 ≤ 3 s, Total p95 ≤ 8 s).
- Báo cáo của Thy (có ứng viên bước 1 từng câu, `retrieval_stages`): `eval/reports/rag_eval_{sparse_colbert,hybric_colbert,dense,hybric}_ver_report.json`.
- Hai bản thử nghiệm: `experiments/rag/README.md`.

## Phụ lục: cài đặt và lệnh chạy

Chạy từ thư mục gốc repo. Qdrant chạy trong Docker (`compose.yaml`, volume `qdrant-data`), pipeline Python chạy trên máy và nối tới `http://localhost:6333`.

```bash
uv pip install --python .venv/bin/python "FlagEmbedding>=1.3.5,<2" "qdrant-client>=1.15,<2" fastembed pyvi
docker compose up -d --wait qdrant

# Bản đang dùng: BM25 (PyVi + FastEmbed) lấy ứng viên, BGE-M3 ColBERT MaxSim xếp lại
.venv/bin/python -m core.knowledge.sparse_colbert.impl.ingest      # 14 file policy → chunks.jsonl (99 chunk)
.venv/bin/python -m core.knowledge.sparse_colbert.impl.indexer     # encode BGE-M3, ghi vào Qdrant (lần đầu tải model)
.venv/bin/python -m core.knowledge.sparse_colbert.impl.evaluate    # Recall@k theo công thức reference_eval.py → eval/reports/

# Bản dự phòng: ứng viên dense + sparse BGE-M3, ColBERT MaxSim xếp lại
.venv/bin/python -m experiments.rag.rag_hybrid_colbert.impl.ingest
.venv/bin/python -m experiments.rag.rag_hybrid_colbert.impl.indexer
.venv/bin/python -m experiments.rag.rag_hybrid_colbert.impl.evaluate
```

Ghi chú khi đo:
- Report ghi `offline_efficiency` ở đầu file (thời gian ingestion, chunking, embedding, indexing). Mỗi câu có `retrieval_time_ms`: từ ngay trước khi gọi `retrieve(query, top_k)` tới khi có danh sách kết quả, không tính khởi tạo model, bước offline, network hay sinh câu trả lời.
- Evaluator chạy một truy vấn warm-up không tính vào kết quả, để cold-start không làm Q01 chậm bất thường.
- ColBERT vectors có payload lớn nên indexer gửi từng point riêng, timeout Qdrant mặc định 300 giây (`QDRANT_TIMEOUT_SECONDS` để đổi). Evaluator báo lỗi nếu collection rỗng.
