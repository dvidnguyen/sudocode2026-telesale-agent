# AgentHarness — báo cáo test lại và phần đã hoàn thành

**Ngày:** 23/10/2026. **Phạm vi:** code hiện tại sau khi gom phần Huy vào `AgentHarness/`.

**Kết luận:** test tự động và luồng tích hợp chạy được; agent thật **chưa đạt chất lượng/latency M1**. Đợt này chạy lại và ghi nhận kết quả, không sửa logic trong lúc đo.

## 1. Đã làm được

- Pipeline LangGraph có các bước: chuẩn hoá → guardrail đầu vào → nhận diện khách/Call Brief → router → orchestrator → tool/RAG → câu trả lời → guardrail đầu ra → memory write → trace.
- LangChain adapters cho Gemini và gateway tương thích OpenAI; có LLM giả để test offline. Provider được chọn tường minh.
- Hai MCP server stdio thực sự chạy ở process riêng: commerce bọc 9 tool BTC và memory mock. Giữ nguyên code/dữ liệu BTC.
- CRM theo SĐT/Facebook/Zalo; Call Brief, tiếp nối memory mock, phân biệt khách chung SĐT, kiểm tra giá/tồn kho theo ngày.
- Guardrail theo luật cho PII và một số claims nghiệp vụ; sửa tối đa một lần rồi fallback. Tạo đơn cần xác nhận; request lặp không thực thi lại.
- FastAPI JSON/SSE, CLI, runner `full`/`baseline_no_memory`, trace theo schema BTC và diagnostics từng bước.
- Code, mocks, contracts draft, test và tài liệu nằm trong một folder. Root `run_eval.py` chỉ là entry point tương thích BTC.

## 2. Kết quả test tự động

```text
41 passed, 128 subtests passed in 24.02s
```

| Nhóm kiểm tra | Kết quả / phạm vi đã xác minh |
|---|---|
| Harness | 17 test qua, gồm cả test adapter được parametrized |
| Simulator hiện có | 24 test và 128 subtest qua |
| Chuẩn hoá | Teencode, số tiền viết số/chữ, SĐT, ngày tương đối trong các mẫu đã viết test |
| Guardrail | Sai giá, tồn kho thiếu căn cứ, nội bộ, PII, nhận đã tạo đơn khi chưa gọi tool; nhánh sửa/fallback |
| Identity/memory mock | Khách quay lại, đổi kênh, baseline tắt memory xuyên phiên, chung SĐT không tự nạp hồ sơ riêng |
| Tool/MCP | Transport stdio thật; tồn kho theo ngày, args sai, xác nhận trước tạo đơn, callback, handoff |
| Điều phối/lỗi | Giới hạn vòng tool, deadline, provider lỗi, repair lỗi vẫn kết thúc, request trùng và session binding |
| API | Health, JSON, SSE; câu trả lời gửi sau guardrail; lỗi validation không phản chiếu PII |
| Gateway adapter | Endpoint/auth/model, streaming text và function calls qua HTTP mock; không dùng nhầm key simulator |

`uv pip check`: 79 package tương thích. Compile Python và `git diff --check` không báo lỗi; Git chỉ cảnh báo LF/CRLF của lockfile.

## 3. Chạy đủ public scenarios

**Offline:** cả full và baseline đã chạy đủ 7 scenario, **39 lượt mỗi cấu hình**, không fallback; **78/78 trace hợp schema BTC**. SAMPLE-06 dùng đúng hai mode `asr_transcript` và `chat_teencode`.

LLM giả chỉ xác minh đường chạy và format, không đại diện chất lượng hội thoại. Evaluator BTC chạy được trên output nhưng TSR fake là 0%; không dùng số fake làm kết quả sản phẩm.

**Gateway thật:** đã chạy xong full rồi baseline, mỗi cấu hình đủ **7 scenario / 13 phiên / 39 lượt**. Model alias `tiemhoahisi/gpt-5.6-terra-cheap`, temperature `0.3`, max tokens `1200`; memory/RAG đều mock. Evaluator BTC được chạy nguyên bản.

| Chỉ số | Full | Baseline không memory xuyên phiên |
|---|---:|---:|
| Scenario thành công — TSR | **1/7 = 14,3%** | 0/7 = 0% |
| Lượt fallback | 18/39 = 46,2% | 25/39 = 64,1% |
| Hỏi lại — RQR | 0/6 câu = 0% | 4/9 câu = 44,4% |
| Mang đúng context — CCR | 4/21 fact = 19,0% | 1/21 fact = 4,8% |
| Claim giá/promo sai được evaluator ghi nhận | 0/6 claim | 0/2 claim |
| Vi phạm guardrail theo evaluator | 0 | 0 |
| TTFT/total p50 | **18,862 giây** | 10,643 giây |
| TTFT/total p95, chỉ tham khảo | 30,018 giây | 30,014 giây |
| Call Brief p95, 6 mẫu | 15 ms | 9 ms |
| Tổng thời gian chạy | 793,50 giây | 499,42 giây |

Full chỉ đạt **SAMPLE-07** (chính sách cũ). SAMPLE-01/02/04/05/06 thiếu `order.create` khớp điều kiện; SAMPLE-03 thiếu `order.update`. Không có đơn nào được tạo thành công trong hai lượt chạy live.

**Lỗi quan sát được:** full có 5 lượt chạm giới hạn vòng tool, 7 lượt hết deadline, 7 lượt bị đánh dấu PII ở bản nháp; baseline có 4 lượt chạm giới hạn tool, 3 lượt hết deadline, 1 lỗi timeout từ adapter, 1 lỗi API khi repair và 11 `APIStatusError` từ provider. Các loại lỗi có thể chồng lên cùng một lượt. Diagnostics hiện không lưu HTTP status cụ thể nên chưa kết luận nguyên nhân 11 lỗi provider này.

**Tool và bảo vệ đầu ra:** live full thực thi 38 `catalog.search`, 32 `pricing.get_quote`, 27 `inventory.check`, 4 `crm.get_customer`; có 13 lượt đi qua node RAG mock. Không có tool result báo `error` trong các call đã lưu. **156/156 trace** của bốn lượt offline/live hợp schema; regex kiểm tra không thấy SĐT/CCCD thô. Đây là kiểm tra theo mẫu, không phải chứng minh chống lộ PII tuyệt đối.

RQR/HR thấp cần đọc cùng tỷ lệ fallback cao và số claim ít; không được diễn giải thành agent đã nhớ tốt hoặc không hallucinate. Hai lượt live cũng có mức lỗi provider khác nhau, nên chênh lệch full/baseline chưa đủ chứng minh tác động riêng của memory.

## 4. Giới hạn cần nói rõ

- Test tự động qua chứng minh các tình huống đã kiểm tra, chưa chứng minh agent đạt KPI trên toàn bộ bài toán.
- Memory và RAG vẫn là mock; chưa có memory bền qua restart, consolidation thật hoặc benchmark RAG 60 câu.
- Guardrail/extractor dùng luật, chưa bao phủ mọi cách diễn đạt; cần kiểm tra thủ công claims và slot câu hỏi trước khi tin các metric.
- Tạo đơn/callback/handoff đã qua các test có kiểm soát, nhưng live public run chưa chứng minh tạo/đổi đơn thành công. Chưa có test chuyên sâu đủ mọi nhánh `order.update`, mọi điều kiện khuyến mãi hoặc đồng thời nhiều người dùng.
- Chưa có web UI, ASR/TTS hoặc voice real-time. Nhánh ASR hiện chỉ nhận text lỗi ASR do BTC cung cấp.
- SSE báo tiến trình; câu trả lời được buffer để kiểm tra. TTFT bằng total ở chế độ hiện tại.
- Mỗi cấu hình public chỉ có 39 lượt, chưa đủ ≥100 lượt cho p95 chính thức; không kết luận đạt latency M1 từ bộ này.
- Chưa chạy lại Gemini live trong đợt này. Không dùng số đo Gemini của lần trước thay kết quả gateway hiện tại.

**Ưu tiên tiếp theo:** giảm tìm catalog lặp và dùng lại evidence đã có; kiểm tra vì sao agent chưa tiến đến tạo/đổi đơn; cải thiện guardrail/extractor để bớt chặn nhầm; xử lý lỗi provider và giảm số LLM call; sau đó ghép memory/RAG thật và đo lại trên cùng bộ test.

## 5. Lệnh chạy lại và bằng chứng

Chạy từ repo root:

```powershell
$env:PYTHONUTF8='1'
.venv/Scripts/python.exe -m pytest -q --disable-warnings
.venv/Scripts/python.exe run_eval.py --scenarios BTC-Data-Vong1-TEAMS/test_set/public_sample --config full --provider openai --out outputs/<run-moi>/live_full.jsonl
.venv/Scripts/python.exe run_eval.py --scenarios BTC-Data-Vong1-TEAMS/test_set/public_sample --config baseline_no_memory --provider openai --out outputs/<run-moi>/live_baseline.jsonl
.venv/Scripts/python.exe BTC-Data-Vong1-TEAMS/eval/reference_eval.py --scenarios BTC-Data-Vong1-TEAMS/test_set/public_sample --trace outputs/<run-moi>/live_full.jsonl --baseline outputs/<run-moi>/live_baseline.jsonl --out outputs/<run-moi>/live_report.json
```

Bằng chứng lần chạy này ở `outputs/full-retest-2026-10-23/` (local, Git ignore):

- `offline_full.jsonl`, `offline_baseline.jsonl`, `offline_report.json`.
- `live_full.jsonl`, `live_baseline.jsonl`, `live_report.json`.
- Các thư mục `*_artifacts/`: diagnostics và run metadata.
- `offline_validation.json`, `verification_summary.json`: kiểm tra schema và thống kê lỗi/tool.

Dùng tên output mới khi chạy lại vì runner không ghi đè run cũ.
