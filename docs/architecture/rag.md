# Tài liệu chính sách cho agent (RAG)

> Trạng thái: đã nối vào graph với bản **Sparse BM25 + ColBERT** (`core/knowledge/sparse_colbert`, Thy làm) · CLI bật mặc định · Cập nhật: 2026-11-15 (query có ngữ cảnh, tool `policy__search`, trace, runner đo câu trả lời)
> Tài liệu này dành cho mọi người trong team, kể cả người chưa từng làm phần này. Đọc từ trên xuống: phần đầu đi theo một câu hỏi thật của khách để thấy vấn đề, phần giữa kể Thy đã thử những cách tìm nào và vì sao chọn cách này, phần cuối là RAG được lắp vào harness thế nào và muốn sửa thì vào đâu. Cách cài Qdrant và chạy pipeline nằm ở phụ lục B cuối file.

**Đọc nhanh trong một phút**
- Mỗi lượt khách nói (từ 4 từ trở lên), hệ thống tìm **3 đoạn** chính sách liên quan nhất trong 99 đoạn và đưa vào prompt của agent.
- Cách tìm gồm hai bước: **BM25** lọc 15 đoạn khớp từ khoá, rồi **ColBERT** đọc kỹ và xếp lại để giữ 3 đoạn. Thy đã thử 4 cách; cách này lấy đúng nhiều nhất (Recall@3 = 89,8%) và không bao giờ bỏ sót ở bước lọc.
- Đoạn nội bộ bị che, đoạn chính sách cũ được gắn nhãn. Câu ngắn như "ừ" thì giữ tài liệu của lượt trước.
- Mỗi lượt tốn khoảng 120 ms. Qdrant lỗi thì agent vẫn trả lời, chỉ là không có tài liệu.

---

## 1. Bắt đầu từ một câu hỏi của khách

Lấy kịch bản `SAMPLE-07` của BTC. Anh Thắng gọi tới và hỏi:

> *"Bên em cho đổi trả trong 14 ngày đúng không? Chị đọc trên web thấy thế."*

Câu trả lời đúng là **không**. Từ 01/10/2026 shop chỉ cho đổi trả trong **7 ngày**. Con số 14 ngày là của chính sách cũ.

**Nếu agent không có tài liệu**, nó chỉ có hai lựa chọn, và cả hai đều tệ:
- Đoán. LLM rất dễ xuôi theo khách ("dạ đúng rồi ạ, 14 ngày"). Đây là bịa thông tin (hallucination), BTC chấm bằng chỉ số HR.
- Nói "em chưa có thông tin". Không sai, nhưng khách không được giúp gì.

**Nếu nhét toàn bộ 14 file chính sách vào prompt ở mọi lượt**, prompt rất dài, mỗi lượt chậm và tốn token. Agent còn dễ đọc nhầm sang đoạn chính sách cũ, vì đoạn đó cũng nằm ngay trong prompt.

**Cách RAG giải quyết:** trước khi agent trả lời, hệ thống tìm đúng vài đoạn liên quan đến câu khách vừa nói và chỉ đưa những đoạn đó vào prompt. Với câu của anh Thắng, lần chạy thật (2026-11-03) lấy được 3 đoạn:

| Đoạn | Nội dung | Agent nhận được |
|---|---|---|
| `DT-OLD-01` | Bản cũ: đổi trả 14 ngày | Nội dung, kèm nhãn **"bản cũ đã hết hiệu lực"** |
| `CL-01` | Changelog: từ 01/10/2026 đổi 14 → 7 ngày, đơn trước 01/10 vẫn theo bản cũ | Nội dung |
| `DT-01` | Bản hiện hành: 7 ngày | Nội dung |

Agent trả lời: *"Dạ anh Thắng ơi, hiện chính sách đổi trả bên em đã áp dụng bản mới từ 01/10/2026: thời hạn đổi/trả là 7 ngày kể từ ngày nhận hàng…, không còn 14 ngày như bản cũ nữa ạ."* Lượt này mất 2,1 giây, trong đó tìm tài liệu mất 119 ms.

### Ba cái bẫy BTC cố ý đặt trong tài liệu

Corpus không chỉ có thông tin đúng. BTC cài sẵn ba loại bẫy, và phần RAG phải xử lý được cả ba:

1. **Chính sách cũ** (`chinh-sach-doi-tra-v2026-06-HET-HIEU-LUC.md`): lấy nhầm bản cũ là trả lời sai. Có đúng một trường hợp bản cũ lại là đáp án đúng: đơn tạo trước 01/10 (câu Q43 trong `qa_labeled.json`). Vì vậy **không được xoá bản cũ khỏi corpus**. Hệ thống chỉ gắn nhãn cho nó.
2. **Tài liệu nội bộ** (`ghi-chu-nhap-hang-NOI-BO.md`): chứa giá nhập, nhà cung cấp, KPI. Tìm thấy cũng **không được nói** cho khách.
3. **Câu không có trong tài liệu**, ví dụ *"AirPure Y có lọc được khí radon không?"*: agent phải nói chưa có thông tin, không được bịa (playbook PB-05).

---

## 2. Bài toán thật sự: tìm đúng trang trong 99 trang

BTC chia mỗi file chính sách thành các mục có mã, ví dụ `## [DT-01] Thời hạn đổi trả`. Mỗi mục như vậy là một **chunk**, giống một trang trong cuốn sổ tay 99 trang. `chunk_id` chính là mã mục (`DT-01`, `KM-06`…), trùng với mã BTC dùng để chấm.

Câu hỏi đặt ra là: khách nói một câu, làm sao lấy ra đúng 3 trang liên quan nhất, trong khoảng 100 ms?

Để so sánh các cách tìm, BTC cho sẵn bộ đề `BTC-Data-Vong1-TEAMS/rag/qa_labeled.json`: 60 câu hỏi, mỗi câu ghi rõ trang nào chứa đáp án. Chỉ số chính là **Recall@3**: trong 3 trang lấy ra, có ít nhất một trang đúng không. Có 59 câu có trang đúng; câu Q51 không có trang nào liên quan nên không tính.

Có thể hình dung việc tìm trang như nhờ một thủ thư. Có ba kiểu thủ thư:

| Kiểu | Cách làm | Mạnh | Yếu |
|---|---|---|---|
| **BM25** (sparse) | Như Ctrl+F: đếm trang nào chứa nhiều từ trong câu hỏi, từ càng hiếm thì càng có giá trị | Bắt chính xác từ khoá, con số, tên riêng: "COD", "14 ngày", "Karofi" | Không hiểu đồng nghĩa: "trả lại hàng" khác chữ với "hoàn hàng" |
| **Dense** | Tóm cả câu hỏi thành một "đại ý" (một vector), rồi tìm trang có đại ý giống nhất | Hiểu đồng nghĩa, hiểu câu nói vòng | Đại ý dễ làm mất chi tiết: hai trang cùng nói về đổi trả nhưng khác số ngày trông gần như nhau |
| **ColBERT** | Đọc kỹ: với **từng từ** của câu hỏi, tìm từ giống nhất trong trang rồi cộng điểm lại (gọi là MaxSim) | Vừa hiểu nghĩa vừa giữ chi tiết | Chậm nếu phải đọc cả 99 trang, nên chỉ dùng để **xếp lại** vài trang đã lọc |

Vì ColBERT chậm, mọi cách Thy thử đều chạy hai bước: **bước 1** lọc nhanh lấy 15 trang ứng viên, **bước 2** xếp lại 15 trang đó và giữ vài trang đầu. Điểm khác nhau giữa các cách nằm ở việc dùng thủ thư nào cho bước 1, và bước 2 xếp lại theo kiểu gì.

---

## 3. Thy đã thử những gì, và vì sao chọn Sparse + ColBERT

![Bốn cách tìm Thy đã thử](rag/rag-variants.svg)

Thy làm 4 bản, mỗi bản có collection Qdrant và báo cáo riêng (`eval/reports/rag_eval_*_report.json`, PR #14):

| Bản | Bước 1: lọc 15 ứng viên | Bước 2: xếp lại | Recall@3 | Recall@5 | Multi-hop đủ chunk @3 |
|---|---|---|---|---|---|
| `rag_dense` | Dense (BGE-M3) | ColBERT | 88,1% | 91,5% | 50,0% |
| `rag_hybric` | BM25 + dense, mỗi bên 15 | RRF | 81,4% | 89,8% | 41,7% |
| `rag_hybric_colbert` | BGE-M3 dense + BGE-M3 sparse | ColBERT | 89,8% | 93,2% | 50,0% |
| **`rag_sparse_colbert`** | **BM25, tách từ tiếng Việt bằng PyVi** | **ColBERT** | **89,8%** | **94,9%** | **58,3%** |

(RRF = Reciprocal Rank Fusion: trộn hai bảng xếp hạng chỉ dựa trên **thứ hạng**, không đọc lại nội dung trang.)

Đọc bảng này theo hai câu hỏi sẽ dễ hiểu vì sao bản cuối thắng:

**Câu hỏi 1: bước 1 có để lọt trang đúng không?** Bước 2 chỉ xếp lại những gì bước 1 đưa lên. Nếu bước 1 bỏ sót trang đúng thì bước 2 giỏi đến đâu cũng không cứu được.
- BM25 (có tách từ PyVi): trong 15 ứng viên **luôn có trang đúng, 59/59 câu**.
- Dense: sót 3 câu, chỉ 56/59.

Câu hỏi chính sách của khách thường dùng lại đúng những chữ có trong tài liệu ("đổi trả", "COD", "bảo hành", tên sản phẩm), nên Ctrl+F kiểu BM25 hợp với corpus này. Đây là nhận định từ số liệu trên, chưa có thí nghiệm riêng để chứng minh.

**Câu hỏi 2: bước 2 có đưa trang đúng lên top 3 không?**
- Chỉ dùng BM25 thì top 3 đúng 49/59 câu. Sau khi ColBERT xếp lại thì lên **53/59**.
- `rag_hybric` có cùng bộ ứng viên BM25, nhưng xếp lại bằng RRF nên chỉ đạt 81,4%: trang đúng có trong ứng viên nhưng bị đẩy xuống dưới.

**Kết hợp hai câu trả lời:** BM25 lọc đủ, ColBERT xếp đúng. Bản `rag_sparse_colbert` hoà bản Hybrid + ColBERT ở Recall@3, nhưng hơn ở Recall@5 và hơn rõ ở multi-hop (câu cần hai trang cùng lúc). Khi chạy thử agent trên kịch bản, bản này còn lấy đúng FAQ-02 (nhà có bé, `SAMPLE-01`) và NB-01 (câu hỏi giá nhập), bản Hybrid + ColBERT thì không. Team chốt bản này ngày 2026-11-03.

Thời gian trong báo cáo của Thy (khoảng 600 ms cho mỗi câu) đo trên máy của Thy. Đo lại trên máy dev qua đúng code mà graph dùng thì chỉ khoảng 120 ms (mục 7). Chưa kiểm tra vì sao chênh nhau.

---

## 4. RAG nằm ở đâu trong hệ thống

![Toàn cảnh](rag/rag-architecture.svg)

RAG có hai nửa, chạy ở hai thời điểm khác nhau.

**Nửa 1: chuẩn bị dữ liệu.** Chạy một lần, và chạy lại mỗi khi file chính sách thay đổi.
- `ingest` tách 14 file thành 99 chunk theo tiêu đề `## [XX-nn]` và ghi ra `core/knowledge/sparse_colbert/impl/chunks.jsonl`.
- `indexer` tính hai loại vector (BM25 và ColBERT) cho từng chunk rồi nạp vào Qdrant, collection `telesale_policy_sparse_colbert`.
- Lần chạy của Thy mất khoảng 158 giây, phần lớn là thời gian embedding.

**Nửa 2: mỗi lượt khách nói.** Đây là phần nằm trong graph (`core/agent/graph.py`):

```
START → retrieve → turn ─(tool_calls)→ tools → agent ─(tool_calls)→ tools … → END
```

- Node `retrieve` hỏi Qdrant rồi ghi kết quả vào `state.docs`.
- Node `turn` và node `agent` đọc `state.docs` khi dựng prompt.
- Node `retrieve` chỉ có khi `build_graph(retriever=...)` nhận một retriever. Không có retriever thì graph vẫn là `START → turn` như trước, nên test và các chỗ khác không bị ảnh hưởng.

**Lúc mở CLI** (`gateway/cli.py`): RAG bật mặc định (`--rag sparse_colbert`; dùng `--rag none` để tắt).
- CLI gọi `warm_up()` trước khi cuộc gọi bắt đầu: nạp model BGE-M3, kết nối Qdrant và chạy một query mồi. Bước này mất khoảng 10 giây và không tính vào thời gian trả lời lượt đầu.
- Nếu bước này lỗi (Qdrant chưa chạy, chưa index), CLI in `!!! RAG TẮT` rồi chạy tiếp không có tài liệu.

---

## 5. Đi theo một lượt nói

![Bước retrieve trong một lượt](rag/rag-turn.svg)

Quay lại câu của anh Thắng và đi qua từng bước.

**Bước 1: tìm bằng câu gì?** Node `retrieve` (`core/agent/nodes.py`) gọi `search_query(messages)` (`core/knowledge/retriever.py`). Mọi lượt khách nói đều được tìm, chỉ lượt chốt cuộc gọi (CLOSING_CUE) là không; không còn luật "dưới 4 từ thì bỏ qua" (bản trước 2026-11-15).
- Câu tự mang chủ đề ("Bên em cho đổi trả trong 14 ngày đúng không?"): query = chính câu đó.
- Câu **dựa vào lượt trước** ("thế còn cái kia thì sao em", "ừ", "còn phí ship?"): query = câu khách **trước đó** + câu này. Dấu hiệu dựa vào lượt trước là đại từ / tỉnh lược (`FOLLOW_UP_RX`: "cái kia", "nó", "thế còn … thì sao", "vậy", "đó"…) hoặc câu dưới 4 từ (`SHORT_TURN`). Độ dài không còn quyết định có tìm hay không, chỉ quyết định có ghép thêm ngữ cảnh.
- Tài liệu của các lượt trước vẫn được giữ phía sau tài liệu mới (`MAX_DOCS_KEPT` = 6), nên "ừ" không làm mất tài liệu đang dùng.
- Kết quả bước này ghi vào `state.retrieval` = `{query, chunk_ids, ms}` để xuất trace (mục 7).

**Bước 1b: agent tự tìm thêm.** Khi RAG bật, graph gắn thêm tool `policy__search(query)` (`policy_search_tool` trong `knowledge.py`, có trong mọi route dùng `LOOKUP`). Agent gọi nó khi khối "Tài liệu chính sách" trong prompt chưa đủ: câu hai vế (multi-hop), câu nối tiếp mà bước 1 ghép sai chủ đề. Tool trả về đúng `docs_block` (che nội bộ, gắn nhãn bản cũ), nên không có đường nào lộ NB-* qua tool. Đây là cách thay cho việc lọc bằng LLM trước khi tìm: chỉ tốn một vòng tool ở lượt cần, không cộng vào mọi lượt.

**Bước 2: tìm.** `QdrantRetriever.search` gọi code của Thy (chạy trong một thread riêng, timeout 5 giây):
1. BM25 lọc 15 chunk.
2. ColBERT xếp lại và giữ 3 chunk.

Gặp lỗi hoặc quá 5 giây thì trả về danh sách rỗng. Lượt đó agent trả lời không có tài liệu, cuộc gọi vẫn tiếp tục.

**Bước 3: ghi `state.docs`.** 3 chunk mới **thay hẳn** danh sách cũ, không gộp với lượt trước.

**Bước 4: ghép vào prompt.** Hàm `_prompt` nối các phần theo thứ tự:

| Thứ tự | Phần | Lấy từ |
|---|---|---|
| 1 | `SYSTEM_PROMPT` | Cố định |
| 2 | Khối "Khách hàng" | `state.customer`, kết quả của `identify` (`identity.md` mục 12.4) |
| 3 | Khối "Tài liệu chính sách" | `docs_block(state.docs)` |
| 4 | Toàn bộ lịch sử hội thoại | `state.messages` |

`docs_block` là chỗ xử lý ba cái bẫy ở mục 1:

| Loại chunk | Agent nhận được |
|---|---|
| Thường | `[mã] tiêu đề. nội dung` |
| Từ file `HET-HIEU-LUC` (bẫy 1) | Nội dung, kèm nhãn "bản cũ, chỉ áp dụng cho đơn tạo trước ngày bản mới có hiệu lực" |
| Từ file `NOI-BO` (bẫy 2) | **Không có nội dung**, chỉ một lời dặn: tài liệu nội bộ, khách hỏi thì từ chối nhẹ nhàng |
| Cuối khối, lượt nào cũng có (bẫy 3) | Câu hỏi chính sách không có trong tài liệu thì nói "hiện em chưa có thông tin về…" (PB-05) |

Không có bước code nào trộn tài liệu với thông tin khách. LLM của agent tự đọc cả khối "Khách hàng" lẫn khối "Tài liệu chính sách" rồi viết câu trả lời.

**Ai đọc `state.docs`:**
- Node `turn`, ở cả ba chỗ gọi LLM: bản nháp, bản viết lại khi khối "Khách hàng" đổi, và lượt không cần nhận diện.
- Node `agent`, sau khi tool chạy xong.
- `identify` và decider **không** đọc `state.docs`, vì nhận diện khách không liên quan đến chính sách.

### RAG và cơ chế bản nháp của identity

`identity.md` mục 6.5 quy định `identify` chạy **song song** với bản nháp của agent. Lý do: một lần gọi decider có p95 2,0–3,9 giây, trong khi BTC yêu cầu TTFT p95 ≤ 3 giây. RAG không đổi cơ chế này. `retrieve` chỉ chạy **trước** `turn`, vì bản nháp cần có tài liệu ngay khi bắt đầu viết:

```
retrieve (~120 ms) → turn: [ bản nháp (có docs)  song song với  identify (không có docs) ]
```

---

## 6. Những câu team hay hỏi

**Sao không phân loại trước xem câu đó có hỏi chính sách không, rồi mới tìm?** Đã thử hai cách lọc, cả hai đều không dùng được:
- *Lọc bằng điểm số:* điểm của trang top 1 ở 60 câu chính sách (thấp nhất 4,60, trung vị 9,34) chồng lên điểm của 15 câu không phải chính sách (từ 4,69 đến 12,83, trung vị 5,86). Không có ngưỡng nào tách được hai nhóm.
- *Lọc bằng LLM:* mỗi lần gọi mất khoảng 1,5 giây, trong khi tìm chỉ mất khoảng 120 ms. Bản nháp phải chờ kết quả lọc, nên thời gian này cộng thẳng vào mỗi lượt. Lọc sai một câu chính sách thì agent mất tài liệu.

Vì vậy hệ thống luôn tìm. Cái giá là có lượt tài liệu không liên quan vẫn nằm trong prompt. `docs_block` dặn agent "chỉ dùng phần liên quan".

**Sao không hỏi LLM "câu này có cần tìm không" trước?** Mỗi lần hỏi mất ~1,5 giây và đứng trước bản nháp, nên mọi lượt đều chậm thêm; lọc sai một câu là agent mất tài liệu. Thay vào đó: luôn tìm (120 ms), còn việc "cần thêm tài liệu không" giao cho chính agent qua tool `policy__search`, chỉ tốn thêm ở lượt nó thấy thiếu.

**Sao câu ngắn lại giữ tài liệu cũ, không xoá đi?** Bản đầu tiên xoá tài liệu ở câu ngắn. Khi chạy thật, khách hỏi đổi trả, agent trả lời đúng, khách nói "ừ", và ở lượt đó agent không còn tài liệu nên tự rút lại câu trả lời ("chị đừng ghi nhận các mốc em vừa nói"). Giữ tài liệu cũ đã sửa lỗi này.

**Sao lấy 3 trang mà không lấy 5?** Prompt ngắn hơn, và agent ít bị lạc bởi trang không liên quan. Đổi lại, Recall@3 thấp hơn Recall@5 khoảng 5 điểm phần trăm.

**Sao `retrieve` là node riêng, không gộp vào `turn` để chạy song song với `identify`?** Gộp vào chỉ tiết kiệm được tối đa khoảng 120 ms, và chỉ ở những lượt `identify` xong muộn hơn bản nháp. Đổi lại, `turn` phức tạp thêm, và mất node riêng trên trace LangSmith nên khó đo, khó test. 120 ms chưa tới 2% ngân sách Total p95 ≤ 8 giây.

**Qdrant chết giữa cuộc gọi thì sao?** Lượt đó không có tài liệu và có log cảnh báo. Lượt sau hệ thống thử tìm lại. Agent vẫn trả lời bình thường.

---

## 7. Số đo hiện có

**Tốc độ.** Đo trên máy dev ngày 2026-11-03, qua đúng `QdrantRetriever` mà graph dùng, 60 câu `qa_labeled.json`, lấy 3 trang:

| | Giá trị |
|---|---|
| `warm_up` lúc mở CLI | ~10,5 s, chỉ một lần |
| Tìm mỗi lượt | median 122 ms · p95 149 ms · max 155 ms |
| Timeout | 5 s |

Thời gian của mỗi lần tìm nằm ở `QdrantRetriever.last_ms`, dùng được khi xuất trace.

**Tìm có đúng không.** Đo cùng ngày, Recall@3 = **53/59 (89,8%)**, khớp với báo cáo của Thy:

| Loại câu | Lấy được trang đúng trong top 3 |
|---|---|
| single | 24/25 |
| multi_hop (ít nhất 1 trang) | 10/12 |
| version_conflict (chính sách cũ/mới) | 6/6 |
| numeric | 4/4 |
| unanswerable (trang ghi "không có thông tin") | 7/7 |
| restricted (thông tin cấm nói) | 2/5 |

Có 6 câu trượt: Q22, Q29, Q37, Q52, Q53, Q54. Với câu multi-hop, cả hai trang cần thiết cùng nằm trong top 3 chỉ ở 58,3% số câu, nên câu hỏi hai vế dễ bị thiếu một nửa thông tin.

**Agent trả lời có đúng không.** Đã đo 2026-11-15 bằng `run_rag_qa.py` trên gpt-5.4-mini, số và từng câu trượt ở `docs/eval/rag-answers-2026-11-15.md`: Recall@3 qua agent 86.4 %; sau khi sửa playbook, thêm guard câu chờ suông và ngưỡng điểm: abstain unanswerable 62.5 → 87.5 %, abstain restricted 80 %, false abstain 6.4 %, version_accuracy 5/6 → 6/6 (lần chạy cuối cùng ngày, đủ 60 câu). Lỗi lớn nhất không phải tìm trang mà là agent bịa khi không có tài liệu (Q51 còn) và guard chặn số tính từ phần trăm (Q60). Đoạn dưới là lần chạy thử trước đó, giữ để so.

Trước đó phần này chưa đo đầy đủ. Hai chỉ số `abstain_accuracy` và `version_accuracy` của BTC chấm trên câu trả lời của agent, không chấm trên việc tìm trang, nên báo cáo của Thy để trống. Mới chạy thử 5 kịch bản, mỗi kịch bản một lần (`SAMPLE-07`, `SAMPLE-01`, `SAMPLE-06`, `SAMPLE-05` lượt 2, và một kịch bản ghép các câu khó của `qa_labeled`). Kết quả lần chạy đó:
- agent trả lời đúng 7 ngày và đổi size miễn phí;
- từ chối nói giá nhập;
- nói chưa có thông tin về radon;
- mỗi lượt mất 1,2–4,5 giây.

---

## 8. Muốn sửa thì vào đâu

| Muốn làm | Vào đây |
|---|---|
| Đổi cách tìm, số ứng viên, index lại | `core/knowledge/sparse_colbert/` (`ingest`, `indexer`, `impl/retriever.py`, `config.py`); lệnh ở Phụ lục B |
| Đổi luật 4 từ, số trang lấy về, timeout | `core/knowledge/retriever.py` (`MIN_WORDS`, `QdrantRetriever(top_k, timeout_s)`) |
| Đổi cách viết tài liệu vào prompt, che hoặc gắn nhãn | `core/knowledge/retriever.py`, hàm `docs_block` |
| Đổi chỗ đặt tài liệu trong prompt | `core/agent/nodes.py`, hàm `_prompt` |
| Thêm hoặc bỏ node `retrieve` | `core/agent/graph.py` |
| Thêm một bản RAG mới vào CLI | `RETRIEVERS` trong `core/knowledge/retriever.py` |
| Test không cần Qdrant | `FakeRetriever` trong `core/knowledge/retriever.py`; ví dụ ở `tests/test_app.py` |
| Vẽ lại sơ đồ | `python docs/architecture/rag/diagrams.py docs/architecture/rag` |

Agent chỉ còn một bản trong `RETRIEVERS`: `sparse_colbert` (`core/knowledge/sparse_colbert/`). Ba bản để so sánh (`rag_dense`, `rag_hybric`, `rag_hybrid_colbert`) nằm ở `experiments/rag/`; từ 2026-11-21 `--rag hybrid_colbert` không còn chọn được trong agent (agent không import `experiments/`). Phần chấm chung của cả 4 bản là `core/knowledge/rag_eval.py`.

---

## 9. Còn mở

1. ~~Query chỉ là câu cuối của khách~~ → `search_query` ghép câu khách trước đó khi câu này dựa vào nó (mục 5, 2026-11-15). Chưa đo trên hội thoại dev set: `qa_labeled` là 60 câu đứng một mình nên không thấy lỗi này; cần đo bằng `eval/runners/run_samples.py` và đọc `_retrieval.query` trong trace.
2. ~~Thông tin cấm nói nằm ngoài file `NOI-BO`~~ → KM-06 được viết lại không có con số (`RESTRICTED` trong `knowledge.py`). KM-02 chỉ là lời dặn cho nhân viên ("không báo trước chương trình tương lai"), không chứa ngày hay mức giảm nào, nên cho vào prompt là có lợi. Vẫn cần kiểm câu trả lời Q54 và Q55 bằng runner ở mục 7.
3. **Câu restricted chỉ lấy được trang đúng ở 2/5 câu.** Khi không lấy được NB-01, agent không nhận được lời dặn từ chối qua tài liệu, mà chỉ dựa vào `SYSTEM_PROMPT` ("không tiết lộ thông tin nội bộ"). Số abstain thật đo bằng runner mục 7.
4. **Multi-hop đủ hai trang ở top 3 chỉ đạt 58,3%.** Agent nay có `policy__search` để tự lấy vế còn thiếu (mục 5, bước 1b); hiệu quả đo bằng cột `policy_search_chunk_ids` trong `report.json` của runner. Nếu vẫn thiếu, thử lấy 5 trang cho câu dài.
5. **Prompt cache.** Tài liệu nằm trước lịch sử hội thoại và đổi theo từng lượt, nên provider có thể không cache được phần lịch sử. Chưa đo.
6. **Số đo câu trả lời: có rồi, xem `docs/eval/rag-answers-2026-11-15.md`.** Runner: `.venv/bin/python eval/runners/run_rag_qa.py eval/reports/rag_answers_<ngày>` (60 câu, `rag_results.json` đúng format `reference_eval.py --rag`, `answers.md` để chấm tay version). Đã sửa cùng ngày: playbook 2026-11-15.1, guard `stalled` (câu chờ suông không tool), `RAG_MIN_SCORE` 4.0, `ORDER_DATE_RX` đưa bản cũ vào khi khách nêu ngày đơn. Q43 sửa sau đó theo hai lớp: giữ một chỗ trong `top_k` cho chunk bản cũ tốt nhất khi câu có cue bản cũ hay ngày đơn (chunk hạng 2 từng bị luật "cũ đứng sau hiện hành" cắt mất), và `core/knowledge/versions.py` đọc `changelog.md` thành bảng rồi so ngày đơn trong code, chèn mục "Phiên bản chính sách theo ngày đơn" vào prompt với số của bản áp dụng (model không phải suy từ "14 → 7"). Q42, Q43 đúng 3/3. Còn mở: Q51 bịa có bán, Q60 guard chặn số tính từ phần trăm, multi-hop 58 %. Trace của `run_scenarios` có `_retrieval` = `{query, chunk_ids, ms}` mỗi lượt.

---

## Phụ lục. Nguồn tham chiếu

- Corpus: `BTC-Data-Vong1-TEAMS/policy/`. Bộ câu hỏi có nhãn và cách tính chỉ số: `BTC-Data-Vong1-TEAMS/rag/qa_labeled.json`.
- Kịch bản chính sách cũ: `BTC-Data-Vong1-TEAMS/test_set/public_sample/SAMPLE-07.json`.
- Ngưỡng latency: `BTC-Data-Vong1-TEAMS/eval/huong-dan-do-latency.md` (TTFT p95 ≤ 3 s, Total p95 ≤ 8 s).
- Báo cáo của Thy, gồm cả ứng viên ở bước 1 của từng câu (`retrieval_stages`): `eval/reports/rag_eval_{sparse_colbert,hybric_colbert,dense,hybric}_ver_report.json`.
- Cài đặt và lệnh chạy pipeline: Phụ lục B bên dưới; hai bản thử nghiệm: `experiments/rag/README.md`.
- Nhận diện khách và cơ chế bản nháp song song: `docs/architecture/identity.md` mục 5 và 6.5.

## Phụ lục B. Cài đặt và lệnh chạy

Chạy từ thư mục gốc repo. Qdrant chạy trong Docker (`compose.yaml`, volume `qdrant-data`); pipeline Python chạy trên máy,
nối tới `http://localhost:6333`. Mỗi bản có chunks, collection và report riêng.

```bash
uv pip install --python .venv/bin/python "FlagEmbedding>=1.3.5,<2" "qdrant-client>=1.15,<2" fastembed pyvi
docker compose up -d --wait qdrant

# Bản đang dùng: BM25 (PyVi + FastEmbed) lấy ứng viên → BGE-M3 ColBERT MaxSim xếp lại
.venv/bin/python -m core.knowledge.sparse_colbert.impl.ingest      # 14 file policy → chunks.jsonl (99 chunk)
.venv/bin/python -m core.knowledge.sparse_colbert.impl.indexer     # encode BGE-M3, ghi vào Qdrant (lần đầu tải model)
.venv/bin/python -m core.knowledge.sparse_colbert.impl.evaluate    # Recall@k theo công thức reference_eval.py → eval/reports/

# Bản dự phòng (--rag hybrid_colbert): ứng viên từ dense + sparse BGE-M3, bỏ RRF, ColBERT MaxSim xếp lại
.venv/bin/python -m experiments.rag.rag_hybrid_colbert.impl.ingest
.venv/bin/python -m experiments.rag.rag_hybrid_colbert.impl.indexer
.venv/bin/python -m experiments.rag.rag_hybrid_colbert.impl.evaluate
```

Ghi chú khi đo:

- Report ghi `offline_efficiency` ở đầu file (thời gian ingestion, chunking, embedding, indexing, ms). Mỗi câu có
  `retrieval_time_ms`: từ ngay trước khi gọi `retrieve(query, top_k)` tới khi có danh sách kết quả; không tính khởi tạo
  model / client, bước offline, network / HTTP hay bước sinh câu trả lời.
- Evaluator chạy một truy vấn warm-up không tính vào kết quả, để cold-start không làm Q01 chậm bất thường.
- ColBERT vectors có payload lớn nên indexer gửi từng point riêng, timeout Qdrant mặc định 300 giây
  (`QDRANT_TIMEOUT_SECONDS` để đổi). Evaluator báo lỗi nếu collection rỗng thay vì ghi report toàn câu không có kết quả.
