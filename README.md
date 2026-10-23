# sudocode2026-telesale-agent

## Harness MVP của Huy (2026-10-23)

Phần của Huy được gom trong [AgentHarness/](AgentHarness/README.md): LangGraph pipeline,
LangChain adapters cho Gemini/gateway tương thích OpenAI, hai MCP stdio server (commerce BTC + memory mock),
RAG mock, FastAPI JSON/SSE, CLI và runner public scenarios.

```powershell
uv pip install --python .venv/Scripts/python.exe -e '.[dev]'
$env:PYTHONUTF8='1'
.venv/Scripts/python.exe -m pytest -q
.venv/Scripts/python.exe -m AgentHarness --provider fake --text 'Giá SKU-AP-X bao nhiêu?'
```

Memory/RAG vẫn là mock; SSE báo tiến trình, câu trả lời được giữ lại tới khi guardrail duyệt.
Số đo Gemini ban đầu bị giới hạn quota, chưa chứng minh đạt các KPI BTC.

Repo này dùng để phát triển hệ thống telesale / call center agent cho bài SUDO CODE 2026 vòng 1.

Mục tiêu dài hạn là xây dựng một hệ thống agent có memory đa phiên, tool calling, retrieval/policy grounding, ASR local cho audio, trace output đúng schema, và evaluation harness theo format BTC.

Phase hiện tại đang tập trung vào data foundation: giữ source facts BTC cấp, note thiết kế dataset, và bảng customer journey để chuẩn bị sinh 120 sessions cho M1. Phần transcript generation, audio/TTS, ASR hypotheses, agent implementation và eval runner sẽ được thêm sau.

## Repo layout

```text
.
├── BTC-Data-Vong1-TEAMS/        # Gói dữ liệu, schema, policy, eval public do BTC cung cấp
│   ├── catalog/                 # CRM seed, product catalog, promotion, inventory timeline
│   ├── data/                    # Data team tự chuẩn bị dựa trên source facts
│   ├── eval/                    # Mock tools, reference eval, rubric
│   ├── policy/                  # Policy/FAQ/playbook dùng làm nguồn tri thức
│   ├── schemas/                 # Contract cho tools, trace log, scenario format
│   ├── simulator/               # Persona và customer simulator spec
│   └── test_set/public_sample/  # 7 public samples để hiểu format hidden test
├── docs/
│   ├── data/                    # Ghi chú BTC/Q&A cho việc chuẩn bị dataset
│   └── simulator/               # Cách sinh 120 conversation + mỗi phía C/A nhận gì
├── scripts/                     # run_pilot.sh: ping provider + chạy thử 1 session
└── simulator/                   # Package Python `simulator` (cài bằng pip install -e .)
    ├── config/                  # Env/model/provider config
    ├── generation/              # Vòng lặp hội thoại C-A + batch runner + preflight + sample run
    ├── llm/                     # Provider interface + OpenAI/DeepSeek adapters
    ├── *.py                     # Context loader, prompt C/A, actors, patience, tool runner, facts
    └── tests/                   # Unit test (pytest)
```

## Current focus

File chính hiện tại:

- `BTC-Data-Vong1-TEAMS/data/customer_journey_final.csv`: planning sheet 120 session / 50 journey (chưa phải transcript), có cột `customer_goal` cho từng session.
- `BTC-Data-Vong1-TEAMS/data/persona_profiles.json`: tính cách, cách nói, câu mẫu cho khách (C).
- `BTC-Data-Vong1-TEAMS/data/huong-dan-agent.md`: KB nghiệp vụ cho nhân viên mẫu (A).
- `simulator/`: package sinh hội thoại C-A; output vào `BTC-Data-Vong1-TEAMS/data/dev/`.

Tài liệu simulator:

- `docs/simulator/run_120_conversations.md`: dữ liệu đầu vào, setup, cách chạy theo chunk, output, checklist review.
- `docs/simulator/injection.md`: mỗi phía (C, A) nhận thông tin gì, cố ý không đưa gì, outcome và warning.

Bản tóm tắt cách chạy:

```bash
python3 -m venv .venv
.venv/bin/pip install -e . pytest           # cài openai và các lệnh sim-*
.venv/bin/sim-sample --session S001 --dry-run   # xem prompt, không cần API key
.venv/bin/sim-preflight                     # check data + key (không in giá trị key)
bash scripts/run_pilot.sh                   # sau khi điền key vào .env: ping → 1 session thử (ghi ra thư mục tạm)
.venv/bin/sim-batch --plan-only             # scan journey file → data/dev/index.json (6 chunk)
.venv/bin/sim-batch                         # sinh các chunk còn thiếu vào data/dev, chạy lại để resume
```

## Notes

- Source facts phải bám theo folder `BTC-Data-Vong1-TEAMS/catalog/`, `BTC-Data-Vong1-TEAMS/policy/`, `BTC-Data-Vong1-TEAMS/simulator/`, và `BTC-Data-Vong1-TEAMS/schemas/`.
- Không đưa answer key hoặc eval-only labels trực tiếp vào customer journey sheet.
- Local-only files, temporary generation scripts, logs, `.env`, và cache không nên push lên GitHub.
