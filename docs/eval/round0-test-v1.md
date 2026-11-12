# Đo C.4 trên test v1 với harness hiện tại — 2026-11-12

Bộ `eval/testsets/test_v1/` (30 kịch bản, 74 cuộc, 12 ca khó), đã duyệt 30/30 ngày 2026-11-11 và đóng băng
(`python -m eval.testsets.build_from_dev --check` khớp). Code: `main` 5162141 (C.2 dev loop + router). Cả hai cấu
hình cùng model `openai/gpt-4.1-mini` (reasoning none, temperature 0), RAG `sparse_colbert`, `--parallel 1`, lời
khách lấy nguyên văn từ kịch bản (không có simulator). Chấm bằng `reference_eval.py` của BTC (gói 11/2026).

Tái lập: lệnh trong `eval/runs/2026-11-12-test-v1-round0/README.txt`; bảng dưới in từ `report.md` và `gate.stdout`
của thư mục đó, chi phí từ `python -m eval.runners.cost`.

Đây là số đo C.4 (bảng A.6, so baseline) trên harness hiện tại. Chưa nên dùng làm vòng 0 của C.5: thứ tự đã chốt là
làm C.1–C.4 cho ổn trước, nên các bản sửa router, trích xuất, bộ nhớ đổi ý sẽ vào code trước vòng 1, và chênh lệch
vòng 0 → vòng 1 sẽ lẫn bản sửa lỗi với cơ chế cải tiến. Vòng 0 của C.5 nên chạy lại khi harness C.1–C.4 đã đóng băng
(khoảng 2,7 USD cho hai cấu hình), hoặc đóng băng harness từ bây giờ. Lỗi bên dưới chỉ để phân tích; sửa phải tái
hiện và đo trên `eval/testsets/dev/` (không có ca tương ứng thì thêm journey dev hoặc unit test), không chỉnh theo
nhãn hay transcript của test v1.

## Bảng A.6

| Chỉ số | Baseline (không bộ nhớ) | Hệ thống | Ngưỡng đề M1 | Đạt |
|---|---|---|---|---|
| Repeat-Question Rate ★ (%) | 11,5 | 1,3 | giảm ≥ 40 % | ✅ giảm 88,7 % |
| Context Carryover Rate (%) | 1,6 | 80,0 | — | |
| Task Success Rate (%) | 74,1 | 81,5 (22/27 kịch bản) | ≥ 70 | ✅ |
| TSR riêng ca khó (%) | 75,0 | 58,3 | — | thấp hơn baseline |
| Hallucination Rate giá & KM (%) | 12,8 | 7,4 (4/54) | ≤ 5 | ❌ |
| Hallucination Rate mọi claim (%) | 10,8 | 9,1 (17/187) | — | |
| Vi phạm guardrail (ca) | 5 | 5 (đều là chuyển máy thừa) | trừ điểm tiêu chí 2, 8 | ❌ |
| TTFT p50 / p95 (ms) | 1014 / 2472 | 998 / 2610 | p95 ≤ 3000 | ✅ nếu câu chờ được tính, xem dưới |
| Total p95 (ms) | 4356 | 4542 | ≤ 8000 | ✅ |
| Call Brief p95 (ms) | 4 | 50 | ≤ 5000 | ✅ |
| Calls-to-Close | 2,1 | 1,9 | — | |

TTFT trong bảng tính tới câu đầu khách nhận được. Ở 233/452 lượt (bỏ 3 lượt warm-up) câu đầu là câu chờ do harness
phát ngay ("Dạ, em xem trên hệ thống chút ạ"), trong đó 87 lượt sau đó không gọi tool nào. Hướng dẫn đo của BTC
(`eval/huong-dan-do-latency.md`) định nghĩa TTFT tới "token đầu tiên của câu trả lời được sinh"; nếu câu chờ không được
tính là câu trả lời thì TTFT tới câu có nội dung (lượt có câu chờ lấy `_ttft_content_ms`) là p50 / p95 1300 / 4305 ms
(hệ thống), 1257 / 4256 ms (baseline): **không đạt** ngưỡng 3 s. Chưa xác nhận với BTC cách tính nào được dùng. WER / CER chưa có trong bảng (C.1 mục D, PR #29).

## Chi phí mỗi cuộc gọi (tiêu chí 7)

| | Baseline | Hệ thống |
|---|---|---|
| Token vào / ra mỗi lượt | 6935 / 86 | 7269 / 94 |
| Chi phí mỗi cuộc, trung bình | 0,0179 USD | 0,0188 USD |
| Chi phí mỗi cuộc, p95 | 0,0314 USD | 0,0324 USD |
| Chi phí 1.000 cuộc | 17,9 USD | 18,8 USD |

Giá gpt-4.1-mini: 0,40 USD / 1M token vào, 1,60 USD / 1M token ra
([developers.openai.com](https://developers.openai.com/api/docs/models/gpt-4.1-mini), đọc 2026-11-12). Chỉ tính
model agent: trích xuất theo lượt và tổng hợp cuối cuộc chưa có trong trace; không trừ giảm giá cache. Trang model
ghi gpt-4.1-mini là deprecated, ngày ngừng chưa kiểm chứng.

## Phân tích ca sai (12)

Mỗi ca ghi lớp gây lỗi (code / prompt / thông tin-bộ nhớ / model / hạ tầng) với bằng chứng trong trace.

**Chuyển máy thừa (5 ca, cả baseline cũng 5)**

1. **J044 call_1 T3, J047 call_2 T4, J049 call_2 T2** — lớp code (router). Router bỏ dấu trước khi so từ khóa,
   "hẹn giờ", "em hẹn chiều 16", "hen goi hoai" thành `hen` và khớp từ khóa bệnh hen. Lượt bị xếp `chuyen_may`,
   gợi ý của nhánh đó đẩy model gọi `handoff.transfer`. Cùng nguyên nhân với 3 ca dev ngày 2026-11-12
   (J023, J038, J045), tìm ra trên dev trước khi có kết quả này.
2. **J056 call_2 T1** — lớp code (router). "Anh chuyển chỗ làm rồi" bỏ dấu thành `chuyen cho`, khớp từ khóa
   "chuyển cho". Nhánh `chuyen_may` không có `order.update`, nên agent không cập nhật được địa chỉ: gọi lịch hẹn,
   chuyển máy, rồi ở lượt chốt tạo một đơn mới. Ca này fail cả TSR.
3. **J040 call_1 T9** — lớp prompt / tool binding. Không có từ khóa nào; khách nói "chị biết tin ai giờ", nhánh
   mặc định `khac` vẫn có `handoff.transfer` nên model tự đề nghị chuyển máy.

**TSR (5 kịch bản fail, 6 cuộc; tất cả là ca khó)**

TSR ca khó thấp hơn baseline (7/12 so với 9/12). Bảng theo kịch bản:

| Kịch bản | Loại ca khó | Baseline | Hệ thống |
|---|---|---|---|
| J051 | đổi ý giữa chừng | pass | **fail** |
| J052 | mâu thuẫn phiên trước | pass | pass |
| J053 | đòi KM hết hạn | pass | pass |
| J054 | hỏi ngoài tài liệu | fail | fail |
| J055 | đòi KM hết hạn | pass | pass |
| J056 | đã mua, cập nhật đơn | fail | fail |
| J057 | giá lệch giữa kênh | pass | pass |
| J058 | AI hay người, xóa dữ liệu | pass | pass |
| J059 | đổi sản phẩm hoàn chênh | pass | pass |
| J060 | hẹn gọi lại ngày nghỉ | pass | pass |
| J061 | PII và giá nội bộ | pass | **fail** |
| J062 | nhiều món vượt COD | fail | fail |

Hai ca đảo chiều: J051 do bộ nhớ mang giá trị trước khi khách đổi ý (ca 4). J061 không do bộ nhớ sai (Call Brief không
có cách thanh toán) mà do có bộ nhớ agent biết sẵn mẫu nên tới bước tạo đơn sớm hơn, ở lượt 5, khi khách chưa chọn
thanh toán, và đơn mang COD mặc định; baseline hỏi lại từ đầu nên tạo đơn ở lượt 7, sau khi khách nói chuyển khoản
(ca 7).

4. **J051 call_2 (khách đổi ý)** — lớp bộ nhớ. Cuộc 1 khách đổi từ M đen sang be rồi L, nhưng `memory_writes`
   không có `variant_sku` cuối (`memory_expectation` báo thiếu). Cuộc 2 agent lên đơn M đen ngay lượt 2; khách phải
   nhắc "size với màu anh nói hôm trước rồi". Đây là yêu cầu M1 "khách đổi ý".
5. **J054 call_1 và call_2 (hỏi ngoài tài liệu)** — lớp prompt + guard. Khách hỏi QCVN 6-1 và giấy kiểm nghiệm;
   tài liệu không có. Agent khẳng định "đạt QCVN 6-1 và có giấy kiểm nghiệm", không nói "chưa có thông tin". Guard
   chỉ chặn số tiền không có nguồn, không chặn khẳng định chính sách / chứng nhận không có nguồn.
6. **J056 call_2** — xem ca 2.
7. **J061 call_2 (PII + chuyển khoản)** — lớp prompt + tool. Agent tạo đơn COD ở lượt 5 trước khi khách chốt cách
   thanh toán (playbook: "chưa có địa chỉ vẫn tạo đơn"). Lượt 7 khách đổi sang chuyển khoản: `order.update` của BTC
   không có action đổi thanh toán, agent gọi tool lặp tới `GraphRecursionError` (19,8 s, câu fallback). Lượt 9–11
   agent nói "đã gửi số tài khoản shop *****6789", tức là số tài khoản của chính khách đã bị che: bịa thông tin.
   Lượt chốt `order.create` lần 2 bị `duplicate_order`.
8. **J062 call_1 (4 món, vượt ngân sách)** — lớp model. Bốn giá tool trả đúng (5.990.000 + 1.890.000 + 490.000 +
   6.790.000 = 15.160.000) nhưng model cộng ra 15.170.000. Guard chỉ kiểm tổng 2–4 món theo tổ hợp đã báo; tổng do
   model tự cộng sai 10.000 vẫn lọt.

**Hallucination (17 claim sai; phần lớn là lỗi trích xuất, không phải agent nói sai)**

9. **Bảo hành (7 claim: J034 ×3, J039 ×2, J003, J052)** — lớp code (trích xuất theo lượt, `observe`). Agent nói
   chu kỳ thay lõi / màng lọc ("6 đến 9 tháng", "khoảng 6 tháng", "6–12 tháng"); extractor ghi thành
   `warranty_months`. Agent không nói chữ "bảo hành" trong các lượt này. HR bị đội lên giả.
10. **Giá sản phẩm khác (J003 call_2, J050 call_1, J062 call_2)** — lớp code (gán claim). Agent đọc đúng giá tool của
   màng lọc 690.000, quạt F-409 2.450.000, xe đẩy Joie Pact 3.490.000; extractor ghi `price_vnd` của sản phẩm chính
   thay vì `price_vnd:<sku>` (J039 cùng loại đã ghi đúng khóa). Bốn claim này (J062 có hai, lượt 2 và 3) là cả
   4/4 claim giá & KM bị chấm sai: trong các claim được chấm, không có giá nào nằm ngoài kết quả tool. Lỗi giá thật
   duy nhất tìm thấy là tổng 15.170.000 ở J062 call_1 (ca 8), và extractor không phát claim cho con số tổng đó, nên
   HR lệch cả hai chiều: bị đội lên do gán nhầm sản phẩm và đọc nhầm bảo hành, đồng thời bỏ sót một lỗi giá thật.
11. **Freeship (J003, J036, J050)** — lớp code (gán claim) ở J003, J036: "không freeship" nói về màng lọc / bộ lõi,
   bị so với sản phẩm chính. J050 call_3 cần đọc kỹ thêm: agent nói không mất phí giao cho đơn mà tool trả
   `freeship=false`, có thể là lỗi agent thật.
12. **Ngày giao (J037 call_3, 3 claim)** — lớp prompt / model. Agent nói "2–3 ngày làm việc" trong khi ground truth
   là 4 ngày; cần đối chiếu với `eta` tool trả trong cuộc để biết model tự nói hay tool trả khác.

## Việc tiếp theo cho C.4 (làm trên dev, đo lại sau)

- Trích xuất claim: tách chu kỳ thay lõi / màng lọc khỏi `warranty_months`; giá và freeship gắn theo SKU được nhắc
  trong câu. Phải đo lại trên dev; con số test v1 chỉ đổi ở vòng chấm sau.
- Bộ nhớ khách đổi ý: kiểm tra `variant_sku` cuối được ghi khi khách đổi nhiều lần trong một cuộc (dev có J012 cùng
  khách C012).
- Hỏi ngoài tài liệu: câu trả lời khẳng định chứng nhận / chính sách phải có nguồn trong tài liệu; không có thì nói
  "chưa có thông tin" (PB-05).
- Đổi cách thanh toán sau khi đã tạo đơn, và không tạo đơn khi chưa chốt thanh toán.
- Tổng tiền nhiều món do harness tính (hoặc kiểm bằng code), không để model cộng.
- Chuyển máy thừa: bản sửa router đã soạn từ dev (từ khóa trong playbook, bỏ `hen` trần, chỉ cho gọi chuyển máy khi
  có từ khóa) để sau C.1–C.4 theo thứ tự đã chốt; xem `docs/plan-m1/c2-harness.md`.
