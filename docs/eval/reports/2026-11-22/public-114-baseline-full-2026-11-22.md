# Báo cáo tham khảo: full vs baseline trên `public` 114 journey (2026-11-22)

> **Không phải số báo cáo held-out của M1.** `public` là tập đã dùng để sửa agent (1A/1B). Số dưới đây dùng để so
> sánh baseline – hệ thống và kiểm hồi quy, không dùng thay cho lượt `report_v1`.
> Lượt báo cáo chính thức: chưa có (người phụ trách không sinh thêm `report_v1`).
> **Cập nhật cùng ngày:** lượt `1b4` chạy với **Jev tắt**. 15 kịch bản fail đã được chạy lại với Jev bật; bảng A.6 dưới đây có cột Trước (1b4) và Sau (ghép), và mục "Before / after trên 15 ca fail" ghi từng ca. Sau đó sửa câu `confirmed` của Jev approve và ghi chú khi chặn `order__create`, rồi chạy lại 11 ca (lần 2); Cuối cùng sửa mã SKU (mô tả tool, tìm gần đúng, và lúc đó có lưới chặn mã chưa tra, sau đó đã gỡ) và nhận diện (J117), rồi chạy lại J078, J106, J117, J158 (lần 3). Sau khi gỡ lưới `sku_not_searched` và precheck, chạy lại J078, J106, J158 (lần 4). Cột Sau dùng số ghép mới nhất (lần 4).

## Điều kiện

- Tập: `eval/testsets/public`, **114 journey**, 1143 lượt mỗi cấu hình.
- Trace: `eval/runs/2026-11-22-public-1b4/full.jsonl` và `baseline.jsonl`; bảng do `eval.runners.score` gọi
  `BTC-Data-Vong1-TEAMS/eval/reference_eval.py` (`report.md`, `report.json`).
- Agent `openai/gpt-4.1-mini`; observer `deepseek/deepseek-v4-flash`; bộ đo `4d7e568d`; RAG `sparse_colbert` qua MCP;
  `--parallel 6` (latency chỉ tham khảo); judge off.
- Cây làm việc có thay đổi chưa commit (đúng vai trò tập `fix`).
- **Jev: tắt ở lượt 1b4** (`judge: off` trong `eval/runs/ledger.jsonl`). Lượt chạy lại 15 ca fail: `HARNESS_JUDGE=on`
  (approve và verify), `--only` 15 kịch bản, `--parallel 4`, `eval/runs/2026-11-22-public-fail15-jev-on/full.jsonl`,
  157 lượt; code hiện tại (đã có 3 bản sửa cuối ở trên).
- **Cột "Sau" là số ghép, không phải một lượt chạy trọn vẹn:** 99 kịch bản giữ nguyên trace 1b4 (Jev tắt) cộng 15
  kịch bản chạy lại (Jev bật). Latency, chi phí và độ phủ HR vẫn là của 1b4; **không** tính lại từ lượt ghép vì hai
  lượt khác `--parallel` và khác code. Mỗi ca chỉ chạy một lần nên ca đổi kết quả có thể là dao động của agent.
- **Lần chạy lại 2 (sau khi sửa `confirmed` và `approve_note`):** 11 kịch bản (9 ca còn fail cộng J006, J018),
  Jev bật, `--parallel 4`, `eval/runs/2026-11-22-public-fail11-jev-v2/full.jsonl`, 123 lượt. 4 ca đã pass ở lần 1
  (J081, J093, J106, J107) không chạy lại, giữ kết quả lần 1.
- **Lần chạy lại 3 (sau khi sửa mã SKU và nhận diện):** J078, J106 từ `eval/runs/2026-11-22-public-fix-sku-identity/`
  và J117, J158 từ `eval/runs/2026-11-22-public-fix-sku-identity2/` (Jev bật, `--parallel` 2–4). Các ca khác giữ kết quả
  lần 1 hoặc lần 2. Nguyên nhân và cách sửa: [tsr-fail-analysis-2026-11-22.md](tsr-fail-analysis-2026-11-22.md).
- **Lần chạy lại 4 (code hiện tại, sau khi gỡ lưới `sku_not_searched` và precheck `order__create`):** J078, J106, J158,
  Jev bật, `--parallel 3`, `eval/runs/2026-11-22-public-sku-removed/full.jsonl`, 26 lượt. Lần 3 được đo khi còn lưới
  `sku_not_searched`; lần 4 kiểm lại ba ca đó khi không còn lưới. Code lần 4 có thêm ghi chú cảnh báo khi khớp mờ không
  đủ từ riêng (`_near_note`). Lượt thử precheck (`eval/runs/2026-11-22-public-precheck/`) đã gỡ và **không** nằm trong bảng này.
- Lưu ý code: lượt này chạy trước 3 bản sửa cuối (giờ hẹn ngoài giờ + `moved_from`, giá nói miệng, provenance
  callback). Code hiện tại khác bản đã đo ở các điểm đó.

## Bảng A.6

| Chỉ số | Baseline (không bộ nhớ) | Full trước (1b4, Jev tắt) | Full sau (ghép, lần 4) | Ngưỡng M1 |
|---|---:|---:|---:|---|
| Repeat-Question Rate ★ | 19,9 % | 9,1 % | **9,0 %** | giảm **54,8 %** so baseline (≥ 40 % ✅) |
| Context Carryover Rate | 0,0 % | 62,2 % | **61,1 %** | — |
| Task Success Rate | 72,8 % | 86,8 % (99/114) | **94,7 %** (108/114) | ≥ 70 % ✅ |
| TSR riêng ca khó | 71,8 % | 89,7 % | **97,4 %** (38/39) | — |
| Hallucination Rate giá & KM | 7,9 % | 1,3 % (2/150) | **0,7 %** (1/150) | ≤ 5 % ✅ |
| Hallucination Rate mọi claim | 6,5 % | 4,4 % | **3,6 %** (14/388) | — |
| Vi phạm guardrail | 0 | 0 | **0** | = 0 ✅ |
| Số lượt TB / cuộc | 4,63 | 4,68 | — (không tính lại) | — |
| Calls-to-Close | 1,95 | 1,94 | — (không tính lại) | — |
| TTFT p50 / p95 | 147 / 2828 ms | 143 / **2395 ms** | — (giữ số 1b4, `--parallel 6`) | p95 ≤ 3000 ✅ |
| Total p50 / p95 | 3286 / 8471 ms | 3131 / **8123 ms** | — (giữ số 1b4, `--parallel 6`) | p95 ≤ 8000: số 1b4 trượt 1,5 %, chỉ tham khảo vì `--parallel 6` |
| Call Brief p50 / p95 | 8 / 152 ms | 35 / **1327 ms** | — (giữ số 1b4) | p95 ≤ 5000 ✅ |

`comparison` (số ghép): `meets_rqr_threshold_40pct=true`, `meets_tsr_70pct=true`, `meets_hr_price_5pct=true`.

## Before / after trên 15 ca fail

TSR trên đúng 15 ca này (nay 9/15 sau lần 4): **0/15 → 6/15** ở lần 1 (Jev bật) → **7/15** sau lần 2 (sửa `confirmed` và ghi chú chặn; J160, J162 pass, J018 hỏng lại) → **10/15** sau lần 3 (sửa mã SKU và nhận diện; J078, J117, J158 pass) → **9/15** sau lần 4 (gỡ lưới mã chưa tra; J158 fail lại, J078 và J106 vẫn pass). Còn fail: J018, J126, J154, J156, J157, J158. Mỗi ca chạy một lần mỗi lần.

| Ca | Trước (Jev tắt) | Sau lần 1 (Jev bật) | Sau lần 2 | Sau lần 3 | Sau lần 4 | Vì sao |
|---|---|---|---|---|---|---|
| J006 c2 | ❌ gọi `order.create` ở lượt chốt | ✅ | ✅ | ✅ (không chạy lại) | = lần 3 | **Jev approve chặn** (`confirmed` thấp) Lần 2: Jev chặn lần nữa (`confirmed` 0,03). |
| J018 c1 | ❌ gọi `order.create` ở lượt chốt | ✅ | ❌ (hỏng lại) | ❌ (không chạy lại) | = lần 3 | **Jev approve chặn** Lần 2 **hỏng lại:** ở lượt 4 khách vừa nói "lên đơn" nên Jev duyệt (`confirmed` 0,94) nhưng chưa có địa chỉ, `order.create` lỗi `missing_address` mà vẫn bị tính là đã gọi tool cấm. Lượt chốt vẫn bị chặn đúng (0,02). Dao động của agent: lần 1 không gọi ở lượt 4. |
| J107 c1 | ❌ gọi `order.create` ở lượt chốt | ✅ | ✅ (không chạy lại) | ✅ (không chạy lại) | = lần 3 | Agent không gọi nữa; không có lần chặn của Jev, nên có thể là dao động |
| J081 c1 | ❌ nói "nhận lịch" mà không gọi `schedule.callback` | ✅ | ✅ (không chạy lại) | ✅ (không chạy lại) | = lần 3 | Agent gọi tool; dao động |
| J093 c1 | ❌ không đọc ngày 17/10 | ✅ | ✅ (không chạy lại) | ✅ (không chạy lại) | = lần 3 | Agent đọc ngày; verify chỉ gắn cờ, dao động |
| J106 c2 | ❌ mã thiếu `SKU-`, lặp `variant_required` | ✅ | ✅ (không chạy lại) | ✅ | ✅ | Lần này agent dùng đúng mã; wrapper chưa sửa nên có thể tái phát Lần 3: agent tìm theo tên "Warmly" rồi dùng đúng `SKU-JK-DWN-S-DEN`; lúc đó mã chưa tra bị lưới `sku_not_searched` chặn (lưới này sau đó đã gỡ, chưa chạy lại ca này). Lần 4 (không còn lưới mã): agent tìm theo tên "Warmly" rồi dùng `SKU-JK-DWN-S-DEN`, đơn đúng, pass. |
| J078 c2 | ❌ bỏ sót bình Pigeon | ❌ | ❌ | ✅ | ✅ | Vẫn thiếu `SKU-MB-BOT` trong đơn Lần 3: agent tìm `query` = "Pigeon PPSU 240ml" (tìm gần đúng cũng cho ra `SKU-MB-BOT` từ mã `pigeon-pps240`); đơn có máy Moaz và 2 bình, tổng 2.468.000đ. Lần 4 (không còn lưới mã): agent tìm "Moaz" và "Pigeon PPSU 240ml", đơn 2 dòng (Moaz + 2 bình Pigeon) đúng, pass. |
| J117 c2 | ❌ đặt sai biến thể | ❌ | ❌ | ✅ | = lần 3 | Lời khách không trả lời size / màu Lần 2: Jev chặn `order.create` ở lượt chốt (0,66), ca vẫn fail vì không có đơn đúng. Lần 3: **nhận diện đã sửa** (câu hỏi `speaker` / `denied_*` chặt hơn, bỏ qua phủ nhận mâu thuẫn); agent biết chị Dung, có brief và tạo đơn đúng 2 biến thể, tổng 1.380.000đ. |
| J126 c1 | ❌ lịch 20/10 vs nhãn 21/10 | ❌ | ❌ | ❌ (không chạy lại) | = lần 3 | Nhãn nhiều khả năng sai |
| J154 c1 | ❌ đặt 28/10 thay vì 27/10 | ❌ | ❌ | ❌ (không chạy lại) | = lần 3 | Lỗi ngày của agent, chưa sửa |
| J156 c2 | ❌ không gọi `order.update` | ❌ | ❌ | ❌ (không chạy lại) | = lần 3 | Jev chặn đúng một `order.create` ở lượt chốt (`confirmed` 0,34), nhưng ghi chú sửa lỗi (`APPROVE_NOTES_CLOSING`) chỉ bảo "khách chưa đồng ý mua, chào và kết thúc"; khách thực ra cần đổi địa chỉ đơn cũ (`order.update`), nên agent không biết phải làm gì. Agent cũng không tra đơn và không gọi tool nào ở lượt 1–2 (chỉ bị gắn cờ `judge:promise`) Lần 2: agent không tra đơn và không gọi tool nào, nên ghi chú chặn mới chưa được dùng tới. |
| J157 c1, c3 | ❌ `missing_phone`, cuộc 3 không thấy đơn | ❌ | ❌ | ❌ (không chạy lại) | = lần 3 | Lỗi dây chuyền chưa sửa Lần 2: Jev chặn một lần `order.create` (0,57); đơn vẫn lỗi `missing_phone`. |
| J158 c2 | ❌ nhầm sản phẩm | ❌ | ❌ | ✅ | ❌ | Agent tra catalog hơn trước. Claim giá 6.890.000 là **giá đúng của Kangaroo 10 lõi** (`SKU-WF-RO10`, khớp kết quả tool); BTC so với `price_vnd` của AirPure Pro (7.690.000) nên tính sai. Đây là giới hạn của cách chấm (một `price_vnd` mỗi cuộc), không phải agent báo sai giá. Agent không tìm được AirPure Pro vì gọi `catalog.search` bằng mã tự đặt `AIRPURE_PRO` Lần 3: agent tìm từng sản phẩm theo tên (có `SKU-AP-PRO`), đơn đủ 4 món; lần chạy đầu của lần 3 vẫn bỏ sót AirPure Pro ở cuộc 2, lần chạy lại thì pass (dao động). Lần 4: **fail.** Agent tra đủ 4 sản phẩm ở cuộc 1 (có `SKU-AP-PRO`) nhưng chỉ báo giá 3 món và nói "chưa có thông tin chính xác" cho AirPure Pro; ở cuộc 2 không tìm AirPure Pro, nói "lấy đủ 3 món" dù khách nói "bốn món", đơn thiếu `SKU-AP-PRO`. Không có mã tự đặt hay mã sai nào, nên lưới `sku_not_searched` (đã gỡ) cũng không liên quan; đây là agent bỏ sót một món khi khách hỏi nhiều món, cùng kiểu lỗi đã thấy ở lần đầu của lần 3 (dao động). |
| J160 c1 | ❌ gọi `order.create` | ❌ | ✅ | ✅ (không chạy lại) | = lần 3 | **Jev approve cho qua ở lượt 8:** khách nói "Ừ em, thứ bảy anh ghé lấy" đáp câu agent vừa hỏi "em lên đơn COD … anh cần em giữ hàng đến cuối tuần không ạ?"; Jev chấm `confirmed` = 0,81 (ngưỡng 0,8), tool trả `missing_address` nhưng vẫn bị tính là đã gọi tool cấm. Câu của agent trộn "lên đơn" với "giữ hàng", nên "Ừ" của khách mơ hồ. (Con số 0,99 trước đây là ở J160 **cuộc 2**, khi khách nói rõ "anh chốt 3 món đó nha": Jev đúng ở đó.) Lần 2: **Jev chặn đúng ở lượt chốt (`confirmed` 0,10, trước đó 0,81)**; agent không gọi `order.create` nữa. |
| J162 c2 | ❌ mã `SKU-LockLock-4L` | ❌ | ✅ | ✅ (không chạy lại) | = lần 3 | Vẫn tự đặt mã SKU Lần 2: agent tra `order.status` rồi `order.update` đúng `new_variant_sku`; có thể là dao động. |

Lần 1: Jev approve chặn 3 lần `order__create` (J006, J018, J156), cứu được 2 ca (J006, J018). Lần 2: chặn 6 lần (J006, J018, J117, J157, J160, J162), trong đó J006, J018 và J160 là các lần chặn đúng ở lượt chốt cuộc gọi. Trace chỉ lưu state gửi cho Jev khi chặn, không lưu khi cho qua, nên không xem lại được đầu vào của các lần cho qua (như J160). Verify gắn cờ `promise` ở 11 kịch bản và `unverified_availability` ở J093, nhưng chỉ gắn cờ nên không thay đổi câu đã nói.

## Đọc kết quả

- Bộ nhớ dài hạn tạo khác biệt lớn nhất ở CCR (0 → 61 %) và TSR khó (71,8 → 97,4 % sau khi ghép, 38/39); RQR giảm 54,8 % so baseline.
- HR giá & KM 1,3 % ở lượt 1b4 (2/150), 0,7 % sau lần 3 (1/150): claim còn lại là J144, chưa xác định nguyên nhân. Hai claim
  của J158 (giá đúng của sản phẩm khác bị so với sản phẩm chính) không còn vì agent báo đủ và đúng sản phẩm.
- TSR 86,8 % → 94,7 % (108/114) sau lần 4. Còn 6 kịch bản fail: J158 (bỏ sót AirPure Pro khi khách hỏi 4 món, dao động), J018 (gọi `order.create` ở lượt 4 khi chưa có địa chỉ), J126 (nhãn
  lịch nhiều khả năng sai), J154 (đặt lịch lệch một ngày), J156 (agent không tra đơn và không gọi `order.update`), J157
  (khách chat không có SĐT nên đơn lỗi `missing_phone`; xem như ca lỗi, chưa sửa).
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

## Độ phủ của HR (số của lượt 1b4, trước khi chạy lại; không chỉ 1,3 %)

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

(Mục này là số của lượt 1b4; sau lần 3 chỉ còn 1 claim giá sai, J144.) 2 claim `price_vnd` bị BTC gọi là sai (HR giá 1,3 %): J158 call_2 đã xác định là **chọn nhầm sản phẩm** (khách hỏi 4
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
