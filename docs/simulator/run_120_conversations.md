# Sinh 120 conversation C-A

Tài liệu này mô tả cách sinh dataset 120 session: dữ liệu đầu vào, cách chạy, output và cách review.
Mỗi vai nhận thông tin gì thì xem `docs/simulator/injection.md`.

## 1. Pipeline

```text
BTC-Data-Vong1-TEAMS/data/customer_journey_final.csv   (120 session / 50 journey)
   + nguồn BTC: catalog/, policy/, simulator/personas.json, eval/mock_tools.py
   + file team: data/persona_profiles.json (C), data/huong-dan-agent.md (A)
        │  context_loader + role_facts: validate facts với catalog / tồn kho / CRM, lệch là dừng
        ▼
C (khách)  ⇄  A (nhân viên, gọi tool trên BTC mock_tools)
        │  conversation_loop: C nói trước, A trả lời, tới khi kết thúc; tính outcome + warning
        ▼
batch_run: chạy theo journey, session sau nhận memory của session trước
        ▼
BTC-Data-Vong1-TEAMS/data/dev/   index.json + <chunk>.jsonl + <chunk>/<session_id>.json + logs/
```

## 2. Dữ liệu đầu vào

### Journey sheet `customer_journey_final.csv`
Mỗi dòng là một session đã lên kế hoạch, chưa phải transcript.

| Nhóm cột | Cột | Dùng cho |
|---|---|---|
| Khách | `customer_id`, `customer_name`, `honorific`, `region`, `persona_id` | C nhập vai, đối chiếu CRM |
| Journey | `journey_id`, `journey_name`, `journey_type`, `from_state`, `to_state`, `business_capability` | quản lý, chia chunk (không vào prompt) |
| Session | `session_id`, `session_no`, `session_count`, `call_date`, `channel`, `channel_identity` | thứ tự chạy, kênh, ngày tool |
| Nhu cầu khách | `primary_need`, `customer_goal`, `target_sku`, `target_product_name`, `generation_facts_json` | C (nhu cầu, hoàn cảnh hôm nay); code soát facts |
| Kế hoạch | `session_goal`, `session_role`, `session_outcome`, `beats`, `customer_state` | đối chiếu kết quả (không vào prompt, trừ beat của khách) |
| Audio | `audio_required`, `target_audio_sec` | bước TTS sau |

`customer_goal`: hoàn cảnh, thông tin riêng của khách (diện tích phòng, số người, địa chỉ giao giả, cách trả tiền) và
ý định hôm nay, viết bằng lời thường, không dùng nhãn outcome. Giống `customer_goal` trong public sample BTC.

Không đưa nhãn chấm (`must_not_ask`, `success_if`, `ground_truth_facts`…) vào sheet; các nhãn này sinh sau từ transcript.

### Coverage (đếm từ file final)

| Yêu cầu M1 | Có |
|---|---|
| ≥ 120 conversation | 120 session / 50 journey / 50 khách |
| Kênh | 60 hotline, 30 Fanpage, 30 Zalo |
| ≥ 40 cuộc có audio, ≥ 60 phút | 60 session đánh dấu audio × 90 giây |
| ≥ 30 SKU | 33 |
| ≥ 30 khách đa phiên | 50 (mọi journey 2–3 session) |
| ≥ 10 khách đa kênh | 17 (chat rồi hotline) |
| ≥ 2 vùng giọng, ≥ 3 persona | 3 vùng (bắc 33, trung 46, nam 41), 12 persona |

Outcome kế hoạch: `hen_goi_lai` 70, `chot_don` 37, `chua_mua` 7, `chuyen_may` 5, `doi_size` 1.

### Nguồn BTC và file team
- BTC: `catalog/crm_seed.json`, `catalog/products.json`, `catalog/promotions.json`, `catalog/inventory_timeline.json`,
  `policy/*.md`, `simulator/personas.json`, `simulator/customer_simulator_spec.md`, `eval/mock_tools.py`.
- Team: `data/persona_profiles.json` (tính cách, cách nói, câu mẫu của C), `data/huong-dan-agent.md` (KB nghiệp vụ của A).
- Không tự bịa giá, khuyến mãi, tồn kho, SKU, định danh kênh. Validate: `.venv/bin/python -m simulator.validate_facts`.

## 3. Code

Package `simulator` nằm trong `BTC-Data-Vong1-TEAMS/simulator/`, cạnh `personas.json` và spec của BTC; import vẫn là `simulator.*`.

| File | Vai trò |
|---|---|
| `config/` (root, dùng chung) | đọc `.env`, model, temperature, thứ tự provider |
| `BTC-Data-Vong1-TEAMS/simulator/llm/` | interface `LLMClient`, adapter OpenAI (Responses API) và DeepSeek (Chat Completions) |
| `BTC-Data-Vong1-TEAMS/simulator/context_loader.py` | đọc journey, CRM, persona, profile, KB của A, `mock_tools` |
| `BTC-Data-Vong1-TEAMS/simulator/role_facts.py` | validate facts, tách facts của C, Call Brief của A |
| `BTC-Data-Vong1-TEAMS/simulator/prompt_builder.py` | dựng prompt C và A mỗi lượt |
| `BTC-Data-Vong1-TEAMS/simulator/actors.py` | gọi LLM, parse JSON, retry 1 lần |
| `BTC-Data-Vong1-TEAMS/simulator/customer_state.py` | patience, tâm trạng, quy tắc kết thúc của BTC |
| `BTC-Data-Vong1-TEAMS/simulator/agent_tools.py` | chạy tool của A trên BTC `mock_tools` (gắn `on = call_date`, lọc field nội bộ) |
| `BTC-Data-Vong1-TEAMS/simulator/generation/conversation_loop.py` | vòng lặp 1 session, outcome, warning |
| `BTC-Data-Vong1-TEAMS/simulator/generation/batch_run.py` | chia chunk, chạy journey, xoay provider, ghi output (`sim-batch`) |
| `BTC-Data-Vong1-TEAMS/simulator/generation/sample_run.py` | chạy thử 1 session hoặc `--dry-run` xem prompt (`sim-sample`) |
| `BTC-Data-Vong1-TEAMS/simulator/generation/preflight.py` | kiểm tra data, key, ping provider (`sim-preflight`) |
| `BTC-Data-Vong1-TEAMS/simulator/tests/` | test bằng LLM giả, không cần key |

## 4. Setup

```bash
python3 -m venv .venv
.venv/bin/pip install -e . pytest      # tạo lệnh sim-sample / sim-batch / sim-preflight
.venv/bin/python -m pytest -q          # test
.venv/bin/sim-preflight                # kiểm tra data + key (chỉ in có/không, không in giá trị key)
.venv/bin/sim-preflight --ping         # gọi thử mỗi provider một request nhỏ
```

`.env` (gitignored, mẫu ở `.env.example`):

| Biến | Giá trị hiện dùng |
|---|---|
| `OPENAI_API_KEY`, `DEEPSEEK_API_KEY` | key của team, không dán vào chat, lộ thì rotate |
| `OPENAI_MODEL`, `DEEPSEEK_MODEL` | `gpt-5.4-mini`, `deepseek-v4-flash` |
| `OPENAI_TEMPERATURE`, `DEEPSEEK_TEMPERATURE` | `0.3` (khuyến nghị BTC, `customer_simulator_spec.md` dòng 3). Để trống = không gửi |
| `SIM_CUSTOMER_PROVIDER_SEQUENCE` / `SIM_AGENT_PROVIDER_SEQUENCE` | `openai,deepseek` / `deepseek,openai` |
| `SIM_JOURNEY_FILE` | `data/customer_journey_final.csv` |

Provider xoay theo thứ tự session trong CSV (`batch_run.provider_for_session`): chạy từng chunk hay cả lượt đều ra cùng
provider cho cùng session. Dòng GPT-6 / gpt-5.5+ không nhận `temperature`.

| Preflight báo | Cách sửa |
|---|---|
| `401` | key sai hoặc hết hạn |
| `402` | hết credit |
| model không tồn tại | sửa `*_MODEL` |
| không nhận temperature | để trống `*_TEMPERATURE=` |
| `429` | rate limit, chờ rồi chạy lại |

## 5. Chạy

```bash
bash scripts/run_pilot.sh [S001]               # ping + 1 session, ghi ra thư mục tạm
.venv/bin/sim-sample --session S002 --dry-run  # xem prompt C và A, không gọi API
.venv/bin/sim-batch --plan-only                # scan journey file, ghi index.json
.venv/bin/sim-batch --chunks S001-S020         # chạy 1 chunk
.venv/bin/sim-batch --journeys J001,J002 --out-dir /tmp/pilot   # thử vài journey ra chỗ khác
.venv/bin/sim-batch                            # chạy mọi chunk còn thiếu (chạy lại để resume)
```

Chunk gom journey theo thứ tự tới khi ≥ 20 session; journey không bị cắt, phần dư dồn vào chunk trước:

| Chunk | Session | Journey |
|---|---|---|
| `S001-S020` | 20 | J001–J010 |
| `S021-S040` | 20 | J011–J020 |
| `S041-S060` | 20 | J021–J030 |
| `S061-S081` | 21 | J031–J037 |
| `S082-S102` | 21 | J038–J044 |
| `S103-S120` | 18 | J045–J050 |

- Đơn vị chạy là journey: các session chạy theo `session_no`, session sau nhận memory của session trước. Journey chỉ được
  ghi khi chạy xong hết; lỗi thì vào `logs/errors.jsonl`.
- Chạy lại bỏ qua journey đã có trong `<chunk>.jsonl`. Muốn sinh lại một chunk: xóa `<chunk>.jsonl` và thư mục `<chunk>/`.
- Sửa prompt, KB hay `customer_goal` thì sinh lại các chunk liên quan để không trộn hai phiên bản.
- SDK `openai` tự retry 2 lần khi gặp 429/5xx.

## 6. Output (`BTC-Data-Vong1-TEAMS/data/dev/`)

```text
index.json            # kế hoạch chunk + trạng thái todo / partial / done, seed
S001-S020.jsonl       # 1 dòng = tóm tắt 1 session + đường dẫn file chi tiết
S001-S020/S001.json   # chi tiết 1 session
…                     # các chunk còn lại
logs/run_log.jsonl    # proof: provider/model + temperature từng vai, generated_at
logs/errors.jsonl     # journey lỗi (chỉ có khi có lỗi)
```

Dòng tóm tắt: `session_id, journey_id, session_no, session_count, customer_id, persona_id, channel, call_date,
target_sku, planned_outcome, outcome, outcome_source, ended_by, n_turns, n_warnings, file`.

File session: các cột của dòng tóm tắt + `region`, `channel_identity`, `audio_required`, `turns`, `warnings`,
`simulator_log`.

| Field | Ý nghĩa |
|---|---|
| `turns[]` | `{turn_id, speaker (C/A), text}`; A có `tool_calls[]` (tên, args có `on`, kết quả mock_tools đã lọc field nội bộ); C có `events` (báo hỏi lại, giá lệch, agent không trả lời) |
| `outcome` | `chot_don`, `hen_goi_lai`, `chuyen_may`, `doi_size`, `tu_choi`, `chua_mua`, `timeout`; cách tính ở `injection.md` mục 5 |
| `outcome_source` | `tool` / `customer` / `simulator` |
| `ended_by` | `customer` / `agent` / `timeout`, do loop xác định lúc chạy (field bắt buộc trong log BTC) |
| `planned_outcome` | `session_outcome` trong journey; khác `outcome` thì có warning |
| `simulator_log` | đúng field BTC yêu cầu (`customer_simulator_spec.md` mục 4): `scenario_id` = `journey_id`, `call` = `call_<session_no>`, `seed`, `patience_trace`, `outcome`, `n_turns`, `ended_by` |

Warning có thể gặp:

| Warning | Nghĩa |
|---|---|
| `outcome X != planned Y` | lệch kế hoạch, cần review |
| `S0xx-T0yy: amount … not found in facts/tool results` | A nói số tiền không có trong Call Brief, memory, KB hay tool result |
| `customer decided mua but no successful order.create` | khách muốn mua mà A không tạo đơn |
| `PB-03: customer asked to follow up later but no successful schedule.callback` | khách xin để sau mà A không hẹn lịch |
| `PB-09: order.create without address` | A tạo đơn thiếu địa chỉ |
| `… reply was not JSON` / `empty text` / `agent exceeded 3 tool rounds` | lỗi định dạng của LLM |

Gom `simulator_log` thành file riêng khi cần:
`jq -c '.simulator_log' BTC-Data-Vong1-TEAMS/data/dev/S*/S*.json > simulator_log.jsonl`

## 7. Checklist review mỗi chunk

- [ ] `outcome` khớp `planned_outcome`; lệch thì do `customer_goal`, KB của A hay data (vd hết hàng ngày chốt)
- [ ] warning rỗng hoặc chỉ là false positive đã hiểu
- [ ] giá, tồn kho, thông số A nói đều có tool call tương ứng
- [ ] C nói ngắn, đúng kênh và giọng vùng, không nhắc lại lời A, không bịa giá/SKU
- [ ] session sau tiếp nối đúng, A không hỏi mở lại điều đã có
- [ ] `ended_by`, `n_turns` hợp lý (không chạm 12 lượt khách)

## 8. Chưa có

- Nhãn chấm theo `schemas/scenario_format.md` (`success_if`, `must_not_ask`, `facts_established`…) cho từng session.
- Bản lời nói cho TTS và audio cho session `audio_required`.
- Soát thông số (vd cấp HEPA) và số tiền viết bằng chữ ("4 triệu 9"); hiện chỉ soát số tiền viết bằng chữ số.
- `seed` mới ghi vào log, chưa truyền xuống provider.
