# sudocode2026-telesale-agent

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
│   └── data/                    # Note thiết kế dataset và kế hoạch mô phỏng 120 sessions
├── scripts/                     # Scripts cho data generation, ASR, eval, automation
└── src/
    └── telesale_agent/
        ├── config/              # Env/model/provider config
        ├── generation/          # Entry points để sinh thử/sinh batch sau này
        ├── llm/                 # Provider interface + OpenAI/Gemini adapters
        └── simulator/           # Context loader + C/A simulator actors
```

## Current focus

File chính hiện tại:

- `BTC-Data-Vong1-TEAMS/data/customer_journey.csv`

File này là planning sheet cho business journey/session plan. Mỗi row là một planned session, chưa phải transcript cuối cùng. Nó giúp kiểm soát coverage trước khi sinh hội thoại thật: customer, persona, journey, channel, SKU, session role, story beats và audio coverage.

Simulator scaffold hiện tại:

- `src/telesale_agent/llm/types.py`: interface chung để đảo ngược phụ thuộc provider.
- `src/telesale_agent/llm/providers/`: adapter mẫu cho OpenAI và Gemini.
- `src/telesale_agent/simulator/`: load context BTC facts và inject vào actor C/A.
- `src/telesale_agent/generation/sample_run.py`: sample runner sinh thử một lượt C rồi A.
- `.env.example`: template config provider/model/key.

Chạy thử prompt/context mà chưa cần API key:

```bash
PYTHONPATH=src python3 -m telesale_agent.generation.sample_run --session S001 --dry-run
```

Sau khi tạo virtualenv và cài dependencies:

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
PYTHONPATH=src python3 -m telesale_agent.generation.sample_run --session S001
```

## Notes

- Source facts phải bám theo folder `BTC-Data-Vong1-TEAMS/catalog/`, `BTC-Data-Vong1-TEAMS/policy/`, `BTC-Data-Vong1-TEAMS/simulator/`, và `BTC-Data-Vong1-TEAMS/schemas/`.
- Không đưa answer key hoặc eval-only labels trực tiếp vào customer journey sheet.
- Local-only files, temporary generation scripts, logs, `.env`, và cache không nên push lên GitHub.
