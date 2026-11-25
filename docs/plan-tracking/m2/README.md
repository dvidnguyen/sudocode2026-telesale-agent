# M2: kế hoạch và tình trạng theo đề

Nguồn: cột "M2 Nâng cao" trong đề (`SUDO CODE 2026 - Đề Bài`) đối chiếu với repo ngày 2026-11-22, rà lại 2026-11-24. Điểm cộng để riêng ở [../bonus/README.md](../bonus/README.md). Đề ghi M2 là **khuyến khích, làm khi M1 đã chạy ổn định**. Cột "Hiện trạng" là những gì thấy được trong repo / báo cáo; mục ghi *chưa kiểm* nghĩa là chưa mở code hay số liệu để xác nhận. Cấu trúc giống `../m1/`: khi một mục có việc đáng kể thì tách thành `cN-*.md`.

## Việc chuyển từ M1 sang

- Chạy lượt đo chính thức trên `private_v2` (40 kịch bản; đã chạy ở các vòng sửa 15–16/11 nên ghi rõ là tập đã dùng, không phải số độc lập), rồi mới tính M2 là "trên nền M1 đã chốt". Không sinh `report_v1`: BTC chấm trên bộ test ẩn của BTC (`BTC-tra-loi-thac-mac-11-2026.docx`), tập báo cáo riêng chỉ là quy tắc nội bộ của đội.
- Total p95 (M1): lượt public `1b4` ra 8,12 s, sát ngưỡng 8 s (lệch 1,5%). Lượt chạy `--parallel 6` nên latency bị đẩy lên; chạy `--parallel 1` hoặc `2` nhiều khả năng xuống dưới ngưỡng (nhận định của người phụ trách, **chưa đo**). Quyết định: chưa chạy lại lúc này, ghi số 8,12 s kèm điều kiện `--parallel 6` trong báo cáo. Bỏ các kịch bản fail thì p95 còn 7,8 s. 60/1143 lượt vượt 8 s, 41/60 có ≥ 3 lần gọi tool (lặp `catalog__search` / thử lại mã SKU); giảm số lần gọi tool là việc latency cho M2.

## Bảng theo mục C của đề

| Mục | Yêu cầu M2 của đề | Hiện trạng | Việc còn lại | Ưu tiên |
|---|---|---|---|---|
| C.1 Dữ liệu | ≥ 250 cuộc; audio ≥ 100 cuộc / 3 giờ; ≥ 20% audio nhiễu; ≥ 60 khách đa phiên (có khách ≥ 3 phiên); ≥ 30 khách đa kênh; 3 ngành, 3 miền; ≥ 100 SKU | Đếm ngày 24/11 (bảng ở nhóm 8): 308 cuộc; 202 cuộc audio / 3,04 giờ, giọng khách Bắc 59, Trung 77, Nam 66; 65 khách đa phiên (50 khách ≥ 3 phiên); 36 khách đa kênh; audio nhiễu 45/202 cuộc (22,3%); 40 sản phẩm / 130 SKU tính cả biến thể | Không còn (catalog giữ nguyên, không sinh thêm SKU) | Xong |
| C.1 Voice / ASR | WER/CER ≥ 20 file, chuẩn hóa số; diarization; từ điển sửa tên sản phẩm; audio nhiễu; streaming | ASR mặc định là **Whisper large-v3-turbo** kèm prompt theo domain (PR 54, 24/11); PhoWhisper-small là tùy chọn cho máy nhẹ. `core/speech` (ITN, lexicon), `core/normalization`, `core/voice/` | Đo lại Turbo đúng cấu hình đang chạy; diarization; audio nhiễu; WER SĐT (bộ audio chỉ có 1 SĐT) | Thấp |
| C.1 Memory | Hết hạn theo thời gian, truy vết nguồn mỗi mẩu ký ức, chống đầu độc khi khách khai sai | Xong phần chính 2026-11-24: TTL quá hạn → xác nhận lại; `profile_facts.source` / `source_turn`; giá chỉ ghi từ tool; ca J065, J035, J167 ([báo cáo](../../eval/reports/2026-11-24/c1-memory.md)) | Ca TTL mà khách không tự nói địa chỉ (nhánh "xác nhận địa chỉ cũ" chưa chạy tới) | Cao → còn thấp |
| C.2 Harness | Session Continuity nâng cao: phát hiện KM hết hạn / hàng hết rồi xử lý khéo; voice gần real-time (Call Brief ≤ 3 s, TTFA p95 ≤ 2,5 s, ≥ 2 phiên đồng thời) | Call Brief p95 0,85–1,3 s trong lượt đo; `voicestream` có tài liệu | Đo TTFA và 2 phiên đồng thời; ca KM hết hạn | Trung bình |
| C.3 MCP | Thêm `mcp-order`, `mcp-knowledge`, phân quyền theo tool | Xong (4 server từ 2026-11-18); LLM chỉ thấy tool đọc của memory, tool ghi có log. `m1/c3-mcp.md` đã ghi đúng | Sửa dòng C.3 trong bảng `m1/README.md` | Thấp |
| C.3 A2A | Policy & Compliance Agent, QA/Evaluator Agent | Chủ ý không làm; `guard` + Jev đảm nhận vai policy | Chỉ ghi lý do khi bảo vệ | Bỏ |
| C.4 Đánh giá | ≥ 40 kịch bản + customer simulator có mức kiên nhẫn giảm dần; thêm Calls-to-Close, Tool-Call Accuracy, Recall@k RAG, p50/p95, chi phí; LLM-judge có rubric, người chấm ≥ 20 mẫu | Có đủ số đo trên `public` ([báo cáo 24/11](../../eval/reports/2026-11-24/c4-m2-metrics.md)): Calls-to-Close 1,9, Tool-Call Accuracy 91,0%, Recall@5 88,1%, kiên nhẫn giảm dần chạy thật, chi phí ≈ 0,012–0,013 USD/cuộc | Người chấm phiếu judge; 3 seed simulator; đưa vào lượt `private_v2` | Cao |
| C.5 Cải tiến | Ít nhất 2 cơ chế (thêm Reflection hoặc A/B test); ≥ 3 vòng + phân tích cải tiến gây hại; chống học nhầm "hứa đại", quay lui khi chỉ số tụt | 2 cơ chế: Knowledge Gap Loop, Reflection (25/11) với bước kiểm, người duyệt, cổng quay lui; 3 vòng trên `public` ([báo cáo](../../eval/reports/2026-11-25/c5-reflection.md)) | Người duyệt bài học; vòng chính thức trên `private_v2`; đo ≥ 3 lần mỗi vòng để qua dao động | Cao |
| C.6 Sản phẩm | Copilot gợi ý câu trả lời cho nhân viên; cảnh báo khi agent sắp cam kết sai; dashboard chỉ số C.4 | Copilot + cảnh báo trước khi gửi xong 25/11 ([c6-copilot.md](c6-copilot.md)); dashboard có các số C.4 trừ judge κ | Judge κ lên dashboard (chờ người chấm phiếu) | Thấp |

## Checklist

Đánh dấu `[x]` khi xong và có bằng chứng (lệnh / báo cáo / file). Thứ tự nhóm = thứ tự đề xuất làm.

### 1. C.1 Memory: hết hạn, provenance, khách khai sai
- [x] TTL theo key + `superseded_by` + whitelist key (`core/memory/config.py`, `profile/store.py`)
- [x] Thông tin quá TTL hiện trong brief kèm giá trị cũ, agent xác nhận một lần thay vì hỏi mở (`core/agent/prompts.py`, `core/memory/brief.py`)
- [x] KM / giá cũ tra lại theo ngày hôm nay khi nạp brief, cảnh báo khi KM hết hoặc giá lệch (`brief.py::_products`)
- [x] Ý định mua nguội: cuộc gần nhất > 180 ngày thì cảnh báo cả mẫu đang cân nhắc có thể đã cũ
- [x] Provenance: `profile_facts.source` (`turn` / `llm` / `seed`) + `source_turn`; khách nói lại cùng giá trị thì TTL tính lại
- [x] Chống đầu độc giá: giá / đơn chỉ ghi từ kết quả tool; ca J167 (khách khai giá cũ thấp hơn), memory không có giá khách nêu
- [x] Chung SĐT: J035 có `memory_expectation` (ghi vào C035, không ghi C034)
- [x] J065 (TTL địa chỉ 8 tháng): sửa mâu thuẫn nhãn, thêm `memory_expectation` + `address_ttl_check`
- [x] Xóa dữ liệu (QT-06): J095, J058
- [x] Lỗi thấy khi chạy: "Ba Đình" → "3 Đình" (chuẩn hóa số), `decision_maker` rác, HR giá không đo được khi agent đọc giá bằng chữ
- [x] Ca TTL mà khách **không** tự nói địa chỉ: J168 (`eval/testsets/add_2026-11-25/`). Lộ lỗi lên đơn về địa chỉ cũ mà không hỏi (2/2); đã chặn ở `order__create` (`address_unconfirmed`), chạy lại 4/4 lần hỏi trước khi tạo (25/11)
- [ ] J035: agent hỏi lại "em lên đơn luôn nhé?" sau khi khách đã nói chốt, có lần không lên đơn nên không xác định được C035 (lượt 2026-11-24 v2)

### 2. Đóng M1 chính thức (dùng `private_v2`)
- [ ] Nạp tiền DeepSeek (observer + judge chạy DeepSeek; 2026-11-24 báo 402 Insufficient Balance)
- [ ] Một lượt đo hai cấu hình, `--parallel 1` để latency sạch; ghi Total p95; ghi chú tập đã dùng 15–16/11
- [ ] Báo cáo đánh giá tổng để nộp: bảng chỉ số, so baseline, trước / sau cải tiến, ≥ 10 ca sai
- [ ] Video demo 5–8 phút (có kịch bản 2 cuộc gọi mục C.6) + slide ≤ 15

### 3. C.4 số đo còn thiếu ([báo cáo 24/11](../../eval/reports/2026-11-24/c4-m2-metrics.md))
- [x] Recall@k RAG: @3 89,8%, @5 94,9% (25/11, `eval/reports/rag_answers_2026-11-25/`)
- [x] Tool-Call Accuracy: `eval/runners/tool_accuracy.py`, có trong `score.py` và dashboard; public 22/11: 91,0% vs baseline 85,2%
- [x] Calls-to-Close: `reference_eval.py` tính, `score.py` in (1,9 cuộc / đơn trên public 22/11)
- [~] Đồng thuận LLM-judge ↔ người: runner + phiếu 30 cặp xong (`eval/labels/judge_sample.json`); còn **người chấm phiếu** và chạy lại judge có tài liệu shop
- [x] Simulator kiên nhẫn giảm dần: 8 quy tắc spec BTC; baseline 24/11 có 6/11 cuộc bị trừ kiên nhẫn
- [ ] Đưa 5 số trên vào báo cáo chính thức `private_v2` (RQR… + TCA + Recall@k + judge κ)
- [ ] Lượt simulator theo spec BTC: 3 seed cho cả hai cấu hình (24/11 mới chạy baseline 1 seed, 5 kịch bản)
- [~] Lỗi thấy khi đo: J06 câu chờ xưng "mình" đã sửa; agent tự hẹn lịch (J009, J038) không tái hiện, bản sửa thử làm tệ hơn nên đã gỡ ([báo cáo 25/11](../../eval/reports/2026-11-25/c4-m2.md)); J07 đọc lại đơn thiếu thời gian giao **chưa sửa**
- [x] Recall restricted 20% → 80%: ghi mã chunk nội bộ đã chặn ([báo cáo 25/11](../../eval/reports/2026-11-25/c4-m2.md))

### 4. C.5 Cải tiến
- [ ] Vòng 0 / 1 chính thức trên `private_v2`
- [~] 3 vòng + phân tích cải tiến gây hại: làm trên 30 kịch bản `public` ([báo cáo](../../eval/reports/2026-11-25/c5-reflection.md)); chưa có số trên `private_v2`, chưa bài học nào chứng minh có ích
- [x] Cơ chế thứ hai: Reflection (25/11), tab "Bài học sau cuộc gọi"; 42 bài chờ người duyệt thật
- [x] Luật chặn học nhầm "hứa đại" + ngưỡng quay lui khi chỉ số tụt (`reflection.py: check_lesson, tainted, gate`)

### 5. C.2 Harness
- [~] Runner đo TTFA p95 ≥ 100 lượt: có `eval/runners/run_voice.py` (25/11), **chưa chạy** vì ASR đang chỉnh
- [~] Thử 2 phiên đồng thời (B.5): `run_voice --calls 2`, chưa chạy
- [~] Khách ngắt lời (barge-in): xong code và test với ASR / TTS giả (25/11), chưa thử mic thật ([voice real-time](../bonus/01-voice-realtime.md))
- [ ] Thử trang `/call` với mic thật (A.13, tài liệu ghi chưa chạy lần nào)
- [x] Nén ngữ cảnh: quá 16 lượt khách thì lượt cũ thành text, bỏ kết quả tool, và được nén về khoảng 3.000 ký tự (bỏ câu xã giao trước, giữ số và quyết định; không gọi model): `core/agent/nodes.py: compress` (25/11)
- [~] KM hết hạn / hết hàng: có kịch bản (J053, J055, J136, J137; J060, J101, J110, J116), cần tách kết quả nhóm này trong lượt chính thức
- [ ] Giảm số lần gọi tool / lượt (60/1143 lượt > 8 s, 41 lượt ≥ 3 tool call)

### 6. C.6 Sản phẩm
- [x] Copilot gợi ý câu trả lời cho nhân viên ([c6-copilot.md](c6-copilot.md), 25/11)
- [x] Cảnh báo trước khi gửi, kèm luật chính sách chuyển từ [cảnh báo cam kết sai](../bonus/06-canh-bao-cam-ket.md)
- [~] Số C.4 lên dashboard: có Calls-to-Close, Recall@k, chi phí, Tool-Call Accuracy (24/11); chưa có judge κ

### 7. C.3 MCP
- [x] 4 server (catalog, order, memory, knowledge), phân quyền đọc / ghi
- [x] Sửa dòng C.3 trong bảng [../m1/README.md](../m1/README.md) ("M2 thêm `mcp-order`, `mcp-knowledge`") thành đã xong 18/11

### 8. C.1 Dữ liệu / Voice (tốn công, để cuối)

| Chỉ tiêu M2 | Đếm ngày 24/11 | Kết luận |
|---|---|---|
| ≥ 250 cuộc | 308 | Đạt |
| ≥ 100 cuộc audio / ≥ 3 giờ | 202 cuộc / 3,04 giờ | Đạt, sát ngưỡng giờ |
| ≥ 60 khách đa phiên, có khách ≥ 3 phiên | 65 khách, 50 khách ≥ 3 phiên | Đạt |
| ≥ 30 khách đa kênh | 36 | Đạt |
| 3 ngành | gia dụng, thời trang, mẹ & bé (theo catalog) | Đạt |
| 3 miền | giọng khách Bắc 59, Trung 77, Nam 66 cuộc | Đạt |
| ≥ 20% audio nhiễu | 45/202 (22,3%), `data/asr_team/noise.jsonl` | Đạt |
| ≥ 100 SKU | 40 sản phẩm, 130 SKU bán được tính cả biến thể | **Giữ nguyên, không sinh thêm** (chốt 25/11) |

Nguồn: `data/dev/*.jsonl`, `data/asr_team/manifest.jsonl`, `BTC-Data-Vong1-TEAMS/catalog/products.json` (script rời, chưa thành lệnh trong repo).

- [x] Đếm số cuộc audio và tổng giờ; giọng miền Trung
- [x] Audio nhiễu ≥ 20% (25/11): `simulator/audio/noise.py` tạo từ file sạch, không dùng ghi âm thật. Đường phố 24 cuộc (SNR 5 / 10 / 15 dB), sóng yếu 21 cuộc (băng điện thoại, mất gói). Nhiễu tổng hợp, chưa nghe thử bằng tai. Dựng lại: `PYTHONPATH=. python -m simulator.audio.noise`
- [x] Trích xuất M2 (25/11, `core/memory/consolidate.py`): phản đối kèm cách xử lý, cam kết đã hứa (phải trích đúng lời agent), cảm xúc; lưu thành sự kiện cuộc gọi, hiện ở Dòng thời gian, không đưa vào prompt
- [ ] Diarization: có đáp án `segments.json`, chưa có model tách
- [ ] Streaming ASR: đang nhận dạng cả câu sau khi khách dừng nói (B.4)
- [~] Bộ D01–D04: đã chấm (`data/asr_btc/runs/*/score.json`; PhoWhisper-small WER 13,4%, entity theo BTC 27,6%), chưa đưa vào báo cáo, chưa chấm với Turbo mặc định hiện tại; audio là TTS sạch của team
- [ ] WER cho SĐT: cả bộ audio chỉ có 1 SĐT

**ASR mặc định (Whisper Turbo, PR 54).** Số máy đo ngày 22/11 (`reports/asr/comparison_results.json`, 43 file; `benchmark_config.json` không ghi prompt nào): WER chuẩn hóa Turbo 13,35% và PhoWhisper-small 8,71%; entity 91,49% và 94,15%; tên thương hiệu tiếng Anh 100% và 71,4%; Turbo nhanh hơn 1,67 lần. Ở file dưới 60 giây (gần với câu nói khi gọi thật) Turbo tốt hơn về WER (5,23% so với 7,65%) nhưng thấp hơn về entity (85,2% so với 96,3%). Chưa chắc đây là cấu hình đang chạy (mặc định có prompt theo domain), nên chưa kết luận được model nào hơn.

- [ ] Đo lại Turbo **đúng cấu hình mặc định** (`ASR_PROMPT_ENABLED=true`, `core/normalization/whisper_normalizer.py`), trên cả 43 file và D01–D04
- [ ] Sửa bộ đếm ảo giác: `comparison_results.json` ghi 0%, nhưng transcript Turbo của S002 và S003 có câu quảng cáo YouTube do model tự chèn (cắt cụt nội dung ở S002). Đang tính thiếu
- [ ] `docs/architecture/voice/asr-benchmark.md` mục 1c còn số cũ ngày 21/11 (WER 21,24%) và câu "duy trì PhoWhisper-small" (đã thêm lưu ý ở đầu mục); `reports/asr/ASR_BENCHMARK_REPORT.md` có số lẫn nhau (bảng ghi 13,35% nhưng phần chữ ghi 2,44 lần). Sửa theo lượt đo mới
- [x] Docs ghi PhoWhisper là mặc định: đã sửa `voicestream/README.md`, `kien-truc.md`, `input-pipeline.md`, `REPO_GUIDE.md` (24/11)
- [ ] Còn lại: `input/diagrams.py` (vẽ lại SVG), `core/asr/README.md`, docstring `core/voice/asr.py`
- [~] Bộ audio bị gọi là "cuộc gọi hotline Telesale **thực tế**" trong khi là TTS của team: đã sửa `asr-benchmark.md`; còn `reports/asr/ASR_BENCHMARK_REPORT.md`. Dễ bị hiểu là dùng ghi âm khách thật
- [ ] `.env` máy dev còn `ASR_BACKEND=faster_whisper` (đã bỏ khỏi code): chạy `harness-api` không qua `run_voice.sh` thì ASR báo lỗi cấu hình. Xóa bốn dòng `ASR_*` cũ hoặc đổi sang `whisper_turbo` (`.env` không vào git, mỗi máy tự sửa)

### 9. Tài liệu nộp BTC
- [x] README: cài đặt, chạy, chạy theo BTC
- [ ] Cập nhật `docs/data-simulator/dataset-report.md` (đang là bản 146 phiên, nay 308)
- [ ] Gom "khởi tạo dữ liệu" vào README (docker, schema, index Qdrant, tải audio)
- [~] Dataset: `docs/data-simulator/dataset-report.md` có phân bố, hạn chế, PII; cần một trang gom cách sinh dữ liệu
- [x] Vòng lặp harness (`pipeline/harness-graph.md`, `pipeline.md`, `guardrail.md`), danh sách tool (`mcp/README.md`)
- [x] Thiết kế bộ nhớ: [`docs/architecture/memory/README.md`](../../architecture/memory/README.md), 9 chương (chưa có hình)
- [x] Kiến trúc tổng thể + bảng quyết định thiết kế: [`docs/architecture/overview/README.md`](../../architecture/overview/README.md)
- [ ] Rút gọn sơ đồ cũ quá chi tiết (`pipeline/`, `mcp/`, `identity/`) theo kiểu mới: ít khối, nhãn ngắn

## Quy ước

Như `../m1/README.md`: không sửa `BTC-Data-Vong1-TEAMS/`, tên field theo BTC, mỗi việc có tiêu chí "xong" kiểm bằng lệnh, số liệu ghi kèm ngày và lệnh chạy trong `docs/eval/`.
