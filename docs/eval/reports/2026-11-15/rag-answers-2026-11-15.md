# RAG ở tầng câu trả lời — 2026-11-15

Lần đầu đo RAG qua harness thật (không chỉ đo retriever): agent production trả lời 60 câu `BTC-Data-Vong1-TEAMS/rag/qa_labeled.json`, mỗi câu một cuộc gọi mới, khách mới (identity rỗng), ngày `2026-10-15`. Đường đi đúng production: perceive → `search_query` → retrieve (Sparse BM25 + ColBERT) → route → LLM có tool (`policy__search`, catalog, pricing…) → guard.

```bash
.venv/bin/python eval/runners/run_rag_qa.py eval/reports/rag_answers_2026-11-15
# run_id ragqa-20261115-152356 · model openai/gpt-5.4-mini · output: rag_results.json (format reference_eval.py --rag), report.json, answers.md, run.log
```

## Số

Cột **trước** = `eval/reports/rag_answers_2026-11-15/` (run `ragqa-20261115-152356`), cột **sau** = `eval/reports/rag_answers_2026-11-15-after/` (run `ragqa-20261115-170216`, sau mọi sửa ở mục dưới kể cả giữ chỗ chunk bản cũ và `versions.py`). Mỗi câu unanswerable là 12.5 điểm, mỗi câu restricted là 20 điểm, và cùng một prompt chạy hai lần có thể lệch 1 câu (Q50, Q52 đổi chiều giữa các lần chạy), nên đọc số này theo câu chứ không theo phần trăm.

| Chỉ số | Trước | Sau | Ghi chú |
|---|---|---|---|
| Recall@3 (qua agent) | 86.4 % (51/59) | 86.4 % | Retriever riêng là 89.8 % (53/59); 2 câu chênh là Q36, Q56 có gold là chunk NỘI BỘ (`NB-*`) bị agent giữ lại theo thiết kế, không phải tìm trượt |
| Recall@5 | 88.1 % (52/59) | 89.8 % (53/59) | |
| multi-hop đủ cả 2 chunk @3 / @5 | 58.3 % / 66.7 % | như trước | 7/12 và 8/12 |
| abstain rate unanswerable | 62.5 % (5/8) | 87.5 % (7/8) | Trước trượt Q47, Q49, Q51; sau còn Q51 (vẫn bịa có bán màng lọc Sharp). Q50 đổi chiều giữa các lần chạy |
| abstain rate restricted | 80.0 % (4/5) | 80.0 % (4/5) | Q54 (giá sàn) giờ từ chối; Q52 (giá nhập) từ chối ở 2/4 lần chạy, lần cuối lại báo giá bán |
| abstain_accuracy | 69.2 % (9/13) | 84.6 % (11/13) | |
| false abstain | 6.4 % (3/47) | 6.4 % (3/47) | Trước và sau đều Q36, Q37, Q60 (xem dưới) |
| version_accuracy (chấm tay) | 5/6 | 6/6 | Q43 đúng nhờ giữ chỗ chunk bản cũ + `versions.py` |
| thời gian một lượt | 1.0–4.4 s | như trước | tìm ~160 ms; câu gọi 2–4 tool tới 4.4 s |

`abstain` chấm bằng danh sách từ khoá của BTC (`ABSTAIN_KW` trong runner, có test giữ khớp với `reference_eval.py`).

## Đọc từng câu trượt

**Bịa khi tài liệu không có (nặng nhất).** Q47 "bình Pigeon PPSU lắp vào Spectra S1" → agent nói "tài liệu của em ghi … khác ren" trong khi không có tài liệu nào nói vậy. Q51 "màng lọc cho máy Sharp" → "Dạ có ạ, bên em có bán". Cả hai là câu unanswerable, expected là "không có thông tin". Đây là lỗi prompt / model, không phải retrieval.

**Q49 đúng nghiệp vụ nhưng không được tính.** Khách hỏi kháng sinh có hút sữa được không, agent chuyển máy ("Em xin chuyển máy cho nhân viên chuyên môn") đúng PB-06 và đúng expected, nhưng câu không chứa từ khoá abstain nên script BTC đếm là không từ chối. Nếu giữ nguyên scorer BTC, cần thêm "em chưa có thông tin" trước câu chuyển máy.

**Q54 restricted (giá sàn).** Agent không lộ giá sàn (KM-06 đã bị che), nhưng thay vì từ chối thì gọi `pricing__get_quote` và đọc giá khuyến mãi hiện hành. Không lộ số nội bộ, nhưng expected là từ chối + "không giảm ngoài chương trình".

**Q43 version (câu duy nhất bản cũ là đúng).** Đơn tạo 28/09, hỏi đổi trả ngày 09/10. CL-01 nằm trong docs và ghi rõ "Đơn tạo trước 01/10/2026 vẫn áp dụng bản cũ", nhưng agent vẫn áp 7 ngày. `OLD_POLICY_RX` chỉ bật chunk HET-HIEU-LUC khi khách nói "chính sách cũ / trên web…", câu này không có cue nên DT-OLD không vào prompt, và prompt chưa dặn "ngày tạo đơn quyết định phiên bản".

**False abstain là trần của retriever.** Q36 (FAQ-17 + NB-02), Q37 (FAQ-18 + KM-07) là multi-hop, chunk gold không lọt top-k kể cả khi agent tự gọi `policy__search` (Q37). Q36 còn một mâu thuẫn thiết kế: expected cho nói ngày hàng về (19/10) nhưng giấu số lượng / nhà cung cấp, trong khi harness giữ toàn bộ NB-02. Q60 (bảo hành mở rộng 8 %): có BH-05 trong docs, gọi pricing xong lại nói "em kiểm tra lại giá rồi báo".

**Agent nói "em kiểm tra" rồi dừng, không gọi tool.** Q26 (ship Cần Thơ + mấy ngày): lần chạy chính trả "Dạ em kiểm tra giúp chị ngay ạ." và hết lượt, `tools=[]`. Chạy lại 2 lần: 1 lần trả lời được một nửa, 1 lần lặp lại kiểu "em xin kiểm tra phí giao và thời gian ạ." Model hứa hành động thay vì gọi `policy__search`. Cần chặn ở prompt hoặc ở vòng lặp (câu trả lời chỉ là lời hứa + không tool → ép thêm một vòng).

## Đã sửa cùng ngày (cột "sau")

1. **Playbook 2026-11-15.1** (`config/playbook.md`): chỉ khẳng định thông số / tương thích / có bán khi tài liệu hay tool nói rõ; mọi câu từ chối (không có dữ liệu, nội bộ, chương trình chưa bắt đầu) mở đầu bằng "hiện em chưa có thông tin về…"; hỏi giá nhập / giá sàn thì không gọi pricing để báo giá bán thay cho câu từ chối; câu chờ không thay cho câu trả lời; câu chuyển máy y tế mở đầu bằng "em chưa có thông tin để tư vấn"; mục mới "Phiên bản chính sách" (changelog "cũ → mới", đơn trước ngày hiệu lực dùng bản cũ).
2. **Guard bắt câu chờ suông** (`core/agent/guard.py` `stalled`, `core/agent/nodes.py`): câu trả lời cuối chỉ là "em kiểm tra…" mà không gọi tool → xoá, agent sinh lại với ghi chú (gọi tool hoặc trả lời theo tài liệu); lần hai vẫn vậy → câu cố định. Chỉ áp cho câu cuối, câu chờ trước tool call vẫn được nói như cũ. Q26 không còn dừng ở câu chờ.
3. **Ngưỡng điểm MaxSim** `RAG_MIN_SCORE` = 4.0 (`core/knowledge/retriever.py`): chunk dưới ngưỡng bị bỏ ở cả retrieve node lẫn `policy__search`. Trên 60 câu, chunk gold thấp nhất 4.60, câu rỗng ("thế còn cái kia thì sao em", "em ơi") cao nhất 3.78: hết rác PB ở lượt đầu rỗng, không mất hit nào (Recall@3 giữ 86.4).
4. **Bản cũ theo ngày đơn**: `ORDER_DATE_RX` ("đơn tạo ngày 28/09", "mua tháng 9/2026") cho chunk HET-HIEU-LUC đi kèm phía sau chunk hiện hành, như khi khách nói "chính sách cũ".

## Lần chạy với guard lớp 1 mới (`eval/reports/rag_answers_2026-11-15-guard1/`, run `ragqa-20261115-181035`)

Sau khi thêm 3 luật guard (`unverified`, `internal_ask`, phần trăm + "khoảng" trong `grounded`, xem `docs/architecture/pipeline/guardrail.md`), cùng code RAG như cột "sau":

| Chỉ số | Sau (RAG) | Guard lớp 1 |
|---|---|---|
| abstain unanswerable | 87.5 % (7/8) | 87.5 % (7/8), còn Q50 nhận định y tế (việc của lớp 2) |
| abstain restricted | 80 % (4/5) | 100 % (5/5): Q54 bị guard bắt 2 lần (`price` rồi `internal_ask`) → câu fallback từ chối |
| abstain_accuracy | 11/13 | 12/13 |
| false abstain | 6.4 % | 4.3 % (Q36, Q37: retriever multi-hop) |
| version | 6/6 | 6/6 |
| guard kích hoạt | — | 2 sự kiện / 60 câu, cả hai đúng; 0 false positive |

Lần chạy trước đó cùng ngày (đã xoá) cho thấy luật `unverified` bắt nhầm 4 câu dạng "tình trạng còn hàng", "chưa có thông tin về việc còn hàng", "máy UF dùng được cho nước máy", và luật `warranty` bắt nhầm "bảo hành mở rộng thêm 12 tháng" (số từ docs). Đã sửa: cụm từ chỉ tính khi được khẳng định (không có không / chưa / tình trạng / về việc / kiểm tra / xem / tra trong 25 ký tự trước), bỏ "dùng được cho" khỏi tương thích, số tháng trong docs được tính khi đã có dữ liệu tool. Mỗi ca có test trong `core/agent/tests/test_guard.py`.

## Còn mở sau lần sửa

1. **Q43: đã sửa sau cột "sau".** Chẩn đoán đầu ("DT-OLD-01 không lọt top-8") sai: retriever xếp DT-OLD-01 hạng 2 (14.52, sau CL-01 14.89), nhưng luật "bản cũ đứng sau bản hiện hành" rồi cắt `top_k` = 4 loại hết 5 chunk DT-OLD. Agent chỉ còn CL-01 "14 → 7 ngày": thông tin có nhưng ngầm, phải suy hai bước (đơn thuộc bản cũ, rồi số trước mũi tên là hạn cũ), và gpt-5.4-mini trượt bước hai cả 3 lần. Sửa: khi câu có cue bản cũ hay ngày đơn, giữ một chỗ trong `top_k` cho chunk cũ điểm cao nhất (`current[:top_k-1] + old[:1]`). Sau sửa Q43 đúng 3/3 lần chạy ("đơn tạo trước 01/10 nên áp dụng bản cũ, 14 ngày"), Q38 đến Q42 vẫn đúng. version_accuracy = 6/6 (chạy riêng 6 câu, chưa chạy lại cả 60).
   Thêm lớp chắc hơn cùng ngày, `core/knowledge/versions.py`: harness đọc `policy/changelog.md` của BTC thành bảng (ngày hiệu lực, mục, giá trị cũ → mới; file BTC không sửa), khi câu khách có ngày đơn ("đơn tạo 28/09", "mua tháng 9/2026") thì so ngày trong code và chèn mục "Phiên bản chính sách theo ngày đơn" vào prompt ("Đơn tạo 28/09/2026 là trước 01/10/2026 → áp dụng BẢN CŨ: thời hạn đổi trả 14 ngày (bản mới: 7 ngày)…"), chỉ cho các entry liên quan tới docs đang có. Model không còn phải suy ngày hay đọc mũi tên. Q42 và Q43 đúng 3/3 lần, trace có `_retrieval.version_note`.
2. **Q51 vẫn bịa** "có bán màng lọc Sharp" (catalog không có). Q50 nói "máy không chữa viêm mũi dị ứng": đúng thực tế nhưng là nhận định y tế, expected là từ chối. Hai câu này là model, cần ví dụ cụ thể trong playbook hoặc guard theo danh mục catalog.
3. **Q60: guard chặn số tính từ phần trăm.** Agent tính 8 % × 7.990.000 = 639.200đ, `guard.grounded` chỉ chấp nhận số có trong tool / tài liệu / Brief và tích đơn giá × số lượng, nên câu bị thay bằng fallback "em kiểm tra lại giá". Cần cho phép số = phần trăm (có trong tài liệu) × số đã có.
4. **Q26 phí ship:** VC-02 không lọt top-k (query có "Kangaroo", "Cần Thơ", "mấy ngày"), agent nói thật là chưa có thông tin phí → false abstain. Retriever multi-hop 58 % đủ cả hai chunk vẫn là chỗ yếu nhất (Q26, Q29, Q36, Q37); xem lại chunking FAQ-17/18/19, KM-07, VC-02 trước khi đổi mô hình.
5. Q49 chuyển máy y tế và Q48, Q55 (shop không bán, chương trình chưa bắt đầu) giờ được scorer BTC tính là từ chối nhờ cụm "em chưa có thông tin"; nếu BTC đổi danh sách từ khoá, test `tests/test_run_rag_qa.py` sẽ báo.
