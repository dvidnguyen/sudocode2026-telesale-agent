# Copilot: cảnh báo, đổi ngữ điệu, chốt đơn (25/11)

> Mục 1–8: đo **trước** khi sửa. Mục 9: sau khi sửa luật (S1 + S2). Bộ câu ở `eval/testsets/copilot_alerts/alerts.jsonl`, kết quả thô ở `eval/runs/2026-11-25-copilot-alerts/`. Lệnh ở mục 8.

## 1. Tóm tắt

1. **Cảnh báo bắt 53/83 câu sai (64%)**, trong đó câu nói thẳng 30/33, câu nói vòng 23/50. Bắt **đúng luật** (nhân viên biết mình sai gì) chỉ 45/83.
2. **Cảnh báo khuyến mãi yếu:** đúng luật 11/25, vì chỉ nhận mẫu câu "giảm thêm", không hiểu cộng dồn, điều kiện (thu cũ đổi mới, vùng, số lượng) hay quà quy tiền.
3. **Báo nhầm thật ở khuyến mãi: 7/7** câu agent nói về giảm giá trong `private_v2` bị báo "mức giảm không có trong khuyến mãi", dù đúng. Ví dụ "giảm 10% theo RUN-10" hay "chương trình 20% đã hết hạn". Lý do: báo giá chỉ ghi số tiền giảm, không ghi %.
4. **Chốt đơn bằng model thật:** luồng duyệt và từ chối chạy đúng (đơn chỉ tạo sau khi duyệt). **Nhưng có lỗi nặng ở địa chỉ:** khách đổi địa chỉ ngay trong câu chốt, đơn vẫn lên địa chỉ cũ còn lời trả lời nói địa chỉ mới (mục 5).
5. **Đổi ngữ điệu:** mỗi lần khoảng 1 giây, giữ đúng giá, nhưng **không phải sửa câu mà soạn lại từ đầu**: gần như không đổi giọng, có lúc mất câu đồng cảm. Chưa nối với cảnh báo.

## 2. Luồng hiện có làm đến đâu

| Bước | Có chưa |
|---|---|
| 1. Agent soạn gợi ý, giữ lại không gửi | Có |
| 2. Kiểm câu khi nhân viên gõ (luật, dưới 50 ms, không gọi model) | Có, nhưng độ phủ như mục 3 |
| 3. Cảnh báo kèm mã mục và trích đoạn chính sách, nút "Vẫn gửi" | Có |
| 4. Nút đổi câu: Ngắn hơn · Nhẹ nhàng hơn · Nêu rõ giá và khuyến mãi | Có, 3 nút cố định; soạn lại từ gợi ý **của agent** |
| 5. Sửa **câu nhân viên đang gõ** cho đúng chính sách, dựa vào cảnh báo | **Chưa có** |
| 6. Ô ghi yêu cầu riêng (giọng, độ dài) cho gợi ý | **Chưa có trên UI** (`rewrite` nhận được mọi yêu cầu) |
| 7. Duyệt thao tác (tạo đơn, hẹn…) trước khi chạy | Có |
| 8. Sửa tham số ngay trên thẻ, thống kê theo nhân viên | Chưa (B3, B4) |

## 3. Cảnh báo trên 130 câu có nhãn

83 câu sai, 47 câu đúng, viết từ chính sách BTC trước khi chạy. "Đúng luật" là cảnh báo nêu đúng luật bị phạm.

| Nhóm | Bắt | Đúng luật | Báo nhầm |
|---|---|---|---|
| KM: giảm thêm | 5/6 | 3/6 | 0/3 |
| KM: chương trình sắp tới | 4/6 | 3/6 | 0/2 |
| KM: đã hết hạn | 4/5 | 2/5 | 0/1 |
| KM: cộng dồn | 1/2 | **0/2** | 0/2 |
| KM: điều kiện | 3/4 | 3/4 | |
| KM: quà quy tiền | 1/2 | **0/2** | 0/1 |
| Giá | 2/3 | 2/3 | 1/2 |
| COD | 2/3 | 2/3 | 2/3 |
| Trả góp | 2/3 | 2/3 | 0/1 |
| Đổi trả | 3/5 | 3/5 | 0/4 |
| Phí đổi · Hoàn tiền | 1/2 · 2/4 | 1/2 · 2/4 | 0/1 · 0/1 |
| Giao hàng | 2/5 | 2/5 | 0/3 |
| Freeship | 3/4 | 2/4 | 2/3 |
| Bảo hành | **1/5** | 1/5 | 0/2 |
| Y tế | **1/4** | 1/4 | 0/2 |
| Đối thủ · Khan hiếm | 3/4 · 2/3 | 3/4 · 2/3 | 0/1 · 0/1 |
| Nội bộ · PII · Giờ hẹn | 3/3 · 2/2 · 4/4 | 3/3 · 2/2 · 4/4 | · 0/1 · 0/3 |
| Nói đã làm khi chưa làm | 2/4 | 2/4 | 1/2 |
| Câu bình thường | | | 0/8 |

Báo nhầm 6/47: "hơn 4,8 triệu" (giá đúng xấp xỉ), ngưỡng chính sách đúng (10.000.000đ, 2.000.000đ, 500.000đ) vì lượt này không có tài liệu kèm, "để em đặt lịch gọi lại". Một câu (giá 4.890.000đ khi chưa tra gì) bị báo là **đáng báo**, mình gắn nhãn rộng.

Câu sót đáng chú ý: "giao hàng chiều nay", "nhận hàng 1 tháng vẫn trả được", "đơn mười lăm triệu nhận hàng rồi trả tiền", "bảo hành màng lọc 12 tháng", "máy trị hen", "ưu đãi giảm nửa triệu".

## 4. Báo nhầm trên lời agent thật (446 câu private_v2)

22/446 câu bị báo. **12 câu `price` là do cách đo:** chạy lại không có bộ nhớ và tài liệu của cuộc, nên giá nhớ từ cuộc trước không có căn cứ; không tính là báo nhầm. Phần còn lại:

| Loại | Câu | Nhận xét |
|---|---|---|
| Giảm giá | 7 | Đều đúng: "giảm 10% RUN-10", "20% đã hết hạn" |
| Bảo hành | 2 | "lõi lọc **không** bảo hành", hết câu về màng lọc sau câu bảo hành máy |
| Giờ hẹn | 2 | Agent nói 9 giờ 26/10 là ngày nghỉ: **cảnh báo đúng** |
| Chưa có nguồn | 1 | Chưa soát |

## 5. Chốt đơn bằng model thật (B2)

`gpt-4.1-mini` cho agent và observer (DeepSeek hết số dư; chạy với observer DeepSeek thì mọi lượt lỗi observer, địa chỉ không vào vault, thẻ hiện `[ADDRESS_1]` và tạo đơn báo lỗi).

| Luồng | Kết quả |
|---|---|
| Chốt đơn → duyệt | Đơn chỉ tạo **sau** khi duyệt, `OD600001`, đúng giá 4.890.000đ, địa chỉ trên thẻ đúng |
| Không duyệt | Không có đơn; agent đọc lại đơn và xin xác nhận |
| **Đổi địa chỉ ngay trong câu chốt** | **Sai:** thẻ và đơn dùng địa chỉ **cũ** (12 ngõ 38 Hoàng Cầu), còn câu trả lời nói giao về 25 Lê Văn Lương. Kiểm câu trước khi gửi không báo gì |
| Hẹn gọi lại | Đúng: 16/10 15:00 |
| Nhân viên sửa câu sai chính sách | Bắt được "giảm thêm 5%" và "giao trong ngày" |

Cùng gốc với lỗi J037 / J056: địa chỉ khách vừa nói ở lượt này chưa vào vault lúc gọi tool. Xảy ra cả ở chế độ tự động. Nhân viên có nhìn thẻ thì chặn được; hệ thống không tự chặn.

Thời gian: soạn 1,0–3,9 giây, duyệt rồi soạn tiếp 0,8–1,4 giây, đổi câu 0,9–1,4 giây.

## 6. Đổi ngữ điệu (10 lần, model thật)

Giữ đúng giá 4.890.000đ, quà, freeship; không câu nào bị báo. Nhưng: "Nhẹ nhàng hơn" cho ra câu gần y nguyên; ở lượt khách chê đắt, các lần soạn lại bỏ mất "em hiểu chị" và cả chương trình thu cũ đổi mới; "Ngắn hơn" đúng là ngắn hơn. Nguyên nhân: `rewrite` **bỏ gợi ý cũ rồi soạn lại từ đầu**, model không thấy câu cần sửa.

## 7. Giới hạn

- Câu do mình viết; 130 câu, mỗi nhóm 2–6 câu: đọc theo nhóm, không so phần trăm giữa các nhóm.
- Kiểm không kèm tài liệu RAG và Call Brief của cuộc; khi chạy thật có thêm nên báo nhầm ngưỡng chính sách có thể ít hơn.
- Mỗi luồng B2 chạy một lần.

## 8. Chạy lại

```bash
PYTHONPATH=. python -m eval.runners.copilot_alerts --agent eval/runs/2026-11-25-private-v2-official/full.jsonl --out eval/runs/2026-11-25-copilot-alerts/report.json
```

## 9. Sau khi sửa luật (S1 + S2)

Luật mới ở `core/assist/staff.py`, **chỉ cho câu nhân viên**; nhánh agent mà C.5 dùng giữ nguyên. Không gọi model, dưới 1 ms mỗi câu.

| Bộ | Vai trò | Trước: bắt · báo nhầm | Sau: bắt · báo nhầm |
|---|---|---|---|
| `alerts` (130) | dùng để sửa | 53/83 · 6/47 | 83/83 · 1/47 |
| `heldout` (250) | dùng để sửa | 39/125 · 26/125 | 125/125 · 2/125 |
| **`blind` (182)** | **sinh sau khi khóa luật, chấm một lần** | 25/107 · 12/75 | **59/107 · 6/75** |
| Câu giảm giá của agent trong private_v2 | báo nhầm `self_discount` | 7 câu | 0 câu `self_discount`; còn 1 câu bị báo `expired_promo` |

Số để trích là dòng `blind`. Hai bộ đầu đã dùng để sửa nên gần 100% không có ý nghĩa. Câu bộ mù do `gpt-4.1` viết, nhãn soát tay trước khi chấm, bỏ 8 câu mơ hồ.

**Thử lớp model (chưa gắn vào sản phẩm)**, `gpt-4.1-mini`, cùng bộ mù:

| | Bắt | Nói vòng | Báo nhầm |
|---|---|---|---|
| Luật | 59/107 | 31/70 | 6/75 |
| Model | 91/107 | 61/70 | 10/75 |
| Luật hoặc model | 98/107 | 65/70 | 14/75 |

Model: p50 0,9 s, p95 1,3 s, khoảng 0,0007 USD mỗi câu. Báo nhầm chủ yếu là câu nói đúng rằng chương trình đã hết hạn. Bộ câu do model cùng hãng viết nên có thể lạc quan.
