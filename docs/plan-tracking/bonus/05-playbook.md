# 5. Bộ nhớ Playbook

> Đề: "Tầng bộ nhớ Playbook: tự đúc kết cách xử lý phản đối hiệu quả theo từng persona." Trạng thái: **ở nhánh** `feat/bonus-assist`, chưa vào `main`. Khác với `config/playbook.md` trên `main`: file đó là luật viết tay.

## Đã có ở nhánh

1. **Ca:** mỗi lượt khách phản đối + câu agent trả lời thành một ca; ghi cuộc đó có chốt đơn hay hẹn được giờ. Nguồn: cuộc thật hoặc phần dev của `data/dev` (92 ca).
2. **Persona** suy ra bằng luật từ chính cuộc gọi, không đọc nhãn chấm điểm (đúng 67/88 phiên, 76%).
3. **Đúc kết:** nhóm có từ 3 ca và ít nhất 1 ca hiệu quả sinh một bài học (cách nói, nên, tránh, câu ví dụ). Câu ví dụ được kiểm theo [mục 6](06-canh-bao-cam-ket.md).
4. **Người duyệt** rồi mới dùng; câu ví dụ sai chính sách thì không duyệt được.
5. **Vào prompt** khi bật công tắc (mặc định tắt); bài học ở cuối prompt nên phần đầu được cache không đổi.

Tài liệu gốc: `feat/bonus-assist:docs/assist/04-bo-nho-playbook.md`.

## Việc chuyển sang `main`

- [ ] `core/playbook/` và `core/assist/signals.py`, `commitments.py`, `policy.py` (phần dùng chung); đổi import `core.loop` → `core.agent`, `core.btc_tools` → `core.btc.mock_tools`
- [ ] Thêm `playbook_note` vào state, ghép vào đuôi prompt (`core/agent/nodes.py: _prompt`), công tắc ở `core/llm/runtime.py`
- [ ] Nối `end_call` để lấy ca từ cuộc thật; route `gateway/playbook_routes.py`; trang Bộ nhớ Playbook
- [ ] Test của nhánh chạy lại xanh
- [ ] **Đo bật / tắt** trên tập sửa; chưa từng đo

## Hạn chế phải nói

Ca từ dev là mô phỏng: nhóm "hỏi người nhà" có 34/34 ca đều được tính hiệu quả, nên không có gì để so sánh. Nên đúc kết lại từ cuộc thật. Chưa ghi bài nào được dùng ở lượt nào vào trace.

**Xong khi:** một bài học được duyệt, đi vào prompt, có số bật / tắt kèm lệnh; tắt công tắc thì prompt y như cũ (có test). Có bước đo thì dùng được luôn làm cơ chế thứ hai của C.5 M2.
