# Output của simulator C-A

`telesale_sim.generation.batch_run` sinh hội thoại theo từng journey trong `customer_journey_final.csv`
và ghi vào `outputs/runs/<run_id>/`:

```text
outputs/runs/<run_id>/
├── transcripts.jsonl     # 1 dòng = 1 session (hội thoại đầy đủ + tool calls + outcome)
├── simulator_log.jsonl   # 1 dòng = 1 session, đúng log bắt buộc của BTC (customer_simulator_spec.md mục 4)
├── errors.jsonl          # journey bị lỗi (exception), chỉ có khi có lỗi
└── manifest.json         # thông tin run: provider/model, seed, số journey xong/bỏ qua/lỗi
```

Đơn vị chạy là **journey**: các session chạy theo `session_no`, session sau nhận memory của session trước.
Một journey chỉ được ghi khi chạy xong hết. Chạy lại cùng `--run-id` sẽ bỏ qua journey đã có trong
`transcripts.jsonl`, nên journey lỗi được chạy lại mà không sinh trùng.

## `transcripts.jsonl`

```json
{
  "run_id": "run-20261019-104500",
  "session_id": "S002", "journey_id": "J001", "session_no": 2, "session_count": 2,
  "customer_id": "C001", "persona_id": "khach_da_kenh_fb_hotline", "region": "bac",
  "channel": "hotline", "channel_identity": "0984726714", "call_date": "2026-10-17",
  "target_sku": "SKU-AP-X", "audio_required": true,
  "planned_outcome": "chot_don",
  "outcome": "chot_don", "outcome_source": "tool", "ended_by": "customer", "n_turns": 3,
  "providers": {"customer": "openai/gpt-5", "agent": "gemini/gemini-3.8-flash"},
  "turns": [
    {"turn_id": "S002-T001", "speaker": "C", "text": "Alo em, ...", "events": {}},
    {"turn_id": "S002-T002", "speaker": "A", "text": "Dạ máy giá 4.890.000đ ạ.",
     "tool_calls": [{"name": "pricing.get_quote", "args": {"sku": "SKU-AP-X", "on": "2026-10-17"},
                     "result": {"final_price_vnd": 4890000, "applied_promos": ["..."]}}]},
    {"turn_id": "S002-T003", "speaker": "C", "text": "Ok em, vậy nhé.", "events": {}}
  ],
  "warnings": []
}
```

| Field | Ý nghĩa |
|---|---|
| `turns[].speaker` | `C` khách, `A` agent. Luôn bắt đầu bằng `C`. |
| `turns[].tool_calls` | (chỉ A) tool A đã gọi trước khi nói câu đó: tên + args (có `on` = `call_date`) + kết quả từ BTC `mock_tools`. Field nội bộ (`_internal_price_floor_vnd`) đã bị lọc. |
| `turns[].events` | (chỉ C) sự kiện LLM khách báo: `reasked_slots`, `price_conflict`, `agent_unresponsive`. Code dùng để trừ kiên nhẫn. |
| `outcome` | `chot_don`, `hen_goi_lai`, `chuyen_may`, `doi_size`, `tu_choi`, `chua_mua`, `timeout`. |
| `outcome_source` | `tool` (có `order.create` / `schedule.callback` / `handoff.transfer` / `order.update` thành công), `customer` (khách tự tuyên bố khi kết thúc), `simulator` (hết kiên nhẫn / quá 12 lượt khách / không ai tuyên bố outcome → `chua_mua`). |
| `planned_outcome` | `session_outcome` trong journey. Khác `outcome` thì có warning để review. |
| `warnings` | `outcome X != planned Y`; số tiền A nói không có trong facts/tool result (soát bịa giá); reply không phải JSON; text rỗng. |

## `simulator_log.jsonl`

Đúng field BTC yêu cầu; `scenario_id` = `journey_id`, `call` = `call_<session_no>`:

```json
{"scenario_id": "J001", "call": "call_2", "persona_id": "khach_da_kenh_fb_hotline", "seed": 0,
 "patience_trace": [3, 3, 3], "outcome": "chot_don", "n_turns": 3, "ended_by": "customer"}
```

## Memory giữa các session

| Vai | Thấy gì của session trước |
|---|---|
| C | lời thoại (`turns`) — khách nhớ những gì đã nghe/nói |
| A | lời thoại + `tool_facts` (giá đã báo, đơn, lịch gọi lại…) |

## Chưa có (bước sau)

- Chuyển `transcripts.jsonl` → scenario theo `schemas/scenario_format.md` (`facts_established`, `must_not_ask`, `success_if`…).
- Bản lời nói cho TTS (`spoken_text`, số viết bằng chữ) và audio cho session `audio_required`.
- Soát bịa giá dạng chữ ("4 triệu 9"): bộ lọc hiện chỉ bắt số viết bằng chữ số.
- `seed` mới được ghi vào log; OpenAI/Gemini adapter chưa truyền seed cho model.

## Lệnh

```bash
# thử 2 journey
PYTHONPATH=src python3 -m telesale_sim.generation.batch_run --run-id try-01 --limit 2
# chạy hết 50 journey / 120 session
PYTHONPATH=src python3 -m telesale_sim.generation.batch_run --run-id m1-full
# chạy lại journey cụ thể
PYTHONPATH=src python3 -m telesale_sim.generation.batch_run --run-id m1-full --journeys J012,J013
```
