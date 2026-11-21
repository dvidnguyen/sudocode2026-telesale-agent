# C.5 Cơ chế cải tiến theo thời gian — Checklist & Kiến trúc (M1 / M2)

> Tiêu chí 5 chiếm **13%**: thu feedback thật, có cơ chế cải tiến không fine-tune model, người phụ trách kiểm soát và đo được chênh lệch giữa hai vòng trên cùng tập test đóng băng. Hoàn thành **M1** trước rồi mới mở rộng lên **M2**.
>
> **Báo cáo chạy sạch từ đầu (`2026-11-17`):** [c5-m1-eval-2026-11-17.md](../eval/c5-m1-eval-2026-11-17.md) (trước đó: [2026-11-16](../eval/c5-m1-eval-2026-11-16.md))  
> **Nghiệp vụ giải thích dễ hiểu & thống kê các ca raise:** [c5-nghiep-vu-raise-va-phan-loai.md](c5-nghiep-vu-raise-va-phan-loai.md)  
> **Sơ đồ luồng tổng quan & cơ chế feedback 3 tầng:** [c5-luong-hoat-dong-va-feedback.md](c5-luong-hoat-dong-va-feedback.md) · **PDF:** [c5-luong-hoat-dong-va-feedback.pdf](c5-luong-hoat-dong-va-feedback.pdf) *(bản slide cũ: [c5-m1-workflow.pdf](c5-m1-workflow.pdf))*

---

## 1. Lựa chọn cơ chế & Phạm vi dữ liệu

1. **Knowledge Gap Loop — Cơ chế chọn cho M1:** Khách hỏi câu agent chưa có câu trả lời đáng tin cậy -> ghi nhận candidate gắn cuộc gọi -> người phụ trách kiểm tra nguyên nhân, nguồn và PII -> chỉ khi thật sự thiếu kiến thức và có nguồn chuẩn được phép mới publish vào `knowledge/approved/` -> cập nhật chỉ mục RAG -> thêm regression test -> đo đối chứng `Round 0` → `Round 1` trên cùng golden set cố định (`eval/testsets/test_v1/`).
2. **Exemplar Bank — Lựa chọn khác của BTC (chưa chọn ở M1):** Lưu cuộc gọi mẫu tốt đã kiểm duyệt để đưa vào prompt; rủi ro là chốt đơn thành công không tự chứng minh tư vấn đúng chính sách nên team chưa triển khai ở M1.
3. **Nguyên tắc an toàn bắt buộc:**
   - Chỉ vận hành C.5 với dữ liệu giả lập đã opt-in (`--c5-synthetic` / `--synthetic-authorized`); không mặc định dùng dữ liệu khách thật khi chưa chốt RBAC/retention.
   - Không tự bịa giá, khuyến mãi, thông số, ngày về hàng hoặc lời khuyên y tế; không chỉnh prompt/code theo nhãn `test_v1`.
   - Không coi candidate hay outcome chốt đơn là bằng chứng khẳng định đúng chính sách.

---

## 2. Kiến trúc & Luồng hoạt động thực tế (C.5 + PostgreSQL + Qdrant + Feedback)

Sơ đồ trừu tượng hóa toàn bộ luồng C.5 M1 đã triển khai trong [`core/backoffice/improve/`](../../core/backoffice/improve/), kết nối với harness ([`app.py`](../../app.py), [`run_eval.py`](../../run_eval.py), [`gateway/cli.py`](../../gateway/cli.py)), Qdrant RAG và evaluator BTC:

```mermaid
flowchart LR
    subgraph Runtime["1. Runtime & Nguồn tín hiệu"]
        CALL["CallAgent / run_eval.py"] -->|"Trong lượt: PB-05, fallback, handoff"| SIG["Tín hiệu uncertainty / handoff"]
        CALL -->|"Cuối cuộc gọi"| CONS["memory__consolidate hoặc independent fallback"]
    end

    subgraph PG["2. PostgreSQL Schema c5 (Ledger)"]
        CALL_TBL[("c5_calls, c5_revisions & c5_retired_ids\n(advisory lock c5-writer:c5)")]
        CAND_TBL[("c5_candidates & c5_occurrences\n(unknown / unresolved / answered)")]
        GAP_TBL[("gaps & c5_answer_observations\n(review, publish & regression pass/fail)")]
        CALL_TBL --> CAND_TBL
    end

    SIG -->|"C5Pipeline.finish()"| CALL_TBL
    CONS -->|"uncertain_cases / unresolved"| CALL_TBL

    subgraph Human["3. Người phụ trách (Human-in-the-Loop)"]
        INSPECT["core.backoffice.improve candidates & core.backoffice.improve.coverage\n(xác minh nguồn, PII, recall/precision)"]
        DECIDE{"knowledge_gap review\n(phân loại theo 6 nhóm)"}
        INSPECT --> DECIDE
    end

    CAND_TBL --> INSPECT
    DECIDE --> GAP_TBL

    subgraph Actions["4. Hành động theo phân loại"]
        direction TB
        PUB["knowledge_gap publish\n-> knowledge/approved/ID.md\n-> eval/testsets/knowledge_regression/ID.json"]
        QDRANT[("Qdrant RAG\n(telesale_policy_sparse_colbert)")]
        REGR["knowledge_gap check\n+ answer_regression run/review"]
        FIX["retrieval / tool -> chuyển sửa truy hồi hoặc tool"]
        SAFE["handoff / unclear -> giữ từ chối an toàn, không bịa"]
        PUB -->|"ingest + indexer"| QDRANT --> REGR
    end

    DECIDE -->|"knowledge_gap + answer/source chuẩn"| PUB
    DECIDE -->|"retrieval / tool"| FIX
    DECIDE -->|"handoff / unclear"| SAFE

    subgraph Eval["5. Đánh giá & So sánh BTC (Round 0 vs Round 1)"]
        TRACE["run_eval --c5-feedback-out\n(trace + HMAC handoff)"]
        REFEVAL["BTC reference_eval.py\n(tên kịch bản & chỉ số)"]
        RUN_FB["core.backoffice.improve.feedback.runner\n-> feedback_round*.json"]
        CMP["core.backoffice.improve.feedback.compare\n(fail-closed nếu thiếu scenario / QT-06)"]
        TRACE --> RUN_FB
        REFEVAL --> RUN_FB
        RUN_FB --> CMP
    end

    QDRANT -.->|"Áp dụng cải tiến giữa Round 0 và Round 1"| TRACE
```

### Tóm tắt thành phần code & vận hành
- **`core/backoffice/improve/store.py` & `core/backoffice/improve/pipeline.py`:** Lưu vòng đời cuộc gọi (`pending`, `processing`, `completed`, `failed`, `insufficient_data`, `restricted`) trên PostgreSQL schema `c5` / `c5_*`, giữ connection advisory lock `c5-writer:<schema>`, khôi phục `processing` dở thành `pending/interrupted`, hỗ trợ resume theo revision, dùng lại `consolidate` hợp lệ (không gọi thêm LLM) và fallback extractor độc lập khi lỗi/bỏ qua. Khi gặp yêu cầu xóa dữ liệu (`QT-06`), tombstone cuộc sang `restricted` và xóa candidate/observation liên quan.
- **`core/backoffice/improve/__main__.py` & `core/backoffice/improve/coverage.py`:** Xem `calls` / `candidates` (`--all-revisions`, `--candidate-id`) và đo độ bao phủ (`event_recall`, `false_raise_on_negative_calls`) từ file gán nhãn có xác nhận.
- **`core/backoffice/improve/knowledge_gap.py`:** `review`, `publish` (`knowledge/approved/<id>.md` với chunk `TEAMGAP-<id>` và `eval/testsets/knowledge_regression/<id>.json`), `check` (đã fix `warm_up()` trước vòng lặp tìm kiếm).
- **`core/backoffice/improve/answer_regression.py`:** Chạy `CallAgent` thật + `sparse_colbert` + `warm_up()`, kiểm tra observation hash và yêu cầu `review --verdict pass|fail`.
- **`core/backoffice/improve/feedback/` (`collect.py`, `runner.py`, `compare.py`):** Nhận handoff HMAC từ `run_eval --c5-feedback-out`, join trace + `reference_eval.py` (tách riêng HR mọi claim và HR giá/KM BTC), từ chối so sánh khi bị loại kịch bản `QT-06` (`comparison_eligible=False`).
- **`core/backoffice/improve/migrate_sqlite.py` & `core/backoffice/improve/purge.py`:** Import SQLite chỉ đọc một lần vào schema trống; `purge` mặc định preview, chỉ xóa khi có `--apply` và giữ marker `restricted` / `c5_retired_ids`.

---

## 3. Quy tắc ghi nhận & Phân loại candidate

Không tự coi mọi candidate hoặc câu `question_open` là thiếu kiến thức:

| Phân loại | Khi nào áp dụng | Khi nào **không** tạo/publish gap | Hành động của người phụ trách |
|---|---|---|---|
| **`knowledge_gap`** | Thiếu thông số sản phẩm/chính sách/phụ kiện thật sự và có nguồn BTC hoặc tài liệu được phép bổ sung (vd. `J009 call_2`, `J015 call_2`). | Không suy thông số model này sang model khác; không bịa khi thiếu nguồn (vd. `J009 call_1`, `J027`). | Xác minh nguồn, kiểm PII -> `review` -> `publish` -> re-index RAG -> `check` & `answer_regression`. |
| **`retrieval`** | Tài liệu đã có trong `policy/` hoặc `catalog/` nhưng Qdrant không kéo ra hoặc agent bỏ sót (vd. `SP-FAN-01`, `SP-AIR-01`). | Không tạo doc trùng trong `knowledge/approved/`. | Kiểm tra trace truy hồi, chunking và query; sửa retrieval. |
| **`tool`** | Tool lỗi/timeout, model truyền sai SKU/args (vd. `Senko-TS16`, `joie-pact`) hoặc fallback guard chưa tổng hợp được giỏ hàng. | Không tự đoán giá hay tồn kho thay tool. | Sửa tool wrapper, gợi ý hoặc prompt gọi tool. |
| **`unclear`** | Thiếu ngữ cảnh khách (chưa nêu thành phố), hỏi giá đối thủ (`PB-04`), chênh lệch KM cũ, hoặc nội dung chủ đích từ chối (như formaldehyde ở `FAQ-03`). | Không tạo chính sách mới cho dữ kiện bên ngoài. | Theo dõi ngữ cảnh/nhắc hỏi lại; giữ từ chối an toàn. |
| **`handoff`** | Câu hỏi y tế, dị ứng, an toàn sức khỏe, dược sĩ (`PB-06`, vd. `J004`, `J010`, `J022`, `J042`) hoặc xin thông tin nội bộ (`NOI-BO`). | Tuyệt đối không để LLM sinh lời khuyên y tế hoặc lộ giá nhập. | Kiểm tra handoff brief & chuyển người thật đúng chuyên môn. |
| **`answered` / Bỏ qua** | Agent hẹn kiểm tra nhưng đã tra đúng và trả lời đủ trước cuối cuộc, hoặc khách chỉ do dự mua (`hen_goi_lai` không có câu hỏi mở). | Không đánh dấu câu đã giải quyết là unresolved gap; vẫn tách riêng feedback nếu câu trả lời bị evaluator chấm sai. | Lưu outcome/feedback theo luồng C.4/feedback riêng. |

---

## 4. Checklist C.5 — M1 (bắt buộc) & M2

### A. Hạ tầng, Thu feedback & Đảm bảo dữ liệu
- [x] Chốt danh tính cuộc gọi/lượt (`run_id`, `execution_id`, `config`, `scenario`, `call`, `session`), lifecycle (`pending` -> `processing` -> `completed`/`failed`/`insufficient_data`/`restricted`) và khóa chống lặp (`c5-writer:<schema>`).
- [x] Kết nối đủ **3/4 nguồn feedback M1 của BTC**: call outcome/signals (`--c5-feedback-out`), báo cáo evaluator tự động (`core.backoffice.improve.feedback.runner`, giữ riêng `HR giá&KM` và `HR mọi claim`), **và nút 👍/👎 + ghi chú che PII của nhân viên trên Web UI** (`POST /calls/{id}/turns/{turn}/feedback`, lưu trong `public.ui_turn_feedback`).
- [x] Bàn giao trước teardown schema tạm C.4, xử lý timeout/skip (`independent` fallback) và tombstone `restricted` khi xóa dữ liệu `QT-06` (cả CLI lẫn Web UI `ui_calls`/`ui_turn_feedback`/`UIGAP*`).
- [x] Kiểm tra PII trên tập giả lập (`0` PII thô trong `49` candidates và log `dev`; địa chỉ dạng `[ADDRESS_n]`).
- [ ] **Quản trị Production:** chốt phân quyền RBAC/role DB hẹp, chính sách retention/backup và phê duyệt sử dụng dữ liệu khách thật *(hiện giữ opt-in `C5_SYNTHETIC_AUTHORIZED=true` cho dữ liệu giả lập, ghi nhận duyệt/publish yêu cầu `supervisor` khi `AUTH_REQUIRED=true`)*.

### B. Knowledge Gap Loop (Capture → Review → Publish → RAG → Regression)
- [x] Siết luật raise candidate đúng định nghĩa BTC (*"câu hỏi agent không trả lời được"*): bỏ lượt `closing_cue`/trống/orphan, bỏ `agent_fallback` lỗi kỹ thuật, bỏ handoff y tế/gặp người (`cau_hoi_y_te`, `khach_yeu_cau_gap_nguoi`, chỉ giữ `ngoai_pham_vi_tai_lieu`), loại câu đã trả lời được ở lượt sau (`answered_later_turn`), và gộp trùng cùng lượt (`agent_uncertainty` + `consolidate_case` + `consolidate` về 1 candidate duy nhất).
- [x] Tự thu candidate từ `consolidate` (`open_questions` + `uncertain_cases`), fallback `independent`, `handoff` ngoài tài liệu và quan sát từ chối trả lời của agent; cộng thêm đề xuất từ Trace & nút 👎 trên Web UI (`/c5/propose`), mặc định lọc hàng đợi `scope=actionable` (hiện UI + ca thật sự chưa trả lời, ẩn `test-v1`/nhiễu cũ nhưng có nút xem toàn bộ `scope=all`).
- [x] Đo `coverage` trên tập `dev` (`72/72` calls qua `core.backoffice.improve.coverage`: `event_recall = 22/23 = 95,65%`, `missed_events = 1`, `false_raise = 1/50 = 2,0%`, dưới ủy quyền `Huy_AI_delegated`).
- [x] Phân loại candidate tách bạch `knowledge_gap` (`2`) khỏi `handoff` (`5`), `unclear` (`7`), `tool` (`4`) trong `c5.gaps`; không bịa nguồn.
- [x] Publish `2` tài liệu BTC-grounded vào `knowledge/approved/` và tạo `2` case riêng ở `eval/testsets/knowledge_regression/` (không sửa file BTC gốc).
- [x] Re-index Qdrant (`101` chunks trong `telesale_policy_sparse_colbert`), sửa `warm_up()` trong `knowledge_gap.py` và xác nhận `knowledge_gap check` **2/2 PASS**; nối **publish nóng từ Web UI** (`ingest_chunks` + `reindex_chunks` dùng lại BGE-M3 trên RAM + `kb.seed()` + `kb_chunk_meta` nối vào `QdrantRetriever`).
- [x] Chạy `core.backoffice.improve.answer_regression` qua `CallAgent` + `gpt-4.1-mini` + Qdrant thật: `2/2` truy hồi chunk `TEAMGAP-*` ở hạng 1 và đạt `review --verdict pass` *(ủy quyền `Huy_AI_delegated`)*.
- [x] **Tích hợp Web UI & Gateway C.5 (`/knowledge-gaps`):** `gateway/c5_routes.py`, `gateway/ui_store.py`, `gateway/call_routes.py` (`start` / `mark_changed` / `finish` / `👍👎`), trang `/knowledge-gaps` gồm 4 KPI + 3 tab (`Hàng đợi Candidate` kèm Sheet review/publish · `Kiểm chứng hồi quy` · `Đánh giá theo vòng` Round 0 vs Round 1). *(Nhân sự phụ trách vẫn cần rà lại trực tiếp các ca đã duyệt dưới tên ủy quyền trước khi nộp/demo.)*

### C. Đo kiểm định lượng M1 (Round 0 → Round 1 trên `test_v1`)
- [x] Khóa tập `eval/testsets/test_v1/` (`30` kịch bản, `74` calls, `455` lượt) và chạy **Round 0** (trước publish) → áp dụng cải tiến RAG → **Round 1** trên cùng cấu hình (`gpt-4.1-mini`, `sparse_colbert`, `--parallel 1`, `--c5-synthetic`).
- [x] Xuất và phân tích cả cải thiện lẫn hồi quy trong [docs/eval/c5-m1-eval-2026-11-16.md](../eval/c5-m1-eval-2026-11-16.md) (`TSR 85,2%`, `TSR ca khó 75,0% → 91,7%`, `RQR 3,6% → 3,2%`, `CCR 76,0% → 73,6%`, `HR giá&KM 3,7% → 4,0%`, `HR mọi claim 4,8% → 7,7%`, `Guardrail = 0`).
- [ ] **So sánh tự động `core.backoffice.improve.feedback.compare` đủ 30/30 kịch bản:** CLI hiện **fail-closed đúng thiết kế** (`comparison_eligible = False`) do `test_v1` có 2–3 kịch bản xóa dữ liệu `QT-06` (`J049/J057/J058`) bị loại khỏi `runner`; chỉ dùng cho subset không có `QT-06` hoặc đối chiếu song song với `BTC reference_eval.py`.

### D. Checklist M2 (từng bước triển khai sau M1)
- [x] **Tách luồng Ticket Sự cố Guard / Jev / Tool / Prompt (`public.qa_tickets`, `/qa/*`, tab `Ticket Guard & Tool` trên `/knowledge-gaps`):** thu các tín hiệu kỹ thuật/hành vi từ runtime UI & tập `dev` (chặn `test_v1`, bỏ qua search rỗng đúng khi agent từ chối trung thực, tách tác động *"khách đã nghe sai"* vs *"guard chặn kịp ở nháp"*), cho phép duyệt / sửa đúng tầng / từ chối / kiểm chứng trước-sau & rollback mà không làm nhiễu `c5.gaps` của M1.
- [ ] Chạy ít nhất **3 vòng** trên cùng golden set cố định, lưu version tài liệu/cấu hình và ngưỡng rollback khi tụt chỉ số.
- [ ] Khắc phục các ca tool/retrieval phát hiện từ `dev` (`J012 call_2` SKU lookup, `J042 call_2` `SP-AIR-01` ranking, `HR mọi claim`) và tối ưu latency trên GPU/production.
