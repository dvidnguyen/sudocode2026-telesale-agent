# Generation and Simulator Scaffold

Mục tiêu scaffold này là tách rõ provider LLM khỏi logic simulator C/A.

## Mental model

```text
.env / llm.config
      ↓
LLMClient interface
      ↓
OpenAIProvider / DeepSeekProvider (/ GeminiProvider tùy chọn)
      ↓
RoleProviderRotator
      ↓
Customer Actor (C) / Agent Actor (A)
      ↓
Context loader từ BTC source facts + customer_journey_final.csv
      ↓
Role facts: tách customer_facts / agent_facts, validate với catalog + CRM
```

## Vì sao tách interface provider?

- C và A không phụ thuộc trực tiếp vào OpenAI, DeepSeek hay Gemini.
- Có thể xoay tua provider theo role bằng env:
  - `SIM_CUSTOMER_PROVIDER_SEQUENCE=openai,deepseek`
  - `SIM_AGENT_PROVIDER_SEQUENCE=deepseek,openai`
- Sau này thêm Anthropic, local model, hoặc gateway thì chỉ cần implement `LLMClient`.

## Files chính

- `src/telesale_sim/config/env.py`: đọc `.env`.
- `src/telesale_sim/config/llm_config.py`: model, temperature, max tokens, provider sequence.
- `src/telesale_sim/llm/types.py`: interface chung `LLMClient`.
- `src/telesale_sim/llm/providers/openai_provider.py`: OpenAI adapter.
- `src/telesale_sim/llm/providers/deepseek_provider.py`: DeepSeek adapter (OpenAI-compatible Chat Completions, `DEEPSEEK_BASE_URL`).
- `src/telesale_sim/llm/providers/gemini_provider.py`: Gemini adapter (tùy chọn).
- `src/telesale_sim/simulator/context_loader.py`: load `data/customer_journey_final.csv` (đổi bằng `SIM_JOURNEY_FILE`) + CRM + persona + catalog facts.
- `src/telesale_sim/simulator/source_facts.py`: import `eval/mock_tools.py` của BTC để lấy catalog, tồn kho theo ngày, CRM đúng logic chấm.
- `src/telesale_sim/simulator/role_facts.py`: validate `generation_facts_json` với catalog/CRM rồi tách facts theo vai.
- `src/telesale_sim/simulator/validate_facts.py`: CLI validate toàn bộ journey sheet.
- `src/telesale_sim/simulator/prompt_builder.py`: inject context vào prompt cho C/A.
- `src/telesale_sim/simulator/actors.py`: actor sinh lượt nói tiếp theo.
- `src/telesale_sim/simulator/provider_rotation.py`: round-robin provider theo role.
- `src/telesale_sim/simulator/customer_state.py`: patience/irritation theo 8 quy tắc của BTC simulator spec.
- `src/telesale_sim/simulator/agent_tools.py`: A gọi BTC `mock_tools` với `on = call_date`, lọc field nội bộ.
- `src/telesale_sim/generation/conversation_loop.py`: vòng lặp nhiều lượt C ↔ A cho một session, quyết outcome, soát bịa giá.
- `src/telesale_sim/generation/batch_run.py`: chạy theo journey, truyền memory session trước, ghi output (xem `docs/data/conversation_output_format.md`).
- `src/telesale_sim/generation/sample_run.py`: chạy thử một session (không có memory) hoặc `--dry-run` xem prompt.

Chi tiết cách inject thông tin cho từng vai: `docs/simulator_injection.md`.

## Tách facts theo vai

`generation_facts_json` trong journey final là một blob chung. Trước khi vào prompt, mỗi session được
đối chiếu với `products.json`, `inventory_check(on=call_date)` và `crm_seed.json`; lệch một field là raise
`FactValidationError`, không sinh hội thoại.

| Vai | Nhận | Không nhận |
|---|---|---|
| Customer (C) | tên, xưng hô, vùng, kênh + định danh kênh, `call_date`, `primary_need`, tên sản phẩm quan tâm, size/màu muốn mua, patience theo `session_no`, lịch sử session/đơn của chính mình trong CRM | giá, tồn kho, bảo hành, `room_area_m2` (là spec sản phẩm, không phải phòng của khách), `variant_sku`, phụ thu size |
| Agent (A) | sản phẩm: SKU, tên, category, giá niêm yết, attributes, tồn kho ngày gọi; biến thể + tồn kho biến thể; CRM seed sessions/orders | persona của khách |

Chưa đưa khuyến mãi vào static facts: journey chưa có promo claim, và `pricing_get_quote` cần địa chỉ để xét KM theo vùng.
`customer_facts.session_specific` đang rỗng vì journey final chưa có fact riêng từng session (budget, blocker, giá đã báo).

```bash
PYTHONPATH=src python3 -m telesale_sim.simulator.validate_facts
PYTHONPATH=src python3 -m unittest discover -s tests
```

## Chạy thử sau khi thêm key

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -e .   # cài openai + google-genai từ pyproject.toml
PYTHONPATH=src python3 -m telesale_sim.generation.sample_run --session S001
```

Chạy dry-run để kiểm context/prompt mà không gọi API:

```bash
PYTHONPATH=src python3 -m telesale_sim.generation.sample_run --session S001 --dry-run
```

`.env` là file local để điền key thật. `.env.example` là template được commit.
