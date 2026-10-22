# Hướng dẫn cấu trúc repository

Tài liệu này mô tả các thư mục và thành phần hiện có trong repository `sudocode2026-telesale-agent`, dựa trên mã nguồn, tài liệu và dữ liệu có trong repo. Các thư mục có `.gitkeep` được ghi rõ là khung dự kiến, chưa phải module đã triển khai.

## 1. Repository làm gì?

Đây là monorepo cho dự án telesale/call-center agent SUDO CODE 2026. Repo hiện phục vụ hai hướng liên quan nhưng khác nhau:

1. **Simulator sinh dữ liệu hội thoại C-A**: code Python nằm ở `src/telesale_sim/`, đọc customer journey và source facts BTC, gọi LLM cho vai khách hàng (C) và agent tham chiếu (A), chạy tool giả lập, rồi ghi transcript/log theo batch.
2. **Kiến trúc agent cuối cùng**: được phác thảo trong `docs/phase1/`, các thư mục `core/`, `apps/`, `mcp-servers/`, `eval/`, `infra/` và các schema dùng chung. Phần lớn các module này hiện mới là placeholder `.gitkeep`.

Gói dữ liệu và tài liệu đề bài của BTC nằm riêng trong `BTC-Data-Vong1-TEAMS/`. Đây là nguồn dữ kiện cho simulator và định dạng tham chiếu cho agent/evaluation.

## 2. Sơ đồ tổng quan

```text
.
├── apps/                         # Khung lớp ứng dụng
├── BTC-Data-Vong1-TEAMS/         # Dữ liệu, policy, schema, eval và đề bài BTC
├── contracts/schemas/            # Bản schema hợp đồng đặt ở repo gốc
├── core/                         # Khung module lõi dự kiến
├── docs/                         # Kiến trúc, hướng dẫn, ghi chú dữ liệu
├── eval/                         # Khung đánh giá dự kiến
├── infra/                        # Khung hạ tầng dự kiến
├── mcp-servers/                  # Khung MCP commerce và memory
├── scripts/                      # Script vận hành
├── simulator/                    # Vị trí simulator theo sơ đồ; hiện là placeholder
├── src/telesale_sim/             # Simulator Python đang triển khai
└── tests/                        # Kiểm thử simulator hiện tại
```

## 3. Thành phần ở thư mục gốc

- **`README.md`**: giới thiệu repo, mục tiêu, cấu trúc và cách chạy các bước simulator. Đây là điểm bắt đầu để hiểu dự án.
- **`CHANGELOG.md`**: nhật ký thay đổi; ghi lại khung monorepo, simulator, provider, batch runner, preflight và các quyết định cấu hình.
- **`pyproject.toml`**: metadata và cấu hình đóng gói Python; khai báo Python >=3.11, dependencies chính và ba lệnh `sim-sample`, `sim-batch`, `sim-preflight`.
- **`requirements.txt`**: danh sách gói Python phụ trợ/được ghim phiên bản cho môi trường phát triển.
- **`.env.example`**: mẫu biến môi trường cho OpenAI, DeepSeek, Gemini, đường dẫn dữ liệu và thứ tự provider theo vai. Tạo `.env` từ file này và điền key cục bộ; không commit secret.
- **`.gitignore`**: quy tắc loại file cục bộ, môi trường và kết quả sinh khỏi Git.
- **`.venv/`**: môi trường Python cục bộ nếu đã được tạo. Đây là dependencies cài trên máy, không phải mã nguồn dự án.
- **`.git/`**: dữ liệu nội bộ của Git, không phải nội dung ứng dụng cần mô tả hoặc chỉnh sửa.

## 4. Dữ liệu và đặc tả BTC: `BTC-Data-Vong1-TEAMS/`

Đây là gói tham chiếu chính của đề bài. Simulator đọc dữ liệu ở đây; policy, catalog và schema là căn cứ để tránh sinh thông tin kinh doanh tùy tiện.

### `catalog/`

Danh mục khách hàng/sản phẩm và các dữ kiện thay đổi theo thời gian:

- `crm_seed.json`: hồ sơ CRM mẫu, định danh khách hàng, kênh liên hệ và lịch sử liên quan.
- `products.json`, `products.csv`: danh mục SKU/sản phẩm và thuộc tính; có hai định dạng thuận tiện cho code và phân tích.
- `promotions.json`: chương trình khuyến mãi, thời hạn và điều kiện áp dụng.
- `inventory_timeline.json`: biến động tồn kho theo mốc ngày, để xác định tình trạng đúng tại ngày gọi.

### `data/`

Dữ liệu phân tích và kế hoạch hành trình khách hàng. Bao gồm các bản CSV/JSON customer journey, báo cáo EDA, notebook phân tích, bảng review persona và file mapping journey theo persona. `customer_journey_final.csv` là đầu vào mặc định của simulator; mỗi dòng mô tả một session trong journey, không phải transcript đã sinh. `README.md` trong thư mục giải thích riêng cách chuẩn bị dữ liệu.

### `simulator/`

- `personas.json`: các kiểu hành vi/giọng điệu và phản ứng của khách hàng giả lập.
- `customer_simulator_spec.md`: đặc tả simulator, cách chạy và các yêu cầu log.

### `policy/`

Các tài liệu nghiệp vụ để grounding câu trả lời: chính sách bảo hành/đổi trả/vận chuyển/thanh toán, khuyến mãi, FAQ, playbook telesale, quy trình COD/hoàn hàng, thông số sản phẩm, nội quy nhân viên và thông báo lịch nghỉ. Có changelog chính sách; file đổi trả có bản hết hiệu lực, cần chú ý trạng thái phiên bản khi dùng làm nguồn.

### `schemas/`

- `call_brief.schema.json`, `handoff_brief.schema.json`: cấu trúc tóm tắt cuộc gọi và bàn giao.
- `tools.schema.json`: giao kèo tên tool, tham số và dữ liệu đầu vào/đầu ra.
- `trace_log.schema.json`: định dạng trace phục vụ chấm điểm.
- `scenario_format.md`: giải thích định dạng scenario/test case.

### `eval/`

- `mock_tools.py`: tool giả lập/tham chiếu để thực hiện các thao tác nghiệp vụ.
- `reference_eval.py`: evaluator tham chiếu và các phép đo.
- `llm_judge_rubric.json`: rubric đánh giá bằng LLM.
- `make_example_trace.py`: tạo trace ví dụ.
- `huong-dan-do-latency.md`: hướng dẫn đo độ trễ.
- `runs/`: JSONL baseline/full và report ví dụ; đây là kết quả minh họa, không phải mã chạy chính.

### Các thư mục BTC khác

- **`asr/ground_truth.json`**: dữ liệu tham chiếu phục vụ kiểm tra ASR.
- **`rag/qa_labeled.json`**: câu hỏi/nhãn dùng để đánh giá retrieval và trả lời theo tài liệu.
- **`test_set/public_sample/`**: bảy scenario mẫu `SAMPLE-01.json` đến `SAMPLE-07.json` để tham khảo format test công khai.
- **Các file cấp gốc**: `README.md` giới thiệu gói; `DIEU-CHINH-DE.md` và `GIAI-DAP-MENTOR.md` ghi điều chỉnh đề và giải đáp; PDF là đề bài gốc; `.gitignore` áp dụng riêng trong gói dữ liệu.

## 5. Code simulator hiện hành: `src/telesale_sim/`

Đây là phần Python có triển khai thực tế. Mã được đặt theo `src` layout để cài package bằng `pip install -e .`.

### `config/`

- `env.py`: đọc `.env` và lấy biến chuỗi, số, danh sách; kiểm tra biến bắt buộc.
- `llm_config.py`: cấu hình provider/model, temperature, token limit và chuỗi provider cho từng vai.
- `__init__.py`: khai báo package.

### `llm/`

- `types.py`: giao diện chung gồm message, request, response và protocol client; các phần còn lại không cần phụ thuộc trực tiếp vào SDK cụ thể.
- `registry.py`: tạo client theo tên provider và tạo danh sách client luân phiên theo vai.
- `providers/openai_provider.py`: adapter OpenAI.
- `providers/deepseek_provider.py`: adapter DeepSeek qua API tương thích Chat Completions.
- `providers/gemini_provider.py`: adapter Gemini.
- Các `__init__.py`: khai báo package con.

### `simulator/`

- `types.py`: kiểu dữ liệu nội bộ cho tool call, turn, role facts, context mô phỏng và kết quả session.
- `context_loader.py`: đọc customer journey và source files, dựng context cho session.
- `source_facts.py`: nạp mock tools từ gói BTC để dùng làm nguồn/logic tham chiếu.
- `role_facts.py`: xác thực facts trong journey với CRM/catalog/tồn kho theo ngày, sau đó tách facts mà khách và agent được phép biết.
- `validate_facts.py`: lệnh kiểm tra toàn bộ generation facts và báo lỗi dữ liệu không khớp.
- `actors.py`: gọi LLM để sinh phản hồi actor và phân tích JSON trả về.
- `prompt_builder.py`: xây prompt riêng cho customer và agent, bao gồm lịch sử, facts và tool context phù hợp từng vai.
- `agent_tools.py`: chạy tool call do agent phát ra, lọc field nội bộ trước khi đưa vào transcript.
- `customer_state.py`: theo dõi trạng thái/kiên nhẫn khách qua các lượt.
- `provider_rotation.py`: xoay provider theo chuỗi cấu hình.

### `generation/`

- `conversation_loop.py`: điều phối từng session qua các lượt C-A, chạy tool, theo dõi outcome, cảnh báo parse và lưu memory giữa session.
- `batch_run.py`: nhóm session theo journey, chạy lần lượt để giữ continuity, ghi `transcripts.jsonl`, `simulator_log.jsonl`, `errors.jsonl` và `manifest.json`; hỗ trợ tiếp tục run và chọn journey.
- `sample_run.py`: chạy thử một session, có chế độ dry-run để xem prompt.
- `preflight.py`: xác minh dữ liệu/cấu hình provider; tùy chọn ping API, không hiển thị giá trị secret.
- `__init__.py`: khai báo package.

### `src/telesale_sim/__init__.py`

Đánh dấu package gốc của simulator.

## 6. Kiểm thử: `tests/`

- `test_providers.py`: kiểm tra adapter và hành vi provider.
- `test_role_facts.py`: kiểm tra validate và phân tách facts theo vai.
- `test_preflight.py`: kiểm tra preflight và cấu hình cần thiết.
- `test_conversation_loop.py`: kiểm tra vòng hội thoại, tool và kết quả session.

Đây là test của simulator scaffold, không đồng nghĩa toàn bộ agent architecture trong `core/` đã được kiểm thử/triển khai.

## 7. Hợp đồng ở repo gốc: `contracts/`

`contracts/schemas/` chứa bản sao schema BTC gồm `call_brief.schema.json`, `handoff_brief.schema.json`, `tools.schema.json` và `trace_log.schema.json`. Mục tiêu là có một vị trí hợp đồng chung cho các module tương lai; khi cập nhật cần đồng bộ với nguồn BTC và tài liệu phiên bản contract.

## 8. Tài liệu dự án: `docs/`

- **`phase1/01_structure.md`**: sơ đồ module, quy tắc phụ thuộc và quy ước tổ chức.
- **`phase1/02_modules.md`**: vai trò, input/output và owner dự kiến của harness, memory, RAG, guardrails, tools, briefs và LLM.
- **`phase1/03_contracts.md`**: draft contract chung.
- **`adr/0001-monorepo-structure.md`**: quyết định chọn monorepo chia module, bối cảnh và hệ quả.
- **`architecture/overview-highlevel.jpg`**, **`Multi-level memories.jpg`**: sơ đồ kiến trúc tổng quan và memory nhiều tầng.
- **`generation_simulator_scaffold.md`**: mô tả simulator scaffold và cách nối các thành phần.
- **`run_simulation.md`**: runbook cài môi trường, cấu hình key, chạy pilot và batch.
- **`simulator_injection.md`**: mô tả facts, memory, tool và state được đưa vào prompt C/A.
- **`data/dataset_preparation_notes.md`**: lưu ý thiết kế dataset, source facts, coverage và eval.
- **`data/120_conversation_simulation_plan.md`**: mục tiêu/coverage của 120 session và quy trình sinh.
- **`data/conversation_output_format.md`**: cấu trúc output JSONL, memory giữa session và giới hạn hiện tại.
- **`REPO_GUIDE.md`**: tài liệu giải thích repo này.

## 9. Các thư mục khung hiện chưa có implementation

Những thư mục này đang giữ chỗ bằng `.gitkeep`. Ý nghĩa dưới đây là mục tiêu kiến trúc được mô tả trong docs, không phải cam kết rằng code đã có.

- **`apps/api/`**: dự kiến nhận request/call event, quản lý session/stream và gọi core. Hiện chỉ có `.gitkeep`.
- **`core/`**: các module lõi được chia theo năng lực. Những nhánh `harness/`, `memory/`, `rag/`, `guardrails/`, `tools/`, `briefs/`, `llm/` mỗi nhánh có các chỗ `interface/`, `impl/`, `mock/`, `tests/`; hiện chỉ là placeholder.
- **`eval/`**: `baselines/`, `reports/`, `runners/`, `testsets/hard/`, `testsets/multi_session/` là chỗ dành cho baseline, bộ test và runner đánh giá. Chưa chứa runner/testset thực tế.
- **`infra/`**: placeholder cho container, cấu hình môi trường và deploy.
- **`mcp-servers/mcp-commerce/`**: dự kiến bọc chức năng commerce thành MCP server.
- **`mcp-servers/mcp-memory/`**: dự kiến cung cấp memory qua MCP.
- **`simulator/`**: placeholder theo kiến trúc cấp repo; simulator Python đang nằm trong `src/telesale_sim/`.
- **`scripts/`**: có `run_pilot.sh` để chạy luồng preflight → sample → một journey; `.gitkeep` giữ chỗ cho script khác.

## 10. Luồng dữ liệu chính hiện nay

```text
BTC catalog + CRM + personas + customer_journey_final.csv
                         ↓
              context_loader / role_facts
                         ↓
              prompt_builder (C và A)
                         ↓
       provider adapters + conversation_loop
                         ↓
       agent tool runner dùng BTC mock_tools
                         ↓
       batch_run ghi transcript / simulator log
```

Journey chỉ là kế hoạch session. Tool/catalog/policy là nguồn sự thật cho giá, tồn kho, khuyến mãi và chính sách. Context được phân quyền theo vai để customer simulator không nhận toàn bộ thông tin agent cần dùng. Batch chạy theo journey để session sau kế thừa memory thích hợp.

## 11. Lệnh chạy được khai báo

Sau khi tạo môi trường và cài package (`pip install -e .`), các console command khai báo trong `pyproject.toml` là:

- `sim-sample --session S001 --dry-run`: xem prompt cho session mà không gọi API.
- `sim-preflight`: kiểm tra dữ liệu/cấu hình; có thể dùng `--ping` để thử provider.
- `sim-batch --run-id <id>`: sinh batch journey và ghi kết quả vào `outputs/runs/<id>/`.

Chi tiết cờ và quy trình chạy nằm trong `docs/run_simulation.md`. Việc gọi provider thật cần API key hợp lệ trong `.env`.

## 12. Ghi chú về mức độ đầy đủ

- Simulator C-A, provider adapters, context/fact loader, batch runner và một số test đã có code.
- Agent production architecture (API, harness, memory nhiều tầng, RAG, guardrails, MCP, infra và eval runner ở repo gốc) hiện mới được mô tả/đặt khung.
- `BTC-Data-Vong1-TEAMS/eval/` là code tham chiếu BTC; nó khác với thư mục `eval/` cấp repo, hiện mới là khung cho eval của team.
- File output `outputs/` và `.env` là dữ liệu cục bộ/được ignore; không xuất hiện trong danh sách file mã nguồn chuẩn.
- Tài liệu này giải thích theo vai trò và nhóm file, không nhúng lại toàn bộ nội dung dữ liệu khách hàng, transcript, binary PDF/JPEG, hoặc dependency bên trong `.venv`.
