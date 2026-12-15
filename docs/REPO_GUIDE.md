# Cấu trúc repository

[Hướng dẫn Docker và AWS](../infra/README.md) nằm trong `infra/`. `adapters/` chứa adapter lưu trữ, vector, RAG và voice. `gateway/calls/` xử lý vòng đời, chat và voice dùng chung.

Repo có ba nhóm, không trộn lẫn. Mỗi thư mục dưới đây một dòng "để làm gì"; muốn sửa X thì xem bảng "Đi đâu khi muốn sửa gì" bên dưới. Luồng một cuộc gọi: [architecture/harness/pipeline.md](architecture/harness/pipeline.md). Kế hoạch M1: [plan-tracking/m1/](plan-tracking/m1/README.md).

- **Code chạy agent:** `app.py`, `gateway/`, `config/`, `core/`, `mcp_servers/`. Web UI ở `ui/` (Next.js, chỉ gọi gateway).
- **Data:** `BTC-Data-Vong1-TEAMS/` là gói BTC phát, giữ nguyên như nhận (gói mới thì chép đè). `data/` là data team tự tạo.
- **Đo và thử:** `eval/` (runner, bộ kịch bản, kết quả), `simulator/` (sinh hội thoại), `experiments/` (bản đã thử, không chạy trong agent).

```text
.
├── app.py              CallAgent: start_call → respond → end_call; lắp DB + graph + tools
├── run_eval.py         Entry point BTC chạy khi chấm chéo: kịch bản → trace JSONL
├── gateway/            cli.py (`harness-chat`, chat terminal); api.py (`harness-api`, FastAPI cho web UI) + các *_routes.py
├── config/             env.py đọc .env; playbook.md = luật nghiệp vụ nạp vào system prompt
├── core/               Logic agent, mỗi thư mục một việc
│   ├── agent/          Graph một lượt (LangGraph); guard.py = guard lớp 1; judge/ = guard lớp 2 (Jev)
│   ├── llm/            Model: factory, provider, vai → model, bảng llm_models (spec: specs/models-page.md)
│   ├── memory/         Long-term memory trên Postgres: profile, episodic, brief, consolidate, sweep
│   ├── identity/       "Khách là ai": resolve lúc bắt máy, evidence mỗi lượt, decider
│   ├── knowledge/      RAG chính sách: retriever, versions, sparse_colbert (BM25 + ColBERT trên Qdrant), chunk_meta
│   ├── mcp/            Client MCP của harness
│   ├── integrations/   Google Calendar (giờ gọi lại) và Google Sheets (bảng giá)
│   ├── btc/            Nạp mock tools của BTC; trạng thái chung catalog / order
│   ├── observability/  tracing (LangSmith), usage (token theo vai)
│   ├── backoffice/     Backend cho web UI, runtime không import: auth/, ops/ (Dashboard), improve/ (C.5)
│   ├── speech/         TN (chữ → lời đọc) và ITN (lời nói → chữ số)
│   ├── normalization/  Chuẩn hóa text đầu vào
│   ├── assist/         dữ kiện chính sách + luật cam kết, copilot dùng để kiểm câu trước khi gửi
│   ├── asr/            ASR local (Whisper large-v3-turbo), đo WER / CER
│   ├── input_processing/  Ghép ASR → chuẩn hóa (chưa nối vào graph)
│   └── voice/          Gọi thoại: ASR → respond_stream → TTS (xem architecture/voice/voicestream/)
├── mcp_servers/        MCP server: catalog/, order/, memory/, knowledge/
├── simulator/          Sinh hội thoại (sim-batch, sim-sample, sim-preflight), audio/, quality_report
├── data/               Data team: customer_journey_final.csv, persona_profiles.json, dev/ (hội thoại đã sinh), asr_team/
├── eval/               runners/ (chạy + chấm), testsets/ (kịch bản gán nhãn), runs/<ngày>/ (kết quả), reports/, review/
├── experiments/        Bản đã thử, không chạy trong agent: rag/, normalization/
├── tools/gpu_vllm/     Dashboard local quản lý GPU và vLLM qua SSH
├── ui/                 Web UI Next.js + shadcn: Hội thoại, Trace, Tri thức, Models (ui/CLAUDE.md)
├── tests/              Test cấp app; test module nằm trong core/*/tests
├── scripts/            install.sh, init_data.sh (dữ liệu ban đầu), run_btc.sh (chạy và chấm), setup_voice.sh / run_voice.sh, check_env.py, smoke_e2e.py, run_pilot.sh
├── compose.yaml        Postgres 17 (memory) + Qdrant (RAG): docker compose up -d --wait
├── pyproject.toml      Package, entry points (harness-chat, sim-*), pytest, ruff
├── .github/workflows/  ci.yml (import entry points, ruff, gitleaks), pr-title.yml (conventional commits)
├── docs/               Xem docs/README.md
│   ├── architecture/   Thiết kế + sơ đồ: overview/, harness/, memory/, rag/, mcp/, voice/, input/, identity/
│   ├── data-simulator/ Data BTC + data team, simulator, kế hoạch sinh
│   ├── eval/           how-to-run.md (cách chạy) + protocol.md + reports/<ngày>/
│   ├── plan-tracking/  m1/ (kế hoạch + tình trạng), m2/ (theo dõi)
│   └── specs/          Spec đã duyệt: trang UI, guard
├── references/         Tài liệu tham khảo ngoài docs (Team1_DevFest.pdf, không commit)
└── BTC-Data-Vong1-TEAMS/  Gói BTC, KHÔNG sửa
```

## Đi đâu khi muốn sửa gì

| Muốn | Mở |
|---|---|
| Đổi luật nghiệp vụ của agent | `config/playbook.md` (tăng `version`); khung prompt ở `core/agent/prompts.py` |
| Sửa tool, cách điền tham số | `core/agent/tools.py`; schema `BTC-Data-Vong1-TEAMS/schemas/tools.schema.json` |
| Thêm luật chặn câu trả lời | `core/agent/guard.py` + `core/agent/tests/test_guard.py`; Jev ở `core/agent/judge/`; thiết kế ở [guardrail.md](architecture/harness/guardrail.md) |
| Che thêm loại PII | `core/agent/pii.py`, token trong `core/identity/extract.py` |
| Chuẩn hóa lời khách | `core/agent/normalize.py`; ITN ở `core/speech/itn.py` |
| Thêm slot bộ nhớ, đổi TTL | `core/memory/config.py`, `core/agent/prompts.py`, `core/memory/consolidate.py` |
| Call Brief hiện thêm gì | `core/memory/brief.py` + `core/agent/prompts.py` |
| Ghi gì vào memory cuối cuộc | `core/memory/consolidate.py` |
| Nhận diện khách (SĐT chung, kênh) | `core/identity/evidence.py`, `decide.py` |
| RAG: chunk, index, retriever | `core/knowledge/sparse_colbert/`, `core/knowledge/retriever.py`; phiên bản chính sách theo ngày đơn ở `versions.py` ([rag/README.md](architecture/rag/README.md) phụ lục B) |
| Sinh lại hội thoại, sửa agent sim | `simulator/prompt_builder.py`, `data/huong-dan-agent.md`, `sim-batch --journeys … --redo` |
| Gọi thoại: VAD, câu chờ, ASR / TTS | [kien-truc.md](architecture/voice/voicestream/kien-truc.md) mục 6; `core/voice/`, `gateway/voice_routes.py`, `ui/app/call/` |
| Kiểm chất lượng dataset | `python -m simulator.quality_report` |
| Sinh lại / kiểm bộ kịch bản | `python -m eval.testsets.build_from_dev [--check]` |

## Quy ước

- Không sửa gì trong `BTC-Data-Vong1-TEAMS/`. Data team đặt ở `data/`, code ở `simulator/`, `core/`, `eval/`.
- Code chỉ để thử thì để trong `experiments/`; agent không import từ đó.
- Tên slot, field, tool theo từ vựng BTC (`schemas/`, `test_set/public_sample/`), vì `reference_eval.py` so chuỗi.
- Comment, docstring tiếng Anh, ngắn; tài liệu trong `docs/` tiếng Việt.
- Commit theo conventional commits (`feat(loop): …`, `docs(plan): …`); CI chạy ruff + gitleaks; PR title cũng phải đúng dạng.
- Không commit `.env`, log, file sinh tạm.

## Vì sao sắp như vậy

- **Một repo:** 3 người làm song song (harness, RAG, memory + data), ghép bằng interface và test; tách service riêng thì thêm network hop vào ngân sách latency.
- **`BTC-Data-Vong1-TEAMS/` chỉ đọc:** gói BTC chép đè khi có bản mới, nên không sửa trong đó.
- **`core/` chia theo việc:** mỗi thư mục một việc. `backoffice/` là backend cho UI; code chạy trong cuộc gọi không import nó.
- Bản ADR đầy đủ nằm trong git history (`docs/adr/`, commit trước khi gộp).
