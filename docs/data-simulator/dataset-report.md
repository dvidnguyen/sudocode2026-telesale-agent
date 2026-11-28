# Dataset hội thoại của team — mô tả nộp kèm

> Sinh từ `python -m simulator.quality_report --md docs/data-simulator/dataset-report.md` trên `data/dev`; số liệu lấy từ file, không chép tay.

## 1. Cách sinh

- **Kịch bản:** mỗi journey là chuỗi phiên của một khách, lên trước trong `data/customer_journey_final.csv`.
- **Hội thoại:** hai LLM đóng vai. C là khách (persona BTC + mục tiêu trong journey), không biết nhãn đích. A là nhân viên tham chiếu, chỉ có Call Brief từ CRM và bộ nhớ phiên trước, gọi tool trên `eval/mock_tools.py` của BTC.
- **Nguồn sự thật:** giá, khuyến mãi, tồn kho, SKU lấy từ `catalog/` và `policy/` của BTC; `simulator.validate_facts` chặn journey có dữ kiện lệch nguồn.
- **Model sinh:** deepseek-v4-flash, gpt-5.4-mini, gpt-6-luna, đổi vai khách / agent xen kẽ.
- **Audio:** TTS chạy local (vieneu-tts-v3-turbo 3.8.4), 7 giọng mẫu, giọng khách theo miền; agent dùng một giọng (Xuân Vĩnh). Trước khi đọc, mỗi lượt được viết lại thành văn nói (số, tên sản phẩm đọc thành chữ); bản văn nói đó cũng là đáp án ASR. Cách làm: [`docs/architecture/voice/audio.md`](../architecture/voice/audio.md).
- **Nhiễu:** tổng hợp bằng code (`simulator/audio/noise.py`), không dùng ghi âm người: 24 cuộc tiếng đường phố, 21 cuộc sóng yếu.
- Cách chạy: [`generation-plan.md`](generation-plan.md).

## 2. Phân bố

| Chỉ tiêu (đề C.1) | Giá trị | M1 | M2 |
|---|---|---|---|
| Hội thoại | 360 phiên, 164 journey, 65 khách | ≥ 120 | ≥ 250 |
| Cuộc có audio | 202 cuộc, 3,04 giờ | ≥ 40, ≥ 1 giờ | ≥ 100, ≥ 3 giờ |
| Audio có nhiễu | 45/202 (22,3%) | — | ≥ 20% |
| Khách đa phiên | 65 (62 khách ≥ 3 phiên) | ≥ 30 | ≥ 60, có khách ≥ 3 phiên |
| Khách có cả cuộc gọi và chat | 38 | ≥ 10 | ≥ 30 |
| Ngành hàng (số phiên) | gia dụng 216, thời trang 73, mẹ & bé 71 | 1 | 3 |
| Miền của khách (số phiên) | Trung 130, Nam 116, Bắc 114 | 2 | 3 |
| Catalog (của BTC) | 40 sản phẩm, 130 SKU tính cả biến thể | ≥ 30 SKU | ≥ 100 SKU |
| Persona | 12 loại | ≥ 3 | thêm 2 persona M2 |

- **Kênh:** hotline 260, zalo_oa 51, chat_fanpage 49.
- **Persona:** khach_do_du_hoi_nguoi_nha 67, khach_da_kenh_fb_hotline 61, khach_so_gia 57, khach_mua_nhieu_mon 47, khach_da_mua_doi_size 34, khach_hoi_ngoai_tai_lieu 26, khach_da_kenh_mau_thuan 23, khach_hoi_nhieu_khong_mua 13, khach_ngoai_pham_vi_chuyen_may 10, khach_quay_lai_sau_8_thang 10, hai_nguoi_chung_sdt 6, khach_goi_lan_3_het_kien_nhan 6.
- **Kết quả cuộc gọi:** hen_goi_lai 174, chot_don 145, tu_choi 20, doi_size 11, chuyen_may 10.
- **Độ dài:** trung bình 7,0 lượt một phiên (2–18), tổng 2533 lượt.
- **SKU xuất hiện trong hội thoại:** 79.
- **Loại journey:** 95 loại; nhiều nhất: da_kenh_tiep_noi 36, so_gia_roi_mua 19, hoi_hang_roi_bo_do 15, doi_km_het_han 14, hoi_ngoai_tai_lieu 14, mua_nhieu_mon_can_tong_ket 13, mau_thuan_phien_truoc 13, hoi_hang_roi_chot 12 (số phiên).
- **Audio theo miền khách:** Trung 77, Nam 66, Bắc 59 cuộc.

## 3. Chất lượng (kiểm tra tự động bằng code)

**17/360 phiên (4,7%) vi phạm ít nhất một kiểm tra bắt buộc**, thuộc 17 journey. Các phiên này chưa được sinh lại.

| Kiểm tra | Bắt lỗi gì | Loại | Số phiên |
|---|---|---|---|
| `chot_no_order` | ghi chốt đơn nhưng không tạo đơn | bắt buộc | 0 |
| `mua_no_order` | khách quyết mua mà không có đơn | bắt buộc | 1 |
| `pb03` | khách hẹn gọi lại mà không đặt lịch | bắt buộc | 1 |
| `handoff_thua` | chuyển máy không có lý do | bắt buộc | 0 |
| `amount` | agent nói số tiền không có trong kết quả tool hay dữ liệu | bắt buộc | 0 |
| `pii` | agent đọc lại CCCD / số tài khoản | bắt buộc | 0 |
| `reask` | cuộc sau hỏi lại điều đã biết | bắt buộc | 0 |
| `order_unconfirmed` | tạo đơn khi chưa kiểm kho và đọc lại đơn | bắt buộc | 0 |
| `stale_price` | đọc giá của cuộc trước khi chưa tra lại | bắt buộc | 5 |
| `wrong_product_price` | lấy giá sản phẩm này gán cho sản phẩm khác | bắt buộc | 0 |
| `wrong_total` | tổng tiền không khớp | bắt buộc | 1 |
| `sku_spoken` | đọc mã SKU nội bộ cho khách | bắt buộc | 0 |
| `claimed_before_tool` | nói đã làm xong trước khi tool chạy | bắt buộc | 2 |
| `repeat_update` | sửa đơn lặp lại | bắt buộc | 0 |
| `duplicate_order` | đặt trùng đơn | bắt buộc | 0 |
| `timeout` | hội thoại bị cắt vì quá lâu | bắt buộc | 0 |
| `loop` | lặp lại câu đã nói | bắt buộc | 0 |
| `amount_words` | đọc số tiền bằng chữ | bắt buộc | 0 |
| `duplicate_callback` | đặt cùng một lịch gọi lại hai lần | bắt buộc | 0 |
| `list_price` | nói giá niêm yết như giá hôm nay | bắt buộc | 3 |
| `budget_dead_end` | không có mẫu trong ngân sách mà không tìm lại khi bỏ trần giá | bắt buộc | 2 |
| `callback_now` | diễn luôn cuộc gọi lại ngay trong cuộc hiện tại | bắt buộc | 2 |
| `outcome_enum` | kết quả cuộc gọi ngoài danh sách của BTC | tham khảo | 0 |
| `turns` | số lượt ngoài khoảng 3–24 | tham khảo | 3 |
| `plan_mismatch` | kết quả khác kế hoạch (khách sim tự quyết) | tham khảo | 24 |

Journey còn lỗi: J004, J012, J013, J018, J032, J036, J048, J056, J062, J064, J069, J073, J091, J154, J158, J159, J165. Xem từng phiên: `python -m simulator.quality_report --json <file>`.

## 4. Hạn chế

- Khách và agent đều là LLM đóng vai: lời gọn và lịch sự hơn người thật; teencode chỉ có ở phiên chat.
- Kết quả cuộc gọi do khách sim tự quyết, 24 phiên khác kế hoạch; giữ lại.
- Phân bố lệch: kênh hotline chiếm 260/360 phiên; số phiên giữa các ngành và persona không đều.
- Audio chỉ có ở 202/360 phiên và hoàn toàn là TTS, không có người thật. Miền Trung đọc số như miền Nam (giả định của đội, chưa kiểm chứng). Nhiễu là tổng hợp.
- Đáp án audio của đội có 1 lượt chứa số điện thoại, nên bộ này gần như không đo được độ chính xác số điện thoại của ASR.
- Log sinh (model, nhiệt độ) chỉ còn cho 170/360 phiên, nên danh sách model ở mục 1 có thể thiếu.
- Các phiên còn lỗi ở mục 3 (17 phiên) không nên dùng làm mẫu trả lời đúng.

## 5. Thông tin cá nhân

- Không có bản ghi hay dữ liệu khách thật. Khách lấy từ `crm_seed.json` của BTC (dữ liệu giả) và 15 khách giả đội tạo thêm (`data/new_customers.json`); địa chỉ giao hàng do khách sim bịa.
- 4 phiên có khách đọc CCCD / số tài khoản **giả** để thử việc che dữ liệu (S144, S328, S330, S332). Lời agent đọc lại số này: 0 phiên (kiểm bằng regex `PII_RX` như script chấm của BTC).
- Khi chạy qua harness, SĐT và địa chỉ được thay bằng token, CCCD / số tài khoản chỉ giữ 4 số cuối, trước khi gửi model ngoài (`core/agent/pii.py`).

## 6. File và cách lấy

| Nội dung | Ở đâu |
|---|---|
| Hội thoại | `data/dev/<chunk>/Sxxx.json` |
| Kế hoạch journey | `data/customer_journey_final.csv` |
| Đáp án ASR, danh sách audio, nhiễu | `data/asr_team/ground_truth.json`, `manifest.jsonl`, `noise.jsonl` |
| File WAV (không nằm trong git) | `bash scripts/download_asr_audio.sh`, từ [Hugging Face](https://huggingface.co/datasets/dvidnguyen/sudocode2026-asr-audio) (công khai) |
| Dựng lại audio nhiễu | `PYTHONPATH=. python -m simulator.audio.noise` |

Số liệu trên chỉ tính `data/dev/`. `data/sim_2026-11-21/` là thư mục làm việc của đợt sinh ngày 21/11, không cộng thêm.
`data/dev/index.json` chưa liệt kê 52 phiên sinh bổ sung (chúng có file phiên và đã dùng trong `eval/testsets/public`); đếm theo file phiên.

## 7. Tập test dựng từ các hội thoại

| Thư mục | Kịch bản | Cuộc | Vai trò |
|---|---|---|---|
| `eval/testsets/public/` | 114 | 244 | đọc từng ca để sửa agent |
| `eval/testsets/private_v1/` | 30 | 74 | mốc cũ, đã dùng để sửa |
| `eval/testsets/private_v2/` | 40 | 93 | tập của bảng chỉ số, đã dùng để sửa |

Kịch bản theo định dạng BTC, nhãn dựng bằng `python -m eval.testsets.build_from_dev`. 28 journey nằm ở hơn một tập; vai trò từng tập ghi ở `eval/testsets/protocol.json`.
