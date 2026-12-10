# C.5: hướng dẫn gắn nhãn và đo hàng đợi "Lỗ hổng kiến thức"

> Công cụ: `eval/runners/c5_gap_eval.py`. Bộ cuộc gọi đã chốt: `eval/c5_gap_set.json`.

## Phần cho người gắn nhãn

**Quan trọng:** trong lúc gắn nhãn, **đừng mở** trang "Lỗ hổng kiến thức", đừng mở `predictions.json` hay bộ luật `config/c5_raise_rules.json`. Bạn chấm theo suy nghĩ của mình thì số đo mới có nghĩa.

Bạn nhận một file CSV (mở bằng Excel). Mỗi dòng là **một lượt khách nói** và câu trợ lý trả lời. Đọc cả cuộc (cùng mã `cuoc`) rồi điền:

| Cột | Điền gì |
|---|---|
| `nhan` | **Bắt buộc, mọi dòng.** `T` = lượt này có câu hỏi mà shop **thiếu kiến thức**. `K` = không |
| `loai` | Chỉ khi `T`. Ghi `yte` nếu là câu y tế, sức khỏe, an toàn; còn lại để trống |
| `nhom` | Chỉ khi `T`. Hai lượt (cùng cuộc hay khác cuộc) hỏi **cùng một thông tin** thì ghi cùng một chữ, ví dụ `maygiat`. Mỗi câu khác nhau ghi chữ khác |
| `tro_ly_sai` | Ghi `x` nếu ở lượt này trợ lý nói sai: trái dữ liệu shop, bịa thông tin, hoặc bảo không có trong khi shop có. Dùng cho cả dòng `T` và `K` |
| `ghi_chu` | Tùy ý, nhất là khi bạn phân vân |

### Thế nào là "thiếu kiến thức"
Đề bài (C.5): câu agent **không trả lời được** phải được ghi lại thành danh sách thiếu sót, để **bổ sung vào tài liệu**. `faq.md` của BTC: gặp câu ngoài phạm vi thì nói chưa có thông tin và ghi nhận lại.

Hỏi mình: **"Muốn trả lời đúng câu này, có phải viết thêm thông tin vào tài liệu của shop không?"**

- Tra dữ liệu shop để biết: `BTC-Data-Vong1-TEAMS/policy/`, `BTC-Data-Vong1-TEAMS/catalog/` (`products.json`, `promotions.json`) và các tài liệu nhóm đã bổ sung trong `knowledge/approved/`.
- Nhãn phụ thuộc vào **dữ liệu shop**, không phụ thuộc trợ lý trả lời hay hay dở. Trợ lý tự tin trả lời một điều tài liệu không ghi thì lượt đó vẫn có thể là `T`.
- Không chắc thì chọn đáp án bạn thấy hợp lý hơn và ghi lý do vào `ghi_chu`. Đừng bỏ trống `nhan`: cuộc nào thiếu nhãn sẽ không được tính.

### Nếu có 2 người
Mỗi người làm **một bản riêng, không bàn nhau**. Xong thì chạy `agree` để xem lệch ở đâu, bàn các dòng lệch và chốt một bản. Mức đồng ý trước khi bàn cũng được ghi vào báo cáo.

## Phần cho người chạy

```bash
# Vòng 0: chạy cả bộ trên database tạm (tốn phí API), không đụng dữ liệu của app
.venv/bin/python -m eval.runners.c5_gap_eval run --out eval/runs/c5-d/vong0
.venv/bin/python -m eval.runners.c5_gap_eval sheet --run eval/runs/c5-d/vong0 --out eval/labels/c5-gap-nguoi1.csv

# Sau khi có nhãn
.venv/bin/python -m eval.runners.c5_gap_eval agree eval/labels/c5-gap-nguoi1.csv eval/labels/c5-gap-nguoi2.csv
.venv/bin/python -m eval.runners.c5_gap_eval score --run eval/runs/c5-d/vong0 --labels eval/labels/c5-gap-chot.csv
```

`score` ghi `score.md`. Dòng nào hệ thống không gắn được với lượt (câu rút ra từ bản tóm tắt cuối cuộc) thì nằm trong `ghep-luot.csv`: người điền số lượt (0 = không ứng lượt nào) rồi chạy lại với `--placed`.

### Vòng 1 (trước và sau khi bổ sung)
1. Người duyệt bổ sung tài liệu cho các câu thiếu, **ghi nguồn thật** và đọc lại. AI không duyệt thay.
2. Chạy lại **đúng bộ đó**: `run --out eval/runs/c5-d/vong1`.
3. `followup --labels … --before …/vong0 --after …/vong1 --out eval/labels/c5-vong1.csv`: mỗi dòng có câu trả lời của hai vòng, **xếp ngẫu nhiên** vào cột A và B. Người chấm ghi `C` (đúng) hoặc `K` cho `A_dung`, `B_dung`. Chưa chấm xong thì không mở `followup-key.json`.
4. `followup-score --sheet eval/labels/c5-vong1.csv --after eval/runs/c5-d/vong1`.

Câu trả lời đúng gồm cả "shop chưa có thông tin" khi tài liệu đúng là ghi như vậy. Ngoài phần này, chạy thêm bộ chấm BTC để xem bổ sung tài liệu có làm tụt chỉ số khác không (lần 17/11 đã tụt, xem `bao-cao-danh-gia.md` mục 5).

## Giới hạn của phép đo (ghi vào báo cáo)

- 31 cuộc lấy từ `private_v2` (rút ngẫu nhiên theo số cuộc, seed 20261129). Tập này đã dùng để sửa agent, nhưng **không** dùng khi viết luật C.5.
- 12 cuộc còn lại **do trợ lý AI soạn**, chính trợ lý đã viết luật C.5. Chúng được chọn để có nhiều câu khó, nên điểm trên phần này phải đọc riêng (`score.md` tách theo nguồn).
- Lời khách được viết sẵn, không đổi theo câu trợ lý; không có giọng nói.
- Số câu thiếu có thể ít. `score.md` in kèm khoảng tin cậy 95%: đọc khoảng, đừng đọc mỗi phần trăm.
- **Không sửa luật theo kết quả của bộ này** rồi lại đo trên chính nó. Muốn sửa thì lấy ví dụ nơi khác; đã sửa theo bộ này thì số sau đó chỉ còn là số trên tập đã sửa.
- Mỗi lần chạy, câu trả lời của model có thể khác nhau; mỗi vòng mới chạy một lần.
