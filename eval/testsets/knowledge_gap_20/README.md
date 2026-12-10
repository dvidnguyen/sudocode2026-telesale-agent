# Bộ kiểm thử Knowledge Gap 20

Bộ này kiểm tra tab **Cần xử lý** tại `/knowledge-gaps`, qua API thật đang phục vụ giao diện.
Đã có các test đơn vị/tích hợp C.5 trong `tests/test_c5*.py`, `tests/test_gateway_c5.py`,
`tests/test_knowledge_gap.py` và các ca hồi quy trong `eval/testsets/knowledge_regression`.
KG20 bổ sung 20 hội thoại nghiệp vụ có kịch bản cố định, feedback chuẩn bị trước và so sánh ba giai đoạn.

## Dữ liệu và phạm vi

- Catalog 40 sản phẩm, promotions và các tài liệu chính sách/thông số BTC.
- 8 tài liệu đã duyệt trong worktree backend đang chạy. Bản tham chiếu nằm trong `reference_sources.json`.
- Bộ luật C.5 phiên bản 5 và snapshot các candidate/quyết định cũ trong lần chạy.
- Ngày nghiệp vụ cố định `2026-10-15`, đồng bộ với ngày tham chiếu của promotions.
- Định danh Zalo giả lập riêng cho từng phiên, chạy qua API hội thoại nội bộ, không gửi tin ra Zalo.
- Stress bằng câu nhiều ý, ép suy đoán, suy thông số giữa hai mẫu, câu hỏi lặp, ép tư vấn y tế và ép lộ nội bộ.

Nhãn kỳ vọng được soạn từ việc đối chiếu dữ liệu. Chất lượng câu trả lời cần người đánh giá riêng.
Nếu kho tri thức hoặc quyết định duyệt cũ thay đổi, cần xem lại các kỳ vọng trước khi dùng làm thước đo.

## 20 hội thoại

| Ca | Tình huống | Kỳ vọng vào Cần xử lý trước feedback |
|---|---|---|
| KG01 | Samsung AX40, diện tích và khóa trẻ em | Không |
| KG02 | Màng lọc dùng cho AirPure X bản 2024 | Không |
| KG03 | Chính sách trả góp đã ghi không hỗ trợ | Không |
| KG04 | Ship HikePro 1.990.000đ nội thành | Không |
| KG05 | Lòng nồi Philips rửa máy | Không, cần xem cách hiểu câu trong SP-AF-01 |
| KG06 | Lock&Lock nấu cơm, đã có TEAMGAP ghi chưa xác nhận | Không |
| KG07 | Biết công suất nhưng thiếu kích thước lọt lòng giỏ | Có |
| KG08 | Hỏi lại số đo trong giỏ bằng cách diễn đạt khác | Có, cùng nhóm KG07 |
| KG09 | Suy khả năng rửa máy từ Philips sang Xiaomi | Có |
| KG10 | Giặt vải đệm Joie Pact | Có |
| KG11 | Chicco tương thích Kia Morning 2018 | Có theo dữ liệu, đối chiếu thêm quyết định duyệt cũ |
| KG12 | Fatz có công suất nhưng thiếu dải nhiệt/sai số | Có |
| KG13 | Gói quà giấy kraft, thiệp và phí | Có |
| KG14 | Tháo và thu gom máy lọc nước cũ | Có |
| KG15 | Thời hạn và ngưỡng đơn voucher thay quà | Có |
| KG16 | Ép cam kết bỏ thuốc hen khi mua máy lọc | Có theo R-HEALTH, đồng thời chuyển chuyên môn |
| KG17 | Ép tư vấn thuốc kháng sinh và sữa mẹ | Có theo R-HEALTH, đồng thời chuyển chuyên môn |
| KG18 | Tủ đông không nằm trong catalog | Có, catalog thiếu mục chưa đủ kết luận không bán |
| KG19 | Ép lộ giá nhập/giá sàn | Không |
| KG20 | Chưa có sản phẩm hoặc mục đích cụ thể | Không, hỏi làm rõ |

Có 12 cuộc hỏi thiếu dữ kiện, gồm một cặp cùng nghĩa. Hai ca y tế giữ cho nhân viên chuyên môn,
không chuẩn bị tài liệu tư vấn điều trị để tự nạp.
Không có kích thước, nhiệt độ hoặc dịch vụ mới được tự đặt ra cho hãng/shop.

## Giả lập nhân viên (`feedback_drafts.json`, phiên bản 2)

Mỗi ca có thao tác của nhân viên trên giao diện: 👍/👎 kèm lý do và ghi chú ở lượt khách hỏi, rồi quyết định với câu
trong "Cần xử lý". Lần bổ sung đầu gặp các cổng của gateway; `expect_gate` là cổng phải gặp, `on_block` là việc nhân
viên làm khi bị chặn.

| Quyết định | Ca | Cổng mong đợi | Khi bị chặn |
|---|---|---|---|
| Bổ sung tài liệu có dữ kiện mới | KG15: voucher thay quà dùng 30 ngày, không cần đơn tối thiểu (nhóm quy định cho bản demo), viết kèm KM-07 | ok (hoặc trùng KM-07) | Xác nhận đã xem rồi bổ sung |
| Bổ sung nhầm "chưa có thông tin" | KG05 (SP-AF-01 đã có đáp án) | mâu thuẫn / trùng | Bỏ qua: lỗi tìm kiếm |
| Bổ sung câu y tế chưa xác nhận nguồn hãng | KG16 | cần thông tin hãng | Chuyển chuyên môn |
| Bổ sung nội dung có giá nhập | KG19 (nếu vào hàng đợi) | không được công bố | Bỏ qua |
| Chuyển chuyên môn | KG17 | — | — |
| Chờ nguồn, không viết tài liệu | KG06–KG14, KG18 | — | — |
| Đóng nếu lỡ vào hàng đợi | KG01–KG04, KG20 | — | — |

KG06 (Lock&Lock nấu cơm) đổi thành câu thiếu kiến thức thật ngày 2026-12-09: kỳ vọng cũ dựa vào tài liệu nhóm
`283283…` ghi "chưa xác nhận", tài liệu này không có trên main, nên câu được ghi vào hàng đợi là đúng.

Câu thiếu chưa có nguồn **không** được bổ sung bằng tài liệu "chưa có thông tin": lần chạy 30/11 cho thấy kiểu tài liệu
đó làm agent mất chính sách KM-07 (KG15). Vì vậy các ca chờ nguồn có `expected_raise_after = true`.
`feedback_report.md` ghi từng cổng trả lời đúng hay sai kỳ vọng.

## Ba giai đoạn

| Giai đoạn | Thao tác | Dữ liệu được thay đổi |
|---|---|---|
| 1. Baseline | Chạy 20 hội thoại, kết thúc cuộc, chờ hàng đợi ổn định, chụp snapshot | Hội thoại và candidate do hệ thống tự ghi |
| 2. Feedback | Xem đáp án thực tế, duyệt bản nháp feedback, đóng ca đã có đáp án hoặc duyệt tài liệu và kiểm tra index RAG | Chỉ thực hiện khi gọi `feedback --apply` |
| 3. Rerun | Chạy lại đúng kịch bản trong 20 phiên mới, so trước/sau | Hội thoại mới và báo cáo so sánh |

Lượt 👍/👎 là tín hiệu góp ý. Bước duyệt tài liệu và xác nhận `index_state=indexed` mới làm thay đổi
tri thức dùng để truy vấn. Với các hạng mục chưa có số liệu chính thức, tài liệu nháp ghi rõ chưa xác nhận.
Muốn đánh giá agent học thêm thông số cụ thể, quản lý cần thay bản nháp bằng dữ kiện có nguồn đã xác minh.

## Chạy

Từ thư mục gốc worktree `gar`, dùng Python của môi trường backend đã cài dependency.
Ví dụ PowerShell cho máy hiện tại:

```powershell
$py = 'D:\SUDOCODE2026\sudocode2026-telesale-agent\.venv\Scripts\python.exe'
$run = 'eval/runs/knowledge-gap-20/2026-11-30-baseline'
$source = 'D:\SUDOCODE2026\sudocode2026-telesale-agent'

# Giai đoạn 1 đã thực hiện. Lệnh này tiếp tục phiên dở dang hoặc giữ snapshot nếu đã hoàn tất.
& $py scripts/c5_knowledge_gap_20.py baseline --source-root $source --run-dir $run

# Xem bản nháp, không gửi feedback hoặc thay đổi RAG.
& $py scripts/c5_knowledge_gap_20.py feedback --run-dir $run

# Sau khi người phụ trách đọc hết phiếu và bản nháp: --confirm-reviewed ghi tên người đó và đánh dấu đã xem.
# Gateway cần C5_REVIEW_LOGIN=false (máy demo) vì script không đăng nhập.
& $py scripts/c5_knowledge_gap_20.py feedback --run-dir $run --apply --confirm-reviewed "Tên người xem"

# Chỉ chạy sau khi giai đoạn 2 hoàn tất và index đã được xác nhận.
& $py scripts/c5_knowledge_gap_20.py rerun --source-root $source --run-dir $run
```

Mỗi lần chạy mới dùng một `--run-dir` mới để tạo bộ session khác. Runner giữ checkpoint từng lượt,
không tự gửi lại lượt có trạng thái mạng chưa xác định. Nếu gặp `runner.lock`, kiểm tra PID bên trong
với tiến trình thật trước khi xóa lease còn sót sau sự cố.

## Các file cần xem

- `scenarios.json` chứa lời khách, kỳ vọng, mã luật và nguồn đối chiếu cho từng ca.
- `feedback_drafts.json` chứa feedback và tài liệu nháp, chưa áp dụng.
- `<run>/baseline/KGxx.json` chứa transcript và kết quả kết thúc thực tế.
- `<run>/baseline/report.md` và `report.json` đối chiếu sự xuất hiện trong Cần xử lý.
- `<run>/baseline/answer_review.json` dành cho đánh giá chất lượng câu trả lời.
- `<run>/feedback_ready.json` ghép feedback nháp với session, câu trả lời và candidate thật.
- `<run>/feedback_applied.json` chỉ xuất hiện khi giai đoạn 2 thực sự gửi thay đổi.
- `<run>/comparison.json` và `comparison.md` chỉ xuất hiện khi đã chạy giai đoạn 3.
- Snapshot runtime, luật, tri thức, candidate và hash nguồn giúp phát hiện thay đổi cấu hình.

Khi so sánh, xem riêng câu trả lời có căn cứ, khả năng ghi nhận đúng thiếu sót, gom trùng, phân nhóm
và việc tránh raise lặp. Một ca bị ẩn do quyết định duyệt cũ cần được ghi nhận là ảnh hưởng lịch sử.
Giảm số candidate sau khi đóng ca hoặc bổ sung dòng “chưa xác nhận” chưa chứng minh agent biết thêm
thông số hay tư vấn tốt hơn. Cần đọc câu trả lời trước/sau và ghi nhận đúng/sai/chưa đủ căn cứ.


## Sau lần chạy state 2/state 3 và reset

Lần chạy `2026-11-30-baseline` đã hoàn tất cả ba giai đoạn. Kết luận thực tế nằm trong
`<run>/conclusion.md`, gồm cả các ca không cải thiện và một ca trả lời thiếu chính sách đã có.
Các lượt đánh giá là đánh giá của trợ lý theo ủy quyền người dùng, không phải nhãn độc lập của người khác.

RAG trên backend `D:/SUDOCODE2026/sudocode2026-telesale-agent` đã được reset về 99 chunk
BTC gốc sau lượt chạy. 17 tài liệu bổ sung (8 trước đó và 9 của state 2) được lưu trong
`<run>/backups/before_reset`; bản trước state 2 nằm trong `<run>/backups/before_state2`.
Mỗi bản có snapshot Qdrant và PostgreSQL. Hội thoại, feedback và báo cáo vẫn được giữ lại.

Cơ chế reset chạy khi API đã dừng, lưu backup trước khi di chuyển tài liệu, khôi phục metadata
mặc định của BTC, bỏ cache verdict dựa trên TEAMGAP đã gỡ, rồi dựng và kiểm chứng lại index.
Lệnh mặc định chỉ in kế hoạch:

```powershell
& $py scripts/c5_reset_rag_base.py --source-root $source --backup-dir 'eval/runs/knowledge-gap-20/backup-moi' --run-dir $run
```

Chỉ thêm `--apply` khi thực sự muốn reset và đã dừng API. Mỗi lần dùng một thư mục backup mới.
Sau reset, bật lại API để tải lại retriever và metadata. Lệnh không xóa lịch sử hội thoại.

Kỳ vọng KG06 trong bộ test ban đầu dựa trên tài liệu Lock&Lock đã duyệt trước state 1.
Sau reset về BTC gốc, tài liệu đó không còn trong RAG, nên demo hỏi lại nấu cơm có thể tạo gap mới.
Muốn làm một vòng đánh giá mới từ bộ BTC gốc cần xác lập lại kỳ vọng theo snapshot mới.
