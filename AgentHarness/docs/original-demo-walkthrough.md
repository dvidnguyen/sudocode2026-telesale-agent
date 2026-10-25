# Ghi chú demo trước refactor

Các ghi chú sau được giữ từ graph.py cũ; MCP và fake generate trong mô tả này đã được thay thế.

```python
        # normalize Chuyển ngân sách 5tr thành ngân sách 5000000
        # input_guardrail Kiểm tra và che thông tin nhạy cảm; text này không có PII cần che
        # identify Gọi CRM qua MCP bằng fb.hoa.479, tìm được khách C001, tên Hoa
        # brief Đọc memory mock và dựng Call Brief; lúc này chưa có phiên trước
        # router Thấy câu hỏi có “giá”, chọn route pricing
        # orchestrator Gọi FakeLLM để quyết định hành động tiếp theo
        # execute_tools Thực thi yêu cầu tra giá qua MCP
        # orchestrator lần hai Nhận kết quả tool và dựng lời đáp
        # generate Lấy câu trả lời nháp đã có
        # output_guardrail Đối chiếu giá trong câu trả lời với evidence
        # write_memory Lưu facts mới
        # write_trace Ghi log theo schema BTC
```
