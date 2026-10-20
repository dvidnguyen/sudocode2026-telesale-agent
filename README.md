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
    └── telesale_sim/
        ├── config/              # Env/model/provider config
        ├── generation/          # Vòng lặp hội thoại C-A + batch runner
        ├── llm/                 # Provider interface + OpenAI/DeepSeek/Gemini adapters
        └── simulator/           # Context loader + C/A simulator actors
```

## Current focus

File chính hiện tại:

- `BTC-Data-Vong1-TEAMS/data/customer_journey.csv`

File này là planning sheet cho business journey/session plan. Mỗi row là một planned session, chưa phải transcript cuối cùng. Nó giúp kiểm soát coverage trước khi sinh hội thoại thật: customer, persona, journey, channel, SKU, session role, story beats và audio coverage.

Simulator scaffold hiện tại:

- `src/telesale_sim/llm/types.py`: interface chung để đảo ngược phụ thuộc provider.
- `src/telesale_sim/llm/providers/`: adapter cho OpenAI, DeepSeek (mặc định) và Gemini (tùy chọn).
- `src/telesale_sim/simulator/`: load context BTC facts và inject vào actor C/A.
- `src/telesale_sim/generation/sample_run.py`: chạy thử một session đầy đủ nhiều lượt.
- `src/telesale_sim/generation/batch_run.py`: sinh toàn bộ journey, output mô tả ở `docs/data/conversation_output_format.md`.
- `.env.example`: template config provider/model/key.

Các bước chạy đầy đủ (setup, điền key, pilot, review, full run) nằm ở `docs/run_simulation.md`. Bản tóm tắt:

```bash
python3 -m venv .venv
.venv/bin/pip install -e . pytest           # cài openai + google-genai và các lệnh sim-*
.venv/bin/sim-sample --session S001 --dry-run   # xem prompt, không cần API key
.venv/bin/sim-preflight                     # check data + key (không in giá trị key)
bash scripts/run_pilot.sh                   # sau khi điền key vào .env: ping → S001 → journey J001
.venv/bin/sim-batch --run-id full-v1        # full 50 journey / 120 session, chạy lại để resume
```

## Notes

- Source facts phải bám theo folder `BTC-Data-Vong1-TEAMS/catalog/`, `BTC-Data-Vong1-TEAMS/policy/`, `BTC-Data-Vong1-TEAMS/simulator/`, và `BTC-Data-Vong1-TEAMS/schemas/`.
- Không đưa answer key hoặc eval-only labels trực tiếp vào customer journey sheet.
- Local-only files, temporary generation scripts, logs, `.env`, và cache không nên push lên GitHub.
