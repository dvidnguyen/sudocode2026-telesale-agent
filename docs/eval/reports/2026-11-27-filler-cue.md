# Luật chèn câu đệm (`tool_cue`), đo lại 2026-11-27

Đếm số lượt khách mà luật chèn câu đệm ngay, trên log dev 2026-11-15 (`eval/runs/2026-11-15-dev-judge-shadow/full.jsonl`). Chỉ chạy regex, không gọi model (không có observer).

| | Lượt có gọi tool được chèn | Lượt không gọi tool vẫn bị chèn |
|---|---|---|
| Trước | 165 / 183 | 33 / 114 |
| Sau | 151 / 183 | 30 / 114 |

"Sau": "gọi / nhắn lại" không kèm giờ không còn khớp (chưa có giờ thì không đặt lịch), giờ đứng một mình không còn khớp, khách đang thắc mắc / đính chính ("ủa", "đâu có", "sai rồi"…) không chèn. Lượt không chèn ngay vẫn có câu đệm khi model gọi tool, chậm hơn một chút. Độ chính xác từng mẫu regex chưa đo lại.

```bash
PYTHONPATH=. .venv/bin/python -c 'import json; from core.agent.prompts import tool_cue; rows=[json.loads(l) for l in open("eval/runs/2026-11-15-dev-judge-shadow/full.jsonl")]; rows=[r for r in rows if r.get("customer_text","").strip()]; [print(k, sum(tool_cue(r["customer_text"]) for r in g), "/", len(g)) for k,g in (("tool",[r for r in rows if r.get("tool_calls")]),("no-tool",[r for r in rows if not r.get("tool_calls")]))]'
```

## Chặn đặt lịch khi chưa có giờ (`missing_time`)

Chiếu lại cùng log: 46 lượt có gọi `schedule__callback`; luật mới (cửa sổ 3 lượt khách) từ chối 12 lượt vì lúc đó không có giờ / buổi trong cửa sổ. Đây là chiếu regex trên log cũ, chưa chạy lại eval với model. Với bản chưa có cửa sổ (11 lượt bị từ chối), cả 11 cuộc đều còn lượt sau có giờ hoặc lượt chốt cuộc.

Cần xem khi chạy eval: J038 call_2 (`expected_outcome` = `hen_goi_lai`, khách nói "khi nào cần chị gọi lại") theo playbook 2026-11-27.1 không còn đặt lịch, nên outcome có thể lệch.
