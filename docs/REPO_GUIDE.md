# Cấu trúc repository

> Cập nhật: 2026-11-07, theo cây file trên `main` + nhánh `feat/c1-pii-observe-dataset-quality`. Mỗi thư mục một dòng "để làm gì"; file nào hay phải mở thì ghi riêng. Luồng xử lý một cuộc gọi: `docs/architecture/pipeline.md`. Kế hoạch M1: `docs/plan-m1/`.

```text
.
├── app.py                 CallAgent: start_call → respond → end_call. Composition root, lắp DB + graph + tools
├── run_eval.py            Entry point BTC yêu cầu — ĐANG HỎNG (import module đã xoá), viết lại ở C.4
├── gateway/               Cổng vào, không có logic AI
│   └── cli.py             `harness-chat`: chat trên terminal, mỗi lần chạy = một cuộc gọi
├── config/                Đọc .env và cấu hình provider LLM (dùng chung agent + simulator)
│   ├── env.py             load_env_file, optional_env / required_env / int_env
│   └── llm_config.py      model, temperature, max tokens theo provider (deepseek, openai, gemini)
├── core/                  Logic agent
│   ├── loop/              Vòng lặp một lượt (LangGraph)
│   │   ├── graph.py       Nối node và edge: perceive → [retrieve] → turn → tools ⇄ agent → guard
│   │   ├── nodes.py       Thân các node; `_prompt` ghép system prompt; `window` cắt lịch sử 16 lượt
│   │   ├── prompts.py     SYSTEM_PROMPT, khối khách hàng, khối Call Brief, nhãn slot
│   │   ├── tools.py       10 tool: 9 tool BTC bọc lại + privacy__delete_data; điền on / SĐT / địa chỉ từ state
│   │   ├── guard.py       Luật kiểm câu trả lời (giá không nguồn, nhận là người, lộ nội bộ) + câu fallback
│   │   ├── pii.py         Vault PII: SĐT / địa chỉ ↔ token [PHONE_n] / [ADDRESS_n]
│   │   ├── observe.py     Trích xuất theo lượt (intent, questions, claims, facts, facts_used) → turn_notes
│   │   ├── knowledge.py   Retriever RAG (Qdrant) + docs_block; che chunk NOI-BO, KM-06
│   │   ├── state.py       CallState: messages, on, identity, customer, slots, docs, brief, pii, turn_notes
│   │   ├── context.py     CallContext: long_term_memory (None = baseline không bộ nhớ)
│   │   ├── llm.py         build_model(): DeepSeek qua API OpenAI-compatible, thinking tắt
│   │   └── tests/         test_graph (tool, schema), test_guard (PII, guard, fallback), test_observe, test_short_term
│   ├── identity/          "Khách là ai" (docs/architecture/identity.md)
│   │   ├── resolve.py     Lúc bắt máy: identity kênh → CRM → Customer
│   │   ├── evidence.py    Mỗi lượt: câu hỏi cho decider → đổi state.customer (nơi duy nhất đổi)
│   │   ├── decide.py      Bộ câu hỏi theo status; LLMDecider / FakeDecider
│   │   ├── extract.py     Regex SĐT, che tên / số trước decider, token vault
│   │   ├── model.py       Customer, Candidate, status
│   │   └── bench/         `python -m core.identity.bench`: 44 ca đo decider
│   ├── memory/            Long-term memory trên Postgres (docs/architecture/harness-graph.md mục 5)
│   │   ├── connect.py     open_db(): pool + tạo bảng → MemoryDB (checkpointer + LongTermMemory)
│   │   ├── db.py          Schema: profile_facts (superseded_by), episodes, episode_events, forgotten
│   │   ├── config.py      FACT_TTL_DAYS (tên slot BTC), EPISODE_SLOTS, EVENT_TYPES, OUTCOMES
│   │   ├── profile/       ProfileStore: write/set (supersede), current (TTL), history, forget
│   │   ├── episodic/      EpisodeStore: open, add_event, close, recent, events, open_items
│   │   ├── brief.py       build_brief(): Call Brief theo call_brief.schema.json + kiểm tra tính mới
│   │   ├── consolidate.py end_call: tool events + turn_notes + 1 LLM → memory; ConsolidateResult.writes
│   │   ├── sweep.py       `python -m core.memory.sweep`: đóng episode chưa có summary
│   │   └── tests/         test_brief (call 1 → brief call 2, consolidate v2), test_stores, test_config_db
│   ├── rag_sparse_colbert/  RAG đang dùng: BM25 + ColBERT (BGE-M3) trên Qdrant — impl/ingest, indexer, retriever, evaluate
│   └── rag_dense/, rag_hybric/, rag_hybric_colbert/   Biến thể đã thử để so sánh (eval/reports)
├── contracts/schemas/     Bản sao schema BTC dùng chung: call_brief, handoff_brief, tools, trace_log
├── eval/
│   └── reports/           Kết quả Recall@k của 4 biến thể RAG (`reference_eval.py --rag`)
├── tests/test_app.py      Test cấp CallAgent: nhận diện, nháp song song, RAG vào prompt, PII
├── scripts/               install.sh (đang lỗi), run_pilot.sh (ping provider + 1 session simulator)
├── docker-compose.yml     Postgres 17 (short-term checkpoint + long-term memory)
├── compose.yaml           Qdrant (chỉ khi bật RAG)
├── pyproject.toml         Package, entry points (harness-chat, sim-*), ruff
├── .github/workflows/     ci.yml: import entry points, ruff, gitleaks · pr-title.yml: tiêu đề PR theo conventional commits
├── docs/
│   ├── architecture/      Thiết kế hiện hành: pipeline.md (luồng đầy đủ), harness-graph.md, identity.md, rag.md
│   ├── plan-m1/           Tình trạng + kế hoạch M1 theo từng mục C của đề, checklist theo dõi tiến độ
│   ├── data/              dataset_preparation_notes.md (ghi chú BTC/mentor), dataset_report.md (sinh từ quality_report)
│   ├── simulator/         Cách sinh 120 hội thoại, dữ liệu mỗi vai nhận
│   ├── harness-checklist.md   Checklist kỹ thuật chi tiết (cũ hơn plan-m1, vẫn đúng phần lớn)
│   ├── adr/, phase1/      Quyết định ban đầu (monorepo) và thiết kế pha 1 (cũ, có thể lệch code)
│   └── REPO_GUIDE.md      File này
└── BTC-Data-Vong1-TEAMS/  Gói BTC (KHÔNG sửa) + phần của team
    ├── catalog/ policy/ schemas/ eval/ asr/ rag/ test_set/   Dữ liệu, mock tool, script chấm, 7 kịch bản mẫu của BTC
    ├── README.md, DIEU-CHINH-DE.md, GIAI-DAP-MENTOR.md, *.pdf   Đề bài, điều chỉnh, giải đáp mentor
    ├── data/              Của team: customer_journey_final.csv (120 session kế hoạch), huong-dan-agent.md (KB cho agent sim),
    │   │                  persona_profiles.json, EDA; dev/ = 120 hội thoại đã sinh (<chunk>.jsonl + <chunk>/<S>.json + logs/)
    └── simulator/         Của team: sinh hội thoại C-A
        ├── context_loader.py, role_facts.py, prompt_builder.py, actors.py, customer_state.py, agent_tools.py
        ├── generation/    batch_run (sim-batch, --journeys --redo), sample_run (sim-sample), preflight (sim-preflight), conversation_loop
        ├── quality_report.py   Gate chất lượng dataset + mô tả nộp kèm (--md)
        ├── validate_facts.py   Kiểm journey ↔ catalog / CRM / tồn kho
        ├── llm/           LLMClient + adapter OpenAI, DeepSeek
        └── tests/
```

## Đi đâu khi muốn sửa gì

| Muốn | Mở |
|---|---|
| Agent nói khác đi, thêm luật nghiệp vụ | `core/loop/prompts.py` (SYSTEM_PROMPT, brief_block) |
| Thêm / sửa tool, cách điền tham số từ state | `core/loop/tools.py`; schema tham chiếu `contracts/schemas/tools.schema.json` |
| Thêm luật chặn câu trả lời | `core/loop/guard.py: problems` + test trong `core/loop/tests/test_guard.py` |
| Che thêm loại PII | `core/loop/pii.py: redact / hide`, token trong `core/identity/extract.py` |
| Thêm slot bộ nhớ hoặc đổi TTL | `core/memory/config.py: FACT_TTL_DAYS`, nhãn ở `prompts.py: FACT_LABELS`, kiểm giá trị ở `consolidate.py: VALID` |
| Call Brief hiện thêm gì | `core/memory/brief.py: build_brief` + `prompts.py: brief_block` |
| Trích xuất theo lượt (claim mới, intent mới) | `core/loop/observe.py` (luật ở `claims_from_tools`, prompt `OBSERVE_SYSTEM`) |
| Ghi gì vào long-term memory ở cuối cuộc | `core/memory/consolidate.py` |
| Nhận diện khách (SĐT chung, kênh) | `core/identity/evidence.py`, câu hỏi ở `decide.py` |
| RAG: chunk, index, retriever | `core/rag_sparse_colbert/impl/`, cách đưa vào prompt `core/loop/knowledge.py` |
| Sinh lại hội thoại, sửa hành vi agent sim | `BTC-Data-Vong1-TEAMS/simulator/prompt_builder.py`, `data/huong-dan-agent.md`, chạy `sim-batch --journeys … --redo` |
| Kiểm chất lượng dataset | `python -m simulator.quality_report` |

## Quy ước

- Không sửa file BTC trong `BTC-Data-Vong1-TEAMS/` trừ `data/` và `simulator/` của team.
- Tên slot / field / tool theo từ vựng BTC (`schemas/`, `test_set/public_sample/`), vì `reference_eval.py` so chuỗi.
- Comment / docstring tiếng Anh, ngắn; tài liệu trong `docs/` tiếng Việt.
- Commit theo conventional commits (`feat(loop): …`, `docs(plan): …`); CI chạy ruff + gitleaks; PR title cũng phải đúng dạng.
- Không commit `.env`, log, file sinh tạm.
