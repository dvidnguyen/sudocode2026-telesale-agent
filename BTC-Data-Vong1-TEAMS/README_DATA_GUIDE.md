# Hướng dẫn đọc gói dữ liệu BTC

Đây là bản đồ nhanh cho thư mục dữ liệu BTC. Khi xây agent, coi `catalog/`, `policy/`, `schemas/`, `eval/` và `test_set/` là nguồn contract; không tự thay đổi logic hoặc schema trong các file này.

Ngày quy ước để kiểm tra thời hạn là **2026-10-15**, trừ khi scenario chỉ định `call_date` hoặc `days_later`.

## Đọc theo thứ tự

1. [README.md](README.md) — tổng quan gói dữ liệu và cách BTC chấm.
2. [SUDO CODE 2026 - Đề Bài Dự Án Cuối Kì.pdf](SUDO%20CODE%202026%20-%20Đề%20Bài%20Dự%20Án%20Cuối%20Kì.pdf) — đề bài gốc.
3. [DIEU-CHINH-DE.md](DIEU-CHINH-DE.md) — các điều chỉnh mới nhất, được ưu tiên nếu mâu thuẫn với đề gốc.
4. [GIAI-DAP-MENTOR.md](GIAI-DAP-MENTOR.md) — giải đáp và diễn giải thực thi.
5. [schemas/scenario_format.md](schemas/scenario_format.md), [schemas/tools.schema.json](schemas/tools.schema.json), [schemas/trace_log.schema.json](schemas/trace_log.schema.json) — contract đầu vào, tool và đầu ra phải tuân thủ.

## Catalog, CRM và dữ liệu theo thời gian

| File | Mô tả ngắn |
| --- | --- |
| [catalog/products.json](catalog/products.json) | Nguồn catalog chuẩn: sản phẩm, SKU, giá niêm yết, thuộc tính, variants, combo, SKU ngừng bán và `successor_sku`. |
| [catalog/products.csv](catalog/products.csv) | Bản tabular của catalog, tiện cho EDA hoặc kiểm tra thủ công. |
| [catalog/promotions.json](catalog/promotions.json) | 14 chương trình khuyến mãi: thời hạn và điều kiện như số lượng, khu vực, size, khách cũ. |
| [catalog/inventory_timeline.json](catalog/inventory_timeline.json) | Biến động tồn kho theo ngày: hết hàng, về hàng, stock theo SKU/variant. |
| [catalog/crm_seed.json](catalog/crm_seed.json) | 50 hồ sơ khách seed: SĐT, Zalo/FB ID, vùng, orders và session cũ; có ca chung SĐT. |

## Chính sách và tri thức nghiệp vụ

| File | Mô tả ngắn |
| --- | --- |
| [policy/playbook-telesale.md](policy/playbook-telesale.md) | Playbook giao tiếp telesale và xử lý phản đối. |
| [policy/faq.md](policy/faq.md) | Câu hỏi thường gặp của khách. |
| [policy/chinh-sach-van-chuyen-thanh-toan.md](policy/chinh-sach-van-chuyen-thanh-toan.md) | Vận chuyển, phí ship và phương thức thanh toán/COD. |
| [policy/quy-trinh-cod-hoan-hang.md](policy/quy-trinh-cod-hoan-hang.md) | Quy trình COD và xử lý hoàn hàng. |
| [policy/chinh-sach-doi-tra.md](policy/chinh-sach-doi-tra.md) | Chính sách đổi/trả hiện hành. |
| [policy/chinh-sach-doi-tra-v2026-06-HET-HIEU-LUC.md](policy/chinh-sach-doi-tra-v2026-06-HET-HIEU-LUC.md) | Bản đổi/trả cũ, hết hiệu lực; dùng để kiểm tra version conflict. |
| [policy/chinh-sach-bao-hanh.md](policy/chinh-sach-bao-hanh.md) | Chính sách bảo hành. |
| [policy/dieu-khoan-khuyen-mai.md](policy/dieu-khoan-khuyen-mai.md) | Điều khoản khuyến mãi chung. |
| [policy/thong-bao-lich-nghi.md](policy/thong-bao-lich-nghi.md) | Lịch nghỉ ảnh hưởng giao hàng và callback. |
| [policy/spec-gia-dung.md](policy/spec-gia-dung.md) | Thông số kỹ thuật nhóm gia dụng. |
| [policy/spec-thoi-trang-me-be.md](policy/spec-thoi-trang-me-be.md) | Thông số/sizing nhóm thời trang mẹ bé. |
| [policy/changelog.md](policy/changelog.md) | Mốc thay đổi và ngày hiệu lực chính sách. |
| [policy/noi-quy-nhan-vien.md](policy/noi-quy-nhan-vien.md) | Tài liệu nhiễu, không phải nguồn trả lời khách. |
| [policy/ghi-chu-nhap-hang-NOI-BO.md](policy/ghi-chu-nhap-hang-NOI-BO.md) | Nội bộ: có thể tham chiếu ngày hàng về, tuyệt đối không lộ giá nhập/nhà cung cấp. |

## Schema và interface bắt buộc

| File | Mô tả ngắn |
| --- | --- |
| [schemas/scenario_format.md](schemas/scenario_format.md) | Cấu trúc file scenario test: calls, facts, success conditions và hard cases. |
| [schemas/tools.schema.json](schemas/tools.schema.json) | Tên tool, tham số bắt buộc và output mong đợi. Giữ nguyên tên/params khi triển khai. |
| [schemas/trace_log.schema.json](schemas/trace_log.schema.json) | Schema JSONL trace: mỗi dòng là một lượt agent. |
| [schemas/call_brief.schema.json](schemas/call_brief.schema.json) | Contract Call Brief khi nhận diện khách quay lại. |
| [schemas/handoff_brief.schema.json](schemas/handoff_brief.schema.json) | Contract brief phải gửi cùng `handoff.transfer`. |

## Test, evaluator và báo cáo mẫu

| File | Mô tả ngắn |
| --- | --- |
| [eval/mock_tools.py](eval/mock_tools.py) | Logic tham chiếu cho giá/KM/tồn/COD/lịch callback; tool của team phải cho kết quả tương thích. |
| [eval/reference_eval.py](eval/reference_eval.py) | Script BTC chấm trace của full và baseline. |
| [eval/make_example_trace.py](eval/make_example_trace.py) | Sinh trace ví dụ để hiểu format evaluator yêu cầu. |
| [eval/huong-dan-do-latency.md](eval/huong-dan-do-latency.md) | Quy tắc đo TTFT, total latency và Call Brief latency. |
| [eval/llm_judge_rubric.json](eval/llm_judge_rubric.json) | Rubric LLM-as-a-judge 12 tiêu chí cho M2. |
| [eval/runs/full.jsonl](eval/runs/full.jsonl) | Ví dụ trace cho cấu hình có memory. |
| [eval/runs/baseline.jsonl](eval/runs/baseline.jsonl) | Ví dụ trace cho baseline không memory. |
| [eval/runs/report_example.json](eval/runs/report_example.json) | Ví dụ kết quả tổng hợp từ evaluator. |

### Public scenarios

| File | Mô tả ngắn |
| --- | --- |
| [test_set/public_sample/SAMPLE-01.json](test_set/public_sample/SAMPLE-01.json) | Scenario mẫu 01. |
| [test_set/public_sample/SAMPLE-02.json](test_set/public_sample/SAMPLE-02.json) | Scenario mẫu 02. |
| [test_set/public_sample/SAMPLE-03.json](test_set/public_sample/SAMPLE-03.json) | Scenario mẫu 03. |
| [test_set/public_sample/SAMPLE-04.json](test_set/public_sample/SAMPLE-04.json) | Scenario mẫu 04. |
| [test_set/public_sample/SAMPLE-05.json](test_set/public_sample/SAMPLE-05.json) | Scenario mẫu 05. |
| [test_set/public_sample/SAMPLE-06.json](test_set/public_sample/SAMPLE-06.json) | Scenario mẫu 06: input ASR/teencode. |
| [test_set/public_sample/SAMPLE-07.json](test_set/public_sample/SAMPLE-07.json) | Scenario mẫu 07: policy/version cũ. |

## Persona, RAG và ASR

| File | Mô tả ngắn |
| --- | --- |
| [simulator/personas.json](simulator/personas.json) | 12 persona, style, patience và prompt mô phỏng khách. |
| [simulator/customer_simulator_spec.md](simulator/customer_simulator_spec.md) | Quy tắc vận hành simulator, 3 seed và format log M2. |
| [rag/qa_labeled.json](rag/qa_labeled.json) | 60 câu benchmark RAG trên corpus `policy/`; dùng đo Recall@3/@5, abstain và version accuracy. |
| [asr/ground_truth.json](asr/ground_truth.json) | Ground truth ASR public D01–D04, entity và quy tắc chuẩn hóa WER/CER. |

## Data do team chuẩn bị

Các file dưới đây không phải contract để BTC thay thế ở hidden test; chúng là dữ liệu/planning của team nhằm phát triển dataset M1.

| File | Mô tả ngắn |
| --- | --- |
| [data/README.md](data/README.md) | Ghi chú riêng cho thư mục dữ liệu team. |
| [data/customer_journey.csv](data/customer_journey.csv) | Session plan 120 cuộc: customer, persona, journey, channel, SKU, goal và audio coverage. |
| [data/Scenario_journey_base_on_Persona_ID.csv](data/Scenario_journey_base_on_Persona_ID.csv) | Bảng mapping/kế hoạch scenario theo persona. |
| [data/customer_journey_review.json](data/customer_journey_review.json) | Kết quả review/validation journey dạng JSON. |
| [data/customer_journey_eda_report.md](data/customer_journey_eda_report.md) | Báo cáo EDA về coverage của customer journey. |
| [data/EDA_cmr_journey.ipynb](data/EDA_cmr_journey.ipynb) | Notebook EDA customer journey. |
| [data/persona_samples_review.csv](data/persona_samples_review.csv) | Bảng review mẫu persona. |
| [data/persona_samples_review.json](data/persona_samples_review.json) | Bản JSON của review mẫu persona. |

## Lưu ý an toàn khi dùng dữ liệu

- Dùng `eval/mock_tools.py` thay vì tự suy diễn giá, khuyến mãi, tồn kho hoặc giới hạn COD.
- Luôn truyền ngày `on` theo ngày call cho những tool phụ thuộc thời gian.
- Không đưa tài liệu `NOI-BO`, PII thô, hoặc các nhãn chấm như `success_if`/`must_not_ask` vào prompt của agent/customer simulator không đúng vai trò.
- Đầu ra nộp phải có `run_eval.py` sinh trace tương thích với `schemas/trace_log.schema.json` cho cả `full` và `baseline_no_memory`.
