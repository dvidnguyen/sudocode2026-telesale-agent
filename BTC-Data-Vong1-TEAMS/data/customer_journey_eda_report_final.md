# EDA report: customer journey review data (final)

## 1. Mục tiêu và nguồn dữ liệu

Báo cáo này mô tả bộ dữ liệu cuối `customer_journey_review.json`. Phân tích được thực hiện bằng `EDA_cmr_journey_final.ipynb` và đối chiếu với CRM, product catalog, inventory timeline, promotions và persona catalog.

JSON lưu một bản ghi cho mỗi journey. Thông tin khách hàng và kịch bản nằm ở cấp journey; các lần chat/gọi được lưu trong mảng `sessions`. Hai trường `sessions_history` và `order_history` lấy từ CRM và được ghép theo `customer_id`.

```json
{
  "customer_id": "C001",
  "journey_id": "J001",
  "session_count": 2,
  "sessions_history": [],
  "order_history": [],
  "sessions": [
    {
      "session_id": "S001",
      "session_no": 1,
      "call_date": "2026-10-15"
    }
  ]
}
```

## 2. Quy mô và cấu trúc

| Chỉ số | Kết quả |
|---|---:|
| Journey | 50 |
| Session | 120 |
| Khách hàng duy nhất | 50 |
| Customer mỗi journey | 1 |
| Journey có 2 session | 30 |
| Journey có 3 session | 20 |
| Session ID trùng | 0 |

Notebook bung danh sách `sessions` thành 120 dòng để thống kê và đối chiếu. File JSON vẫn lưu theo cấu trúc gộp journey.

## 3. Phân bố dữ liệu

### Kênh và ngày gọi

| Kênh | Số session |
|---|---:|
| Hotline | 60 |
| Chat fanpage | 30 |
| Zalo OA | 30 |

Ngày gọi được lưu trực tiếp trong `call_date` theo định dạng `YYYY-MM-DD`: 50 session ngày 2026-10-15, 50 session ngày 2026-10-17 và 20 session ngày 2026-10-22. Không có ngày gọi thiếu hoặc không hợp lệ.

### Persona, journey type và kết quả session

Cả 12 persona đều xuất hiện. Có 9 journey type; các nhóm lớn nhất là `da_kenh_tiep_noi` (15 journey), `so_gia_roi_mua` (8), `hoi_hang_roi_bo_do` (7), `mua_nhieu_mon_can_tong_ket` (6) và `can_chuyen_may` (5).

| Kết quả session | Số session |
|---|---:|
| `hen_goi_lai` | 70 |
| `chot_don` | 37 |
| `chua_mua` | 7 |
| `chuyen_may` | 5 |
| `doi_size` | 1 |

Vai trò session gồm 50 `start_story`, 50 `resolve_story` và 20 `continue_story`.

### CRM và audio

Có 18 khách vùng `trung`, 17 khách vùng `nam` và 15 khách vùng `bac`. Ba khách có `sessions_history`, hai khách có `order_history`; các khách còn lại có danh sách rỗng. Audio được yêu cầu ở 60 session. 60 session còn lại có `target_audio_sec: null`, phù hợp với `audio_required: No`.

## 4. Kết quả kiểm tra

| Kiểm tra | Kết quả |
|---|---:|
| JSON strict parse; không có `NaN` hoặc `Infinity` | Đạt |
| Journey thiếu trường hoặc session sai cấu trúc | 0 |
| Journey ID trùng | 0 |
| Session ID trùng | 0 |
| Journey sai số lượng/thứ tự session | 0 |
| `call_date` thiếu hoặc không hợp lệ | 0 |
| Lịch sử CRM thiếu hoặc không khớp nguồn | 0 |
| Sai tên, honorific hoặc region so với CRM | 0 |
| Sai channel identity so với CRM | 0 |
| Sai tên sản phẩm so với catalog | 0 |
| Lỗi parse `generation_facts_json` | 0 |
| Vấn đề trong catalog khuyến mãi | 0 |

Cả 50 CRM customer và 12 persona đều được dùng. Có 33 SKU khác nhau làm sản phẩm mục tiêu; 7 SKU trong catalog không xuất hiện. Đây là coverage chưa dùng, không tự nó cho thấy dữ liệu sai.

## 5. Tồn kho và snapshot facts

Có 9 session mà `generation_facts_json.stock` khác giá trị snapshot `stock` trong `products.json`. Chênh lệch chỉ nằm ở trường `stock`; cả 9 giá trị khớp inventory timeline tại `call_date`. Khi so sánh tồn kho có hiệu lực vào ngày gọi, không có session sai số lượng.

Điều này cho thấy `generation_facts_json.stock` trong các trường hợp đó phản ánh tồn kho theo thời điểm session, còn `products.json.stock` là snapshot catalog. Khi tư vấn tồn kho, cần dùng inventory timeline theo ngày gọi thay vì coi mọi khác biệt với snapshot là lỗi.

## 6. Khuyến mãi và giới hạn diễn giải

EDA tìm được 240 cặp session/khuyến mãi có thể áp dụng theo thời hạn, SKU/category và điều kiện CRM hiện có. Đây là ứng viên từ catalog; không chứng minh khách đã được báo một khuyến mãi cụ thể. `generation_facts_json` hiện không có promo claim để xác nhận mã hoặc giá khuyến mãi đã được nêu.

Dữ liệu là kế hoạch journey/session, không phải transcript. EDA xác nhận được cấu trúc, liên kết nguồn và facts đã lưu; không thể kết luận hội thoại thực tế đã thể hiện đúng persona hoặc agent đã nói chính xác ưu đãi nào.

## 7. Kết luận

`customer_journey_review.json` gồm 50 journey và 120 session, có lịch sử CRM cùng ngày gọi rõ ràng. Các kiểm tra cấu trúc, liên kết CRM, identity, sản phẩm, chuỗi session và ngày gọi đều đạt. Khi sử dụng downstream, cần phân biệt stock snapshot với stock theo ngày gọi và không xem promotion candidates là ưu đãi đã được claim trong hội thoại.

Chạy `EDA_cmr_journey_final.ipynb` từ repository để tái tạo các bảng và audit summary.
