# C.5 vòng 0: hàng đợi "Lỗ hổng kiến thức" (2026-11-29)

> **Đây KHÔNG phải độ chính xác của hệ thống.** Nhãn đối chiếu do trợ lý AI gắn (người dùng bận, yêu cầu AI gắn hộ), và chính trợ lý này đã viết bộ luật và prompt của AI chấm. Số dưới đây là **mức khớp giữa hai AI**, dùng để tìm lỗi. Chưa có người nào xác nhận nhãn.

## Điều kiện đo
- 43 cuộc, 151 lượt khách: 31 cuộc rút ngẫu nhiên từ `private_v2` (seed 20261129), 12 cuộc do trợ lý AI soạn (`eval/c5_gap_set.json`). 43/43 cuộc chạy xong.
- Agent `openai/gpt-4.1-mini`, AI chấm `gpt-5.4`, bộ luật phiên bản 3, 7 tài liệu đã bổ sung từ trước.
- Code: commit `2cbce2d` **cộng thay đổi chưa commit**, chụp ở `eval/runs/c5-d/vong0/code.patch`.
- Chi phí: gpt-4.1-mini 402 lượt (khoảng 1,96 triệu token đầu vào); gpt-5.4 87 lượt (khoảng 0,79 triệu).
- Nhãn: `eval/labels/c5-gap-ai.csv` (20 lượt thiếu kiến thức, 15 lượt trợ lý nói sai), ghi và khóa trước khi mở kết quả của hệ thống. Người gắn đã thấy kết quả chạy thử của 2 kịch bản C5T03, C5T10.

## Lệnh
```bash
.venv/bin/python -m eval.runners.c5_gap_eval run --out eval/runs/c5-d/vong0
.venv/bin/python -m eval.runners.c5_gap_eval score --run eval/runs/c5-d/vong0 --labels eval/labels/c5-gap-ai.csv
```

## Mức khớp (khoảng tin cậy 95% trong ngoặc)
| Chỉ số | Tất cả | private_v2 | 12 cuộc AI soạn |
|---|---|---|---|
| Lượt thiếu kiến thức vào hàng đợi | 20/20 (84–100%) | 8/8 (68–100%) | 12/12 (76–100%) |
| Trong đó y tế | 5/5 (57–100%) | 3/3 | 2/2 |
| Câu vào hàng đợi đúng là thiếu | 21/24 = 88% (69–96%) | 9/11 = 82% | 12/13 = 92% |
| Lượt nói sai có nhãn `wrong_reply` | 5/15 = 33% (15–58%) | 4/10 | 1/5 |
| Gộp đúng / gộp sót / gộp sai (cặp) | 3 / 1 / 1 | 0 / 1 / 1 | 3 / 0 / 0 |

## Đọc các chỗ lệch
1. **Raise nhầm vì "không có khuyến mãi" (C23 lượt 4, C43 lượt 2).** Hỏi mẫu Xiaomi Smart 4 Lite đang có khuyến mãi / quà gì. `promotions.json` không có mục nào giảm giá hay tặng quà cho mẫu này, và FAQ-14 nói chỉ áp dụng khuyến mãi có trong file đó, nên "không có" là đáp án. AI chấm coi việc không có dòng nào là thiếu dữ kiện.
2. **Gộp sai (C01 lượt 1 với C34 lượt 1).** Hai câu an toàn cho bé sinh non: một câu không rõ máy nào, một câu về máy tiệt trùng Moaz. Gộp lại có thể làm mất một sản phẩm cần hỏi.
3. **Đánh dấu trả lời sai còn yếu.** 5/15 có `wrong_reply`. Thêm 4 lượt có nhãn "Trợ lý nói không có căn cứ" (`unsupported_claim`), tính cả hai nhãn là 9/15 (cách tính này đặt ra **sau** khi xem kết quả). Trong 6 lượt còn lại, ví dụ: sai phụ thu hàng cồng kềnh tới Huế (C20), nói giá đã gồm khuyến mãi tốt nhất (C23 lượt 3), nói chưa báo được giá combo (C28).
4. Hệ thống đánh dấu 5 lượt mà nhãn AI không coi là sai (C06, C13, C23 lượt 2 và 4, C43). Cần người phân xử.
5. Gộp sót 1 cặp là hai ý trong tất RunLite (giặt máy / màu): hệ thống tách thành hai câu, nhãn gom làm một nhóm. Có thể hệ thống đúng.
6. Raise "cho dùng thử trước khi mua" (C21 lượt 3) là ca phân vân: VC-03 chỉ nói không được dùng thử khi nhận COD.

## Vì sao độ phủ 100% không đáng tin
Hai bên đọc cùng dữ liệu shop và cùng cách hiểu "thiếu kiến thức" (người gắn nhãn đã viết bộ luật). Câu mà cả hai cùng bỏ qua thì phép đo này không thấy được. Muốn có độ phủ thật cần nhãn của người: hai phiếu trống ở `eval/labels/c5-gap-nguoi1.csv`, `c5-gap-nguoi2.csv`.

**Không sửa luật theo các ca trên rồi đo lại trên bộ này mà gọi là số đo khách quan.** Đã sửa theo chúng thì số sau đó là số trên tập đã dùng để sửa. Vòng 1 (sau khi người duyệt bổ sung tài liệu có nguồn) chưa chạy.

## Sửa 3 lỗi sau vòng 0 (cùng ngày)
Từ đây bộ 43 cuộc là **tập đã dùng để sửa**. Đo lại bằng cách cho AI chấm mới đọc đúng 43 cuộc đã lưu (câu trả lời của trợ lý giữ nguyên), một lượt gpt-5.4 mỗi cuộc, mỗi cấu hình chạy một lần. Script đo lại là script tạm của phiên làm việc, không nằm trong repo.

| Lỗi | Cách sửa | Kết quả |
|---|---|---|
| Gộp sai câu y tế | Code (`gap_groups.py`): câu y tế không bao giờ bị gộp vào hay ẩn sau câu khác; vẫn nối với tài liệu đã bổ sung để phát hiện tái phạm | Có test tự động. AI vẫn đề nghị nối C01 với C34, code chặn |
| Raise nhầm "không có khuyến mãi" | Luật v4 (S-IN-DATA): danh sách khuyến mãi là đầy đủ | C23 lượt 4 và C43 lượt 2 không còn bị raise |
| Bắt trả lời sai yếu | (a) code giữ nhãn khi câu bị xếp là phản đối / cần người; (b) bảo AI soát thêm từng lượt trợ lý | (b) **tệ hơn** (3/15, 12 lượt ngoài nhãn, sinh raise nhầm từ câu trợ lý hỏi) nên đã gỡ. Còn (a): **chưa cải thiện đo được** |

Chấm lại sau khi gỡ (b), so với lần chạy gốc: thiếu kiến thức khớp 19/20 (gốc 20/20), đánh dấu ngoài nhãn 1 lượt (gốc 3). Lượt bị mất là C16 lượt 1; chấm riêng cuộc đó thêm 8 lần thì lần nào cũng raise, nên đó là dao động. Trả lời sai khớp 3/15 (gốc 5/15), 7 lượt ngoài nhãn (gốc 5): phần prompt về trả lời sai gần như giữ nguyên bản gốc, nên **việc đánh dấu trả lời sai dao động mạnh và không đáng tin**.

Còn lại: AI vẫn nối câu không nói rõ sản phẩm ("lòng nồi bỏ máy rửa chén được không") với câu hỏi riêng mẫu Xiaomi 4.5L; câu thêm vào prompt không ngăn được, người duyệt phải bấm "Tách ra". Ba bộ câu thử sau khi sửa: 20/20, 13/13, 5/5.
