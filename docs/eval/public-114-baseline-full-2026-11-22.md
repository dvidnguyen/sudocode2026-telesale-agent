# Báo cáo tham khảo: full vs baseline trên `public` 114 journey (2026-11-22)

> **Không phải số báo cáo held-out của M1.** `public` là tập đã dùng để sửa agent (1A/1B). Số dưới đây dùng để so
> sánh baseline – hệ thống và kiểm hồi quy, không dùng thay cho lượt `report_v1`.
> Lượt báo cáo chính thức: chờ 40 journey `report_v1` sinh xong (drafts J207–J246).

## Điều kiện

- Tập: `eval/testsets/public`, **114 journey**, 1143 lượt mỗi cấu hình.
- Trace: `eval/runs/2026-11-22-public-1b4/full.jsonl` và `baseline.jsonl`; bảng do `eval.runners.score` gọi
  `BTC-Data-Vong1-TEAMS/eval/reference_eval.py` (`report.md`, `report.json`).
- Agent `openai/gpt-4.1-mini`; observer `deepseek/deepseek-v4-flash`; bộ đo `4d7e568d`; RAG `sparse_colbert` qua MCP;
  `--parallel 6` (latency chỉ tham khảo); judge off.
- Cây làm việc có thay đổi chưa commit (đúng vai trò tập `fix`).
- Lưu ý code: lượt này chạy trước 3 bản sửa cuối (giờ hẹn ngoài giờ + `moved_from`, giá nói miệng, provenance
  callback). Code hiện tại khác bản đã đo ở các điểm đó.

## Bảng A.6

| Chỉ số | Baseline (không bộ nhớ) | Full (hệ thống) | Chênh / ngưỡng M1 |
|---|---:|---:|---|
| Repeat-Question Rate ★ | 19,9 % | **9,1 %** | giảm **54,3 %** (≥ 40 % ✅) |
| Context Carryover Rate | 0,0 % | **62,2 %** | +62,2 điểm |
| Task Success Rate | 72,8 % | **86,8 %** | ≥ 70 % ✅ |
| TSR riêng ca khó | 71,8 % | **89,7 %** | +17,9 điểm |
| Hallucination Rate giá & KM | 7,9 % | **1,3 %** | ≤ 5 % ✅ |
| Hallucination Rate mọi claim | 6,5 % | **4,4 %** | — |
| Vi phạm guardrail | 0 | **0** | = 0 ✅ |
| Số lượt TB / cuộc | 4,63 | 4,68 | — |
| Calls-to-Close | 1,95 | 1,94 | — |
| TTFT p50 / p95 | 147 / 2828 ms | 143 / **2395 ms** | p95 ≤ 3000 ✅ |
| Total p50 / p95 | 3286 / 8471 ms | 3131 / **8123 ms** | p95 ≤ 8000 ❌ (lệch 1,5 %) |
| Call Brief p50 / p95 | 8 / 152 ms | 35 / **1327 ms** | p95 ≤ 5000 ✅ |

`comparison`: `meets_rqr_threshold_40pct=true`, `meets_tsr_70pct=true`, `meets_hr_price_5pct=true`.

## Đọc kết quả

- Bộ nhớ dài hạn tạo khác biệt lớn nhất ở CCR (0 → 62,2 %) và TSR khó (48,7 → 89,7 %); RQR giảm hơn một nửa.
- HR giá & KM còn 1,3 % (2 claim / 150 claim được chấm) sau khi guard `price` tính cả số nói miệng và bộ đo bỏ
  claim sai sản phẩm.
- Guardrail 0; Total p95 vượt ngưỡng 8 s 0,12 s, chủ yếu ở các lượt nhiều tool.
- Baseline TSR 72,8 % (1143 lượt); lần chấm đầu dùng baseline còn đang ghi (713 lượt) nên số cũ 48,2 % là sai và đã được thay bằng lần chấm lại này.

## Chi phí

Từ `full.jsonl`: trung bình **0,01322 USD/cuộc**, p50 0,01302, p95 0,02103; **13,22 USD / 1.000 cuộc**
(`eval/runs/2026-11-22-public-1b4/cost.md`). Không tính Jev, RAG/ASR local.

## Lệnh tái lập

```bash
python -m eval.runners.score --scenarios eval/testsets/public \
  --full eval/runs/2026-11-22-public-1b4/full.jsonl \
  --baseline eval/runs/2026-11-22-public-1b4/baseline.jsonl \
  --out /tmp/report.json --md /tmp/report.md
python -m eval.runners.cost eval/runs/2026-11-22-public-1b4/full.jsonl \
  --price-in 0.40 --price-out 1.60 --price-cached 0.10 \
  --role-price observer=0.15,0.60,0.003
```

## Độ phủ của HR (không chỉ 1,3 %)

BTC chỉ chấm một claim khi tên field có trong `ground_truth_facts` của call, và mỗi field chỉ có **một** giá trị
đúng. Vì vậy HR cao/thấp phải đọc kèm độ phủ:

| | Full | Baseline |
|---|---:|---:|
| Tổng claim observer sinh | 544 | 521 |
| Claim được BTC chấm | 383 (70,4 %) | 368 (70,6 %) |
| Claim có hậu tố SKU (không chấm) | 99 | 94 |
| Claim còn lại không có field trong ground truth | 62 | 59 |
| Claim sai theo BTC | 17 | 24 |

**Đối chiếu với chính kết quả pricing đã ghi trong trace** (không phải audit độc lập: lấy tool làm chuẩn, chỉ kiểm
claim khớp được SKU, không phát hiện được việc chọn nhầm SKU):

- Full: 175 claim kiểm được, **175 khớp**, 0 lệch; 18 claim không đủ căn cứ (nhiều SKU, không rõ món).
- Baseline: 150 claim kiểm được, **150 khớp**, 0 lệch; 16 không đủ căn cứ.

2 claim `price_vnd` bị BTC gọi là sai (HR giá 1,3 %): J158 call_2 đã xác định là **chọn nhầm sản phẩm** (khách hỏi 4
món, agent báo AirPure Y 5,2M thay vì AirPure Pro 7,69M). J144 **chưa xác định nguyên nhân** — không được gộp vào
kết luận "toàn bộ là chọn nhầm sản phẩm". Các món phụ (nồi chiên, quạt) được gắn `price_vnd:<SKU>` và không bị chấm.
18 claim giá không kiểm được (nhiều SKU / không rõ món) vẫn nằm ngoài cả hai cách đếm.

**Giới hạn phải ghi trong báo cáo:** 29,6 % claim không được BTC chấm (phần lớn do suffix), nên HR 1,3 % **không**
chứng minh “không bịa giá cho mọi sản phẩm đã nhắc”. Bảng độ phủ + audit theo SKU ở trên là phần bổ sung bắt buộc;
không thay đổi HR chính thức của BTC.

## Đối chiếu yêu cầu đo của BTC

- Latency: `eval/huong-dan-do-latency.md` — đo ở ranh giới harness, bỏ 3 lượt warm-up, ≥ 100 lượt. Đúng; bảng có
  cả p95 mọi lượt và p95 sau warm-up. Lượt `public` dùng `--parallel 6` nên latency chỉ tham khảo; lượt report sẽ
  `--parallel 1`.
- Baseline và hệ thống cùng model / API / máy: đúng (`gpt-4.1-mini`, cùng máy).
- `DIEU-CHINH-DE.md` §8: M1 yêu cầu ASR local trên audio BTC + ≥ 20 file team — **chưa làm**, nằm ngoài scope đợt
  này. Vì vậy đây là so sánh **text-only**, không phải bản đánh giá M1 đầy đủ.
- §10: tool mock là `eval/mock_tools.py`, harness bọc qua MCP, cùng logic; chưa chạy `validate_scenarios.py` của BTC
  trên toàn bộ tập.
- Chấm tay 20 lượt `claims/questions` theo README BTC: **chưa làm**; cần làm trước khi nộp.
