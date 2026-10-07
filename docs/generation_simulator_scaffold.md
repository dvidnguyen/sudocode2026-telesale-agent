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

- `src/config/env.ts`: đọc `.env`.
- `src/config/llm.config.ts`: model, temperature, max tokens, provider sequence.
- `src/llm/types.ts`: interface chung `LLMClient`.
- `src/llm/providers/openai.provider.ts`: OpenAI adapter.
- `src/llm/providers/gemini.provider.ts`: Gemini adapter.
- `src/simulator/contextLoader.ts`: load customer journey + CRM + persona + catalog facts.
- `src/simulator/promptBuilder.ts`: inject context vào prompt cho C/A.
- `src/simulator/actors.ts`: actor sinh lượt nói tiếp theo.
- `src/simulator/providerRotation.ts`: round-robin provider theo role.
- `src/generation/sampleRun.ts`: sample sinh thử lượt C rồi A cho một session.

## Chạy thử sau khi thêm key

```bash
npm install
npm run sim:sample -- --session S001
```

`.env` là file local để điền key thật. `.env.example` là template được commit.
