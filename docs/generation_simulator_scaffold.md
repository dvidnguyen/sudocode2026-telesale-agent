# Generation and Simulator Scaffold

Mục tiêu scaffold này là tách rõ provider LLM khỏi logic simulator C/A.

## Mental model

```text
.env / llm.config
      ↓
LLMClient interface
      ↓
OpenAIProvider / GeminiProvider
      ↓
RoleProviderRotator
      ↓
Customer Actor (C) / Agent Actor (A)
      ↓
Context loader từ BTC source facts + customer_journey.csv
```

## Vì sao tách interface provider?

- C và A không phụ thuộc trực tiếp vào OpenAI hay Gemini.
- Có thể xoay tua provider theo role bằng env:
  - `SIM_CUSTOMER_PROVIDER_SEQUENCE=openai,gemini`
  - `SIM_AGENT_PROVIDER_SEQUENCE=gemini,openai`
- Sau này thêm Anthropic, local model, hoặc gateway thì chỉ cần implement `LLMClient`.

## Files chính

- `src/telesale_agent/config/env.py`: đọc `.env`.
- `src/telesale_agent/config/llm_config.py`: model, temperature, max tokens, provider sequence.
- `src/telesale_agent/llm/types.py`: interface chung `LLMClient`.
- `src/telesale_agent/llm/providers/openai_provider.py`: OpenAI adapter.
- `src/telesale_agent/llm/providers/gemini_provider.py`: Gemini adapter.
- `src/telesale_agent/simulator/context_loader.py`: load customer journey + CRM + persona + catalog facts.
- `src/telesale_agent/simulator/prompt_builder.py`: inject context vào prompt cho C/A.
- `src/telesale_agent/simulator/actors.py`: actor sinh lượt nói tiếp theo.
- `src/telesale_agent/simulator/provider_rotation.py`: round-robin provider theo role.
- `src/telesale_agent/generation/sample_run.py`: sample sinh thử lượt C rồi A cho một session.

## Chạy thử sau khi thêm key

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
PYTHONPATH=src python3 -m telesale_agent.generation.sample_run --session S001
```

Chạy dry-run để kiểm context/prompt mà không gọi API:

```bash
PYTHONPATH=src python3 -m telesale_agent.generation.sample_run --session S001 --dry-run
```

`.env` là file local để điền key thật. `.env.example` là template được commit.
