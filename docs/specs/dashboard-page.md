# Spec: trang Dashboard

Trạng thái: scope chốt trong chat ngày 2026-11-18. Làm cả 2 tab. Tab Vận hành gồm số cuộc + kênh + kết quả, handoff + ticket lỗi, p50/p95 + chi phí. Số live lưu vào Postgres.

## Mục tiêu

- Đề C.6 M2 yêu cầu "dashboard hiển thị các chỉ số ở C.4" → **tab Chất lượng (C.4)**: đọc số từ eval runs và so với baseline.
- Thêm **tab Vận hành**: các cuộc gọi chạy qua web UI (gateway). Số live không mất khi restart `harness-api`.

UI chỉ đọc. Dashboard không chạy eval và không có logic AI.

## Tab Vận hành

### Nguồn dữ liệu

Nguồn duy nhất là 2 bảng do gateway ghi, nằm cùng Postgres với memory. **Không** đếm từ `episodes`: `consolidate` chỉ ghi khách quen trong CRM khi memory bật, nên khách mới, máy dùng chung và cuộc chưa kết thúc sẽ bị thiếu.

```sql
ops_calls (session_id TEXT PK, channel TEXT, customer_id TEXT NULL, customer_status TEXT NULL, has_brief BOOL,
           model TEXT NULL, started_at TIMESTAMPTZ, ended_at TIMESTAMPTZ NULL, n_turns INT,
           outcome TEXT NULL,          -- kết quả end_call; nếu không có thì lấy từ tool (CallAgent.tool_outcome)
           handoff BOOL, handoff_reason TEXT NULL,  -- enum escalation_reason của BTC, giá trị lạ → khac
           usage JSONB,                -- core.observability.usage theo vai trò, cộng dồn đến lượt mới nhất
           cost_usd NUMERIC NULL,      -- NULL khi có vai trò đã chạy mà chưa có giá
           updated_at TIMESTAMPTZ)
ops_turns (session_id TEXT, turn INT, at TIMESTAMPTZ, ttft_ms INT NULL, total_ms INT, route TEXT NULL,
           ttft_content_ms INT NULL, tools TEXT[], fallback TEXT NULL, guard_actions TEXT[], guard_kinds TEXT[], PRIMARY KEY (session_id, turn))
```

Chỉ lưu số đo. Không lưu SĐT, không lưu câu nói của khách hay của agent. Một lần ghi bị lỗi thì chỉ log warning, không làm hỏng cuộc gọi.

### Khi nào gateway ghi

- `POST /calls`: tạo dòng trong `ops_calls`.
- Mỗi lượt: thêm một dòng `ops_turns`. Cập nhật `n_turns`, `outcome` / handoff lấy từ tool, `usage` = `CallAgent.usage(session_id)` cộng dồn.
  - Token observer của lượt này chạy sau khi đã trả lời nên được cộng vào lượt sau.
  - Lần ghi lúc kết thúc cuộc sẽ có đủ.
- `POST /calls/{id}/end`: ghi `ended_at`, `outcome`, `usage` cuối cùng (gồm observer và extractor), `cost_usd`. Sau đó `CallAgent.forget_usage(session_id)` để bộ đếm trong RAM không phình theo thời gian.

### Giá

- Mỗi vai trò (agent, decider, observer, extractor) dùng giá của đúng model mà runtime gán cho nó trong danh mục Models, lấy **lúc ghi**.
- Token cache tính bằng giá vào, vì danh mục chưa có cột giá cache. Như vậy là ước tính cao hơn thực tế, không bịa giảm giá.
- Giá chi phí theo từng lượt ở trang Hội thoại và ô "chi phí / cuộc" ở trang Models dùng chung cách tính này.

### Hiển thị (`GET /dashboard/ops?days=7|30`)

| Khối | Nội dung |
|---|---|
| 4 ô số | Số cuộc · tỷ lệ chốt đơn · số handoff · chi phí TB / cuộc |
| Cuộc theo ngày | Cột chồng theo kênh (hotline / chat_fanpage / zalo_oa / other) |
| Kết quả | chot_don / hen_goi_lai / tu_choi / chuyen_may / khac / đang mở |
| Độ trễ | TTFT câu đầu (gồm câu chờ), TTFT câu trả lời đầu, tổng thời gian: p50 / p95 (cùng quy tắc p95 với `reference_eval.py`) |
| Chi phí | Chia theo vai trò, TB / cuộc, p95 / cuộc, số cuộc thiếu giá |
| Handoff | Danh sách cuộc chuyển cho người thật: giờ, kênh, lý do → link sang `/conversations?session=` |
| Ticket lỗi | Mỗi nguồn một số, **không cộng gộp**: lượt dùng câu trả lời cố định (fallback), guard cắt / sinh lại / gắn cờ, hàng đợi C.5 (`logs/c5_issues.jsonl` theo trạng thái), lỗ hổng kiến thức (`knowledge/gaps.sqlite`: đã đề xuất / đã duyệt) |

## Tab Chất lượng (C.4)

### Danh sách run (`GET /dashboard/eval/runs`)

- Các thư mục `eval/runs/*` có `report.json`.
- Mỗi run hiển thị: `n_scenarios`, ngày, mô tả lấy từ `README.txt` (nếu có).
- Mặc định chọn run mới nhất có nhiều kịch bản nhất, để không ai đem pilot 1 journey so với dev 91.

### Một run (`GET /dashboard/eval/runs/{name}`), so với baseline

| Chỉ số | Nguồn | Ghi chú |
|---|---|---|
| RQR, ngưỡng giảm ≥ 40% | `report.json` | |
| TSR ≥ 70%, TSR ca khó | `report.json` | |
| HR giá & KM ≤ 5%, HR mọi claim | `report.json` | |
| CCR | `report.json` | |
| Calls-to-Close | `report.json` | Kèm `n_closed / n_scenarios` |
| Vi phạm guardrail | `report.json` | |
| TTFT / tổng / Call Brief, p50 / p95 | `report.json` | |
| Chi phí / cuộc | `eval.runners.cost` trên `full.jsonl` | Trace cũ chỉ có token agent nên ghi "cận dưới" |
| Recall@k của RAG | `eval/reports/rag_eval_<variant>_ver_report.json` | |
| Tool-Call Accuracy | `report.json` → `team_metrics.system.value` (`eval/runners/tool_accuracy.py`, ghi bởi `score.py`) | Run chấm trước 2026-11-24 không có trường này → hiện "chưa có" |

## Gateway

File `gateway/dashboard_routes.py`, quyền giống `/calls` (`optional_user`).

| Method | Path | Trả về |
|---|---|---|
| GET | `/dashboard/ops?days=` | Các khối của tab Vận hành |
| GET | `/dashboard/eval/runs` | `[{name, n_scenarios, date, note, has_baseline}]` |
| GET | `/dashboard/eval/runs/{name}` | Chỉ số system / baseline / ngưỡng, chi phí, recall@k |

`name` chỉ nhận `[A-Za-z0-9._-]` để không đọc được file ngoài `eval/runs`.

## UI

- `app/(app)/dashboard/page.tsx` và `components/dashboard/`.
- Mục nav "Dashboard" là mục đầu tiên trong nhóm Vận hành.
- Biểu đồ vẽ bằng SVG / CSS, không thêm thư viện chart.
- Kiểu dữ liệu đặt ở `lib/dashboard.ts`, tách khỏi `lib/types.ts` để không đụng nhánh `feat/bonus-assist` khi merge.

## Giới hạn đã biết (2026-11-18)

- **TTFT có 2 dòng.** Dòng "Câu đầu (gồm câu chờ)" gần 0 ms vì câu chờ của harness được nói ngay. Dòng "Câu trả lời đầu" (`ttft_content_ms`) mới là độ trễ của câu trả lời thật. Các lượt ghi trước 2026-11-18 chưa có cột này.
- **Đổi runtime giữa cuộc** (`PUT /runtime`): cuộc đang mở chuyển sang `CallAgent` mới. Bộ đếm token của agent cũ bị bỏ, nên chi phí của cuộc đó bị thiếu.
- **Model chưa có giá** trong danh mục thì `cost_usd = NULL`, dashboard hiện "–" và ghi số cuộc thiếu giá. Ví dụ hiện tại: `gpt-5.4-mini` chưa có giá. Nhập giá ở trang Models.
- Ở bề rộng 390 px, header chung của app (nút avatar) tràn 16 px trên mọi trang. Lỗi có từ trước, không thuộc dashboard.
