# docs: có gì trong này

Bắt đầu từ [REPO_GUIDE.md](REPO_GUIDE.md) (CLAUDE.md trỏ vào đó): mỗi thư mục của repo để làm gì, muốn sửa X thì mở file nào.

## Đọc trước

| File | Trả lời câu hỏi |
|---|---|
| [REPO_GUIDE.md](REPO_GUIDE.md) | Thư mục nào để làm gì, sửa X thì mở file nào, vì sao sắp như vậy |
| [commands.md](commands.md) | Lệnh chi tiết ngoài README: vLLM, `harness-chat`, simulator, feedback M1, Knowledge Gap Loop |
| [architecture/pipeline/pipeline.md](architecture/pipeline/pipeline.md) | Một cuộc gọi chạy qua những bước nào |
| [plan-tracking/m1/README.md](plan-tracking/m1/README.md) | M1 đạt tới đâu, còn thiếu gì |

## Thiết kế (reference)

| Thư mục | Trả lời câu hỏi |
|---|---|
| [architecture/](architecture/README.md) | Hệ thống chạy thế nào: `pipeline/`, `input/`, `identity/`, `mcp/`, `rag/`, `voice/`, kèm sơ đồ |
| [specs/](specs/) | Spec đã duyệt của từng trang UI và guard; code sửa theo spec |
| [data-simulator/](data-simulator/README.md) | Data lấy từ đâu, simulator sinh hội thoại ra sao |

## Đo và theo dõi

| Thư mục | Trả lời câu hỏi |
|---|---|
| [eval/](eval/README.md) | Cách chạy đánh giá `how-to-run.md`, giao thức đo `protocol.md`, báo cáo từng lượt trong `reports/<ngày>/` |
| [plan-tracking/](plan-tracking/README.md) | Kế hoạch và tiến độ: `m1/` hiện tại, `m2/` theo dõi |

Tài liệu tham khảo ngoài docs (Team1_DevFest.pdf, không commit) ở `references/`.

## Quy ước khi viết docs

- Tiếng Việt, thuật ngữ giữ tiếng Anh; comment trong code tiếng Anh.
- Chủ đề kiến trúc mới: thêm `architecture/<chủ-đề>/` có `README.md`, sơ đồ SVG và `diagrams.py` (dùng `architecture/overview/svgkit.py`).
- Dời hoặc đổi tên file thì chạy `git grep "docs/..."` và sửa mọi chỗ nhắc.
- Số liệu eval ghi vào `eval/reports/<ngày>/` kèm lệnh chạy và observer dùng.
