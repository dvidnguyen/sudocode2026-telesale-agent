# Luồng Hoạt Động Tổng Quan & Cơ Chế Feedback Cải Tiến (C.5 M1 + Ticket QA)

Tài liệu này mô tả ở mức **trừu tượng, dễ nắm bắt** toàn bộ vòng đời cải tiến chất lượng theo thời gian (không tự sửa trọng số mô hình), và cách hệ thống thu nhận — xử lý **3 tầng phản hồi (feedback)** giữa các vòng chạy.

> **Bản PDF minh họa trực quan (sơ đồ khối & cơ chế feedback):** [c5-luong-hoat-dong-va-feedback.pdf](c5-luong-hoat-dong-va-feedback.pdf)  
> **Nghiệp vụ giải thích bình dân & thống kê chi tiết từng nhóm:** [c5-nghiep-vu-raise-va-phan-loai.md](c5-nghiep-vu-raise-va-phan-loai.md) · **Số đo kỹ thuật chạy sạch từ đầu:** [c5-m1-eval-2026-11-17.md](../../eval/reports/2026-11-17/c5-m1-eval-2026-11-17.md)

---

## 1. Sơ đồ luồng hoạt động tổng quan (mức trừu tượng)

```mermaid
flowchart LR
    A["1. Cuộc gọi thực tế / Bộ kịch bản dev\n(Trợ lý trả lời qua RAG + Tool + Guard)"]

    B1["Luồng 1: Rổ Kiến thức M1\nCâu hỏi khách chưa có đáp án chuẩn"]
    B2["Luồng 2: Phiếu Sự cố QA\nLỗi Tool · Guard chặn · Jev · Vote 👎"]

    C{"2. Cổng Người Duyệt\n(Xem đủ bối cảnh cuộc gọi,\nchỉ giữ vấn đề thật)"}

    D1["3a. Cập nhật Tri thức & RAG\nViết đáp án chuẩn từ nguồn hãng\nNạp kho tìm kiếm + Kiểm thử hồi quy"]
    D2["3b. Sửa đúng tầng Vận hành\nChỉnh hướng dẫn Tool / Prompt / Code\n(Không nhồi giá cứng vào tài liệu)"]
    D3["Từ chối / Đóng phiếu\n(Trợ lý & Guard đã làm đúng,\nhoặc vượt phạm vi cho phép)"]

    E["4. Đo đối chứng trên Bộ test đóng băng\nRound 0 (Trước) vs Round 1 (Sau)\nĐo lường khách quan · Kiểm soát tụt điểm"]

    A -->|"Gạn lọc câu hổng thông tin"| B1
    A -->|"Bắt lỗi kỹ thuật & 👎 UI"| B2
    B1 --> C
    B2 --> C
    C -->|"Duyệt: Thiếu kiến thức thật"| D1
    C -->|"Duyệt: Lỗi phần mềm / câu thoại"| D2
    C -->|"Từ chối / Trùng / Bảo toàn an toàn"| D3
    D1 -->|"Kho tri thức mới đã qua bài test"| E
    D2 -.->|"Sửa phần mềm theo chu kỳ kế tiếp"| E
```

### Tóm tắt 4 chặng chính
1. **Lắng nghe & Phân luồng ngay từ cuộc gọi:** Mọi cuộc hội thoại trên Web UI hoặc khi chạy trên tập phát triển đều đi qua hai lớp gạn lọc song song — **Rổ Kiến thức M1** chỉ giữ câu hỏi khách thực sự bị hổng thông tin; **Phiếu QA** gom các trục trặc về công cụ tra cứu, lớp bảo vệ Guard/Jev và phản hồi `👎` của người kiểm tra. *(Tập kiểm thử đóng băng `test_v1` bị khóa riêng, tuyệt đối không lấy nhãn để tối ưu ngược).*
2. **Cổng Kiểm duyệt có đủ ngữ cảnh (Human-in-the-Loop):** Không bao giờ tự động nạp thẳng câu trả lời do AI tự nghĩ vào kho tri thức. Người phụ trách mở phiếu luôn nhìn thấy toàn bộ lịch sử hội thoại, kết quả tra cứu và bản nháp từng bị chặn để chọn **Duyệt / Sửa tầng / Từ chối**.
3. **Cập nhật có kiểm chứng hồi quy:** Chỉ tài liệu đạt chuẩn nguồn gốc mới được đưa vào kho tìm kiếm, đồng thời tự sinh **bài kiểm thử hồi quy riêng** chạy qua trợ lý thật để chắc chắn trợ lý tìm đúng đoạn tài liệu mới và trả lời không bịa đặt.
4. **Đo đối chứng Round 0 → Round 1:** Sau khi cập nhật kho tri thức, hệ thống chạy lại cùng bộ test đóng băng ở điều kiện giống hệt vòng trước để nhìn thấy thẳng những chỉ số cải thiện và những điểm còn tồn đọng thuộc tầng công cụ/vận hành.

---

## 2. Cơ chế Feedback 3 tầng hoạt động ra sao?

Thay vì phụ thuộc vào một tín hiệu duy nhất (dễ nhiễu hoặc đánh giá phiến diện), cơ chế feedback được thiết kế theo **3 tầng bổ trợ nhau**:

| Tầng phản hồi | Nguồn tạo feedback | Cách hoạt động & giá trị mang lại |
|---|---|---|
| **Tầng 1 — Feedback trực tiếp của người kiểm tra (`👍 / 👎` trên Web UI)** | Nhân viên vận hành / QA đang nghe hoặc xem lại từng lượt nói trên màn hình Hội thoại. | Cho phép bấm **👍 (Tốt)** hoặc **👎 (Chưa đạt)** kèm **4 nhóm lý do rõ ràng** *(Thiếu kiến thức, Sai giá/KM, Lỗi tool, Hỏi lại/dài)*. Mặc định nút **👎** sẽ mở **Phiếu QA** để điều chỉnh vận hành; chỉ khi người dùng chủ động gạt nút **Đẩy sang M1** mới tạo thêm ứng viên bổ sung tài liệu. |
| **Tầng 2 — Feedback tự động từ luồng vận hành & gác cửa (Post-call & Guard/Jev)** | Hệ thống tự động trích xuất cuối cuộc gọi kết hợp cùng log chặn của Guard, kiểm tra phụ Jev và trạng thái Tool. | Phát hiện quy mô lớn trên hàng trăm cuộc gọi những ca trợ lý ngập ngừng chưa có thông tin, công cụ tra giá bị lỗi hoặc trả về rỗng, và phân tách rõ **`Khách đã nghe câu sai` (Mức Cao)** với **`Guard đã chặn kịp từ bản nháp` (Mức Trung bình)**. Tự động ẩn danh và xóa sạch toàn bộ khi gặp yêu cầu bảo vệ riêng tư (`QT-06`). |
| **Tầng 3 — Feedback định lượng đối chứng giữa hai vòng (Round 0 vs Round 1)** | Bộ chấm độc lập chạy trước & sau cải tiến trên cùng bộ câu hỏi đóng băng. | Đo chính xác tác động thực tế của việc sửa đổi thông qua các chỉ số chuẩn: Tỷ lệ hỏi lại (**RQR**), Mức độ nhớ ngữ cảnh (**CCR**), Tỷ lệ thành công (**TSR**), Tỷ lệ bịa thông số/giá (**HR**), Vi phạm an toàn (**Guardrail**) và Độ trễ. Đảm bảo chỉ số không tăng ảo nhờ loại trừ trùng lặp và khóa chống trộn tập kiểm thử. |

---

## 3. Minh họa kết quả đo sau 1 vòng chạy sạch hoàn chỉnh (2026-11-17)

Từ mốc sạch **99 đoạn tài liệu BTC gốc** → rà soát **`dev` (`91` kịch bản / `192` cuộc)** → bổ sung **7 tài liệu `knowledge_gap` chuẩn nguồn** (`106` chunks, **`7/7` hồi quy đạt hạng 1**) → kiểm chứng **Round 0 vs Round 1 (`test_v1`)** & **5 cuộc gọi live kèm `👍/👎`**:

- **Tác động tích cực từ M1 Knowledge Gap:** Độ kế thừa ngữ cảnh **CCR tăng `85,6% → 88,0%`** (`+2,4` điểm %, và đạt `90,6%` trên tập không dính `QT-06`); số câu bị đánh dấu hổng kiến thức trên `test_v1` giảm **`49 → 46`**; độ trễ tổng **p95 giảm `4541 → 4493 ms`**; vi phạm an toàn giữ **`0`**; kiểm chứng thực tế trên UI ca **Samsung AX40** hết hẳn lỗi bịa `45 m²`, trả lời chuẩn xác `40 m²` và nhận **`👍`**.
- **Bài học phân tách 2 luồng từ Round 1:** Dù `TSR` vẫn đạt chuẩn **`85,2%` (`≥ 70%`)**, phần dao động của `HR giá & KM` trong Round 1 bắt nguồn từ lỗi gọi công cụ giá/đặt đơn chứ không phải từ 7 tài liệu vừa thêm. Việc có sẵn rổ **Phiếu QA** (`85` phiếu từ `dev` + `4` phiếu từ live UI) giúp đội ngũ khoanh đúng phần cần sửa sang **Tool & Prompt** thay vì đổ lỗi nhầm hoặc nhồi sai dữ liệu vào kho tri thức.
