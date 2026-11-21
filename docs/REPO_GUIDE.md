# Cấu trúc repository

> Cập nhật: 2026-11-21 (sắp lại `core/` theo ADR `docs/adr/0003-core-layout.md`); bố cục repo theo ADR `docs/adr/0002-repo-layout-btc-readonly.md`. Mỗi thư mục một dòng "để làm gì".
> Luồng xử lý một cuộc gọi: `docs/architecture/pipeline.md`. Kế hoạch M1: `docs/plan-m1/`.

Ba nhóm, không trộn lẫn:

- **Code chạy agent:** `app.py`, `gateway/`, `config/`, `core/`, `mcp_servers/`. Web UI ở `ui/` (Next.js, chỉ gọi gateway).
- **Data:** `BTC-Data-Vong1-TEAMS/` là gói BTC phát, giữ nguyên như nhận (gói mới thì chép đè). `data/` là data team tự tạo.
- **Đo và thử:** `eval/` (runner, bộ kịch bản, kết quả), `simulator/` (sinh hội thoại), `experiments/` (bản đã thử, không chạy trong agent).

```text
.
├── app.py                 CallAgent: start_call → respond → end_call. Composition root, lắp DB + graph + tools
├── run_eval.py            Entry point BTC chạy khi chấm chéo: kịch bản → trace JSONL
├── gateway/               cli.py `harness-chat` (chat terminal, mỗi lần chạy = một cuộc gọi); api.py `harness-api` (FastAPI cho web UI:
│                          /auth/* trong auth_routes.py; /calls/* + /customers/*/timeline trong call_routes.py bọc CallAgent; /models, /providers,
│                          /runtime trong models_routes.py (trang Models, dựng lại agent theo vai); /knowledge/* trong knowledge_routes.py (trang Tri thức);
│                          /calls/{id}/voice/* + /voice/* trong voice_routes.py (gọi thoại, SSE, bọc core.voice);
│                          agent dựng trong lifespan như CLI; deps.py: current_user, optional_user theo AUTH_REQUIRED)
├── config/                Đọc .env (env.py); playbook.md = luật nghiệp vụ nạp vào system prompt
├── core/                  Logic agent, bố cục theo ADR docs/adr/0003-core-layout.md (mỗi thư mục một việc)
│   ├── agent/             Graph một lượt (LangGraph): graph, nodes, state, context, prompts, router, tools, observe, pii, normalize;
│   │                      guard.py = guard lớp 1 (luật); judge/ = guard lớp 2 bằng Jev (approve tool trước khi gọi, verify sau lượt; HARNESS_JUDGE*)
│   ├── llm/               Mọi thứ về model: factory.py (build_model, observer), settings.py (provider đọc từ .env, simulator cũng dùng),
│   │                      providers.py (key có/không, ping), runtime.py (vai → model), store.py + db.py (bảng llm_models, app_config); spec docs/specs/models-page.md
│   ├── memory/            Long-term memory trên Postgres: connect, profile/, episodic/, brief, consolidate, sweep
│   ├── identity/          "Khách là ai": resolve lúc bắt máy, evidence mỗi lượt, decider; bench/ đo decider
│   ├── knowledge/         RAG chính sách: retriever.py (tài liệu vào prompt, tool policy__search), versions.py (bản chính sách theo ngày đơn),
│   │                      sparse_colbert/ (BM25 + ColBERT BGE-M3 trên Qdrant), chunk_meta/ (metadata 99 chunk cho trang Tri thức; spec docs/specs/knowledge-page.md),
│   │                      rag_eval.py (chấm retrieval theo công thức BTC, dùng chung mọi bản RAG)
│   ├── mcp/               Client MCP của harness (MCPClient, proxies, danh sách server local)
│   ├── integrations/      Google Calendar (giờ gọi lại, tool của agent) và Google Sheets (bảng giá)
│   ├── btc/               mock_tools.py: nạp mock tools tham chiếu của BTC (`eval/mock_tools.py`, không sửa); state.py: trạng thái chung catalog / order
│   ├── observability/     tracing.py (metadata LangSmith), usage.py (token LLM theo vai)
│   ├── backoffice/        Backend cho web UI, ngoài đường gọi (runtime không import):
│   │                      auth/ (tài khoản nhân viên, JWT, CLI harness-user), ops/ (số đo Dashboard),
│   │                      improve/ (C.5: `python -m core.backoffice.improve`; feedback/, knowledge_gap, answer_regression, coverage)
│   ├── speech/            TN (chữ → lời đọc, cho TTS / audio) và ITN (lời nói → chữ số, cho ASR / chat), entities   ┐
│   ├── normalization/     Chuẩn hóa text đầu vào: ITN của core.speech, sửa theo catalog, seq2seq khi thiếu dấu       │ đợt B của ADR 0003:
│   ├── asr/               ASR local (Faster-Whisper, PhoWhisper), evaluate WER/CER                                  │ gom vào text/ và voice/
│   ├── input_processing/  Ghép ASR → chuẩn hóa (chưa nối vào graph; dành cho gateway voice)                         │ sau khi nhánh ASR merge
│   └── voice/             Gọi thoại: ASR một câu → respond_stream → TTS VieNeu; câu chờ / khách chen (docs/voicestream/) ┘
├── mcp_servers/           MCP server (C.3): catalog/ bọc tool BTC, order/ tool đơn hàng (trạng thái chung qua core/btc/state.py), memory/ long-term memory, knowledge/ RAG chính sách
├── simulator/             Sinh hội thoại C-A (sim-batch, sim-sample, sim-preflight), audio/ (lời nói, TTS, ground truth ASR),
│                          quality_report, validate_facts, journey_drafts. Đọc BTC qua SIM_DATA_ROOT, data team ở data/
├── data/                  Data team tự tạo (data/README.md): customer_journey_final.csv, persona_profiles.json,
│                          huong-dan-agent.md, journey_drafts.json, EDA; dev/ = 146 hội thoại đã sinh; asr_team/ = bộ test ASR
├── eval/
│   ├── runners/           run_scenarios, trace, score, gate, run_samples, cost, run_rag_qa (agent trả lời 60 câu RAG, abstain / version);
│   │                      ASR: run_asr, score_asr, asr_report, normalize_check
│   ├── testsets/          Kịch bản gán nhãn format BTC: test_v1/ (đóng băng), dev/; build_from_dev, review (port 8766)
│   ├── runs/<ngày>/       Kết quả từng lần chạy
│   ├── reports/           Recall@k các bản RAG, bảng so sánh
│   └── review/            Trang duyệt journey ca khó
├── experiments/           Bản đã thử, không chạy trong agent (experiments/README.md): rag/ (dense, hybrid RRF), normalization/
├── tools/gpu_vllm/        Dashboard local quản lý GPU và vLLM qua SSH: BACKEND/ (FastAPI, cấu hình SSH cục bộ), UI/ (HTML/CSS/JS)
├── ui/                    Web UI Next.js 16 + shadcn (Base UI): Hội thoại, Trace, Tri thức, Models; gọi gateway qua /api/gw/* (ui/CLAUDE.md)
├── tests/                 Test cấp app (CallAgent, run_eval, testsets, feedback...); test module nằm trong core/*/tests
├── scripts/               setup_voice.sh / run_voice.sh / bench_voice.py (gọi thoại: chọn model ASR / TTS theo máy, docs/voicestream/README.md); install.sh (venv + .env + Docker + tạo bảng), run_pilot.sh, download_asr_audio.sh, check_env.py (đủ key / dịch vụ chưa, không in key), smoke_e2e.py (một cuộc qua UI → gateway → agent); cài và chạy: README mục "Cài đặt và chạy"
├── compose.yaml           Postgres 17 (memory) + Qdrant (RAG): docker compose up -d --wait
├── pyproject.toml, uv.lock  Package, entry points (harness-chat, sim-*), pytest, ruff
├── .github/workflows/     ci.yml: import entry points, ruff, gitleaks · pr-title.yml: conventional commits
├── docs/
│   ├── architecture/      Thiết kế hiện hành + sơ đồ (pipeline, harness-graph, guardrail, identity, rag, mcp, audio, input-pipeline, asr-benchmark)
│   ├── plan-m1/           Tình trạng + kế hoạch M1 theo từng mục C của đề
│   ├── eval/              Báo cáo các lượt đo (dev, round 0, main public sample) và báo cáo ASR / chuẩn hóa
│   ├── specs/             Spec đã duyệt (Models, Tri thức, guard Jev)
│   ├── voicestream/       Gọi thoại realtime: kiến trúc, module dùng model / lib gì, số đo, checklist tiến độ
│   ├── data/              btc-data-guide.md (bản đồ gói BTC), dataset_report.md (sinh từ quality_report), ghi chú chuẩn bị data
│   ├── simulator/         Cách sinh hội thoại, dữ liệu mỗi vai nhận
│   └── adr/               Quyết định kiến trúc
└── BTC-Data-Vong1-TEAMS/  Gói BTC, KHÔNG sửa: catalog/ policy/ schemas/ eval/ asr/ rag/ test_set/, simulator/personas.json +
                           customer_simulator_spec.md, README.md, DIEU-CHINH-DE.md, GIAI-DAP-MENTOR.md, đề bài PDF
```

## Đi đâu khi muốn sửa gì

| Muốn | Mở |
|---|---|
| Thêm / đổi luật nghiệp vụ của agent | `config/playbook.md` (có `version`); khung prompt ở `core/agent/prompts.py` |
| Thêm / sửa tool, cách điền tham số từ state | `core/agent/tools.py`; schema tham chiếu `BTC-Data-Vong1-TEAMS/schemas/tools.schema.json` |
| Thêm luật chặn câu trả lời | `core/agent/guard.py` + test trong `core/agent/tests/test_guard.py`; thiết kế ba lớp và bảng luật ở `docs/architecture/guardrail.md`, spec Jev ở `docs/specs/guard-*.md`; lớp 2 Jev: câu hỏi ở `core/agent/judge/questions.py`, bảng quyết định `decide.py` (`BLOCKING_TOOLS` = tool được chặn), node `approve` trong `core/agent/nodes.py`, hiệu chuẩn `eval/runners/run_judge_cases.py` (`eval/judge/*_cases.json`) |
| Che thêm loại PII | `core/agent/pii.py`, token trong `core/identity/extract.py` |
| Chuẩn hóa lời khách (teencode, số, đơn vị) | `core/agent/normalize.py`; ITN ở `core/speech/itn.py` |
| Thêm slot bộ nhớ hoặc đổi TTL | `core/memory/config.py`, nhãn ở `core/agent/prompts.py`, kiểm giá trị ở `core/memory/consolidate.py` |
| Call Brief hiện thêm gì | `core/memory/brief.py` + `core/agent/prompts.py` |
| Ghi gì vào long-term memory ở cuối cuộc | `core/memory/consolidate.py` |
| Nhận diện khách (SĐT chung, kênh) | `core/identity/evidence.py`, câu hỏi ở `decide.py` |
| RAG: chunk, index, retriever | `core/knowledge/sparse_colbert/`, đưa vào prompt ở `core/knowledge/retriever.py`; phiên bản chính sách theo ngày đơn (đọc changelog BTC, so ngày trong code, sinh mục prompt) ở `core/knowledge/versions.py`, lệnh ở `docs/architecture/rag.md` phụ lục B |
| Sinh lại hội thoại, sửa hành vi agent sim | `simulator/prompt_builder.py`, `data/huong-dan-agent.md`, chạy `sim-batch --journeys … --redo` |
| Gọi thoại: VAD, câu chờ, ASR / TTS live | `docs/voicestream/kien-truc.md` mục 6; code `core/voice/`, `gateway/voice_routes.py`, `ui/app/call/` |
| Kiểm chất lượng dataset | `python -m simulator.quality_report` |
| Sinh lại / kiểm bộ kịch bản gán nhãn | `python -m eval.testsets.build_from_dev [--check]` |

## Quy ước

- Không sửa gì trong `BTC-Data-Vong1-TEAMS/`. Data team đặt ở `data/`, code ở `simulator/`, `core/`, `eval/`.
- Code chỉ để thử thì để trong `experiments/`; agent không import từ đó.
- Tên slot / field / tool theo từ vựng BTC (`schemas/`, `test_set/public_sample/`), vì `reference_eval.py` so chuỗi.
- Comment / docstring tiếng Anh, ngắn; tài liệu trong `docs/` tiếng Việt.
- Commit theo conventional commits (`feat(loop): …`, `docs(plan): …`); CI chạy ruff + gitleaks; PR title cũng phải đúng dạng.
- Không commit `.env`, log, file sinh tạm.
