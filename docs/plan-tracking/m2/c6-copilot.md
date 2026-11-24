# C.6 Copilot: gợi ý câu trả lời cho nhân viên

> Đề C.6 M2: "gợi ý câu trả lời cho nhân viên (chế độ copilot) · cảnh báo khi agent sắp cam kết sai". Trạng thái 2026-11-25: **đã làm bản đầu** (chat), thử trên trình duyệt với `gpt-4.1-mini`.

## Làm gì

Một cuộc gọi có hai chế độ, đổi bằng công tắc ở đầu khung chat:

| Chế độ | Ai trả lời khách | Tool ghi (tạo đơn, đặt lịch…) |
|---|---|---|
| Tự động (mặc định, như hiện nay) | Agent | Agent tự gọi |
| Copilot | **Nhân viên**; agent chỉ soạn gợi ý | Agent **đề xuất**, nhân viên duyệt mới chạy |

Luồng một lượt ở chế độ copilot:

1. Khách nói. Agent chạy đúng các bước như tự động (nhận diện, RAG, route, tool tra cứu, guard) nhưng **không gửi**.
2. Nhân viên thấy gợi ý kèm căn cứ (tool đã tra, đoạn tài liệu) và có thể: **Gửi nguyên văn**, **Sửa rồi gửi**, **Soạn lại** (ngắn hơn / mềm hơn / ghi yêu cầu), hoặc **Tự viết**.
3. Nếu agent muốn tạo đơn, đổi đơn, đặt lịch gọi lại, chuyển máy hay xóa dữ liệu thì dừng lại thành **thẻ đề xuất thao tác** (tên thao tác + tham số). Nhân viên **Duyệt** thì tool mới chạy rồi agent soạn câu tiếp theo; **Không duyệt** (kèm lý do) thì agent soạn câu khác.
4. Câu nhân viên viết hoặc sửa được kiểm trước khi gửi. Có lỗi thì hiện cảnh báo, muốn gửi phải bấm "Vẫn gửi".

## Quyết định thiết kế

- **Tool ghi không chạy khi soạn.** Nếu chạy thì đơn hàng và lịch đã có trên hệ thống trước khi nhân viên đồng ý. Danh sách: `order__create`, `order__update`, `schedule__callback`, `handoff__transfer`, `privacy__delete_data`. Tool đọc chạy bình thường.
- **Dừng bằng `interrupt()` của LangGraph**, ở một node `confirm` đặt ngay trước `tools`. Chỉ tồn tại trong một graph riêng của copilot (cùng checkpointer), nên graph tự động và `run_eval` **không đổi**. Trạng thái chờ nằm trong checkpoint, không mất khi gateway khởi động lại.
- **Soạn trên chính cuộc gọi, không nhân bản cuộc.** Kết quả tool (ví dụ báo giá) phải nằm trong lịch sử, nếu không cuối cuộc memory không ghi được giá đã báo và cuộc sau mất ngữ cảnh. Câu gợi ý là `AIMessage` đánh dấu đang chờ; khi gửi thì thay nội dung cùng id.
- **Bước observe chạy trên câu thật sự đã gửi**, không chạy trên gợi ý. Trace, memory, số đo vì thế đúng với điều khách nghe.
- **Câu nhân viên viết tay không được làm căn cứ cho số tiền** (`guard.grounded` bỏ qua), để một giá sai đã gửi không thành hợp lệ ở lượt sau.
- **Đang chờ gửi thì chưa nhận lượt khách mới** (409). Kết thúc cuộc thì bỏ câu đang chờ.
- **Chỉ áp dụng cho chat ở bản đầu.** Voice vẫn tự động.

## Code

| File | Việc |
|---|---|
| `core/agent/copilot.py` (mới) | Node `confirm`, danh sách tool ghi, dạng hiển thị của đề xuất thao tác, nhãn cảnh báo tiếng Việt |
| `core/agent/graph.py` | `build_graph(copilot=True)` chèn `confirm` trước `tools` |
| `core/agent/guard.py` | `grounded` bỏ câu của nhân viên |
| `core/assist/` | Dữ kiện chính sách BTC + luật cam kết (chuyển từ `feat/bonus-assist`) |
| `app.py` | `CallAgent.suggest` (soạn), `rewrite` (soạn lại), `decide` (duyệt / không duyệt), `check_reply`, `send_reply`, `pending` |
| `gateway/copilot_routes.py` (mới) | Bọc các hàm trên, không có logic AI |
| `gateway/ui_store.py` | Lưu chế độ của cuộc (`ui_calls.mode`) |
| `ui/components/copilot/` (mới) | Thẻ gợi ý, thẻ đề xuất thao tác, cảnh báo; công tắc ở header khung chat |

| Method | Path | Body → trả về |
|---|---|---|
| PUT | `/calls/{id}/mode` | `{mode: auto \| copilot}` |
| GET | `/calls/{id}/copilot` | → `{mode, pending}` |
| POST | `/calls/{id}/copilot/suggest` | `{text}` → gợi ý hoặc đề xuất thao tác |
| POST | `/calls/{id}/copilot/rewrite` | `{hint}` → gợi ý mới |
| POST | `/calls/{id}/copilot/decide` | `{approve, reason?}` → gợi ý tiếp theo |
| POST | `/calls/{id}/copilot/check` | `{text}` → `{findings}` |
| POST | `/calls/{id}/copilot/send` | `{text, acknowledged?}` → dòng lượt; có lỗi mà chưa xác nhận → 422 |

Khi ở chế độ copilot, `/turns` và `/voice/turn` trả 409 để hai chế độ không chạy lẫn.

## Cảnh báo trước khi gửi

`check_reply` gộp hai lớp: `guard.problems` (giá không có căn cứ, lộ nội bộ, nói đã đặt lịch khi chưa đặt, sai bảo hành, sai freeship, hỏi lại điều đã biết…) và luật chính sách `core/assist/commitments.py` (giảm giá ngoài chương trình, COD, đổi trả, hoàn tiền, giờ hẹn…) kèm mã mục và trích đoạn. Không gọi model.

## Feedback

Mỗi lượt ghi `copilot: {suggested, edited, author}`: gợi ý được dùng nguyên văn, bị sửa hay bị bỏ. Nút 👍 / 👎 hiện có vẫn dùng. Đây là nguồn feedback "nhân viên trên từng gợi ý" mà đề nêu ở C.5.

## Việc và tiêu chí xong

- [x] Node `confirm` + `build_graph(copilot=True)`
- [x] Hàm trong `CallAgent` và route gateway
- [x] UI: công tắc, thẻ gợi ý, duyệt thao tác, cảnh báo
- [x] Test (`tests/test_copilot.py`, `tests/test_gateway_copilot.py`) bằng model giả: gợi ý không gửi gì cho khách; `order__create` dừng chờ và **chưa có đơn** cho tới khi duyệt; không duyệt thì không có đơn; sửa rồi gửi thì lịch sử giữ câu đã sửa và kết quả tool; câu sai giá bị 422; quay về tự động vẫn chạy
- [x] Test cũ của luồng tự động không đổi; `ruff`, `pnpm lint`, `pnpm build` sạch
- [x] Thử trên trình duyệt với model thật: hỏi giá → sửa câu sai chính sách (3 cảnh báo, chặn Gửi) → soạn lại → gửi; hẹn gọi lại → duyệt → gửi
- [ ] Thử thêm luồng chốt đơn bằng model thật

## Chưa làm ở bản đầu

Nhân viên sửa tham số thao tác ngay trên thẻ (tạm thời: không duyệt kèm lý do để agent làm lại); copilot cho voice; nhiều gợi ý song song; nhân viên nhắn thêm khi khách chưa nói; báo cáo tỉ lệ dùng gợi ý theo nhân viên.
