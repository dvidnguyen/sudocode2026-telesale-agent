M2 (BTC simulator/customer_simulator_spec.md §5b): 5 kịch bản test_v1_1 × 3 seed, khách giả lập gpt-6-luna (OPENAI_TEMPERATURE= rỗng, 8000 token), --parallel 3.
Kịch bản: J001 (hẹn lại → chốt), J016 (chuyển máy ×2), J044 (3 cuộc, từ chối), J052 (ca khó mâu thuẫn phiên trước), J058 (ca khó AI + xoá dữ liệu).
Kết quả: TSR 100 / 100 / 100, độ lệch 0 (ngưỡng ≤ 10 điểm). 1 lượt agent rơi câu fallback (ValueError), không làm trượt kịch bản.
Lần chạy trước cùng ngày crash 15/15 vì provider gửi temperature cho luna (đã sửa), đã xoá.
