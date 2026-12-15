# Alomi trên AWS · Plan v3

[File draw.io](alomi-aws.drawio) · [Luồng code](code-flow.md) · [Phạm vi refactor](refactor.md) · [Chạy Docker](../../../infra/README.md)

![Kiến trúc đích trên AWS](alomi-aws.png)

[Terraform](../../../infra/terraform/README.md) quản lý hạ tầng. [Quy trình phát hành](../../../infra/aws/README.md) tạo ECR, S3, IAM và HTTP API trước, sau đó CI đẩy image và Terraform triển khai dịch vụ theo digest.

**Thiết kế demo đã chốt ngày 16/12/2026.** PostgreSQL 17 trên Neon Free, HTTP qua backend và WebSocket trực tiếp đến cùng phiên AgentCore. Đã có adapter, [mẫu hạ tầng và quy trình staging](../../../infra/aws/README.md). Các kiểm thử hiện tại chạy local. Chưa triển khai trên tài khoản AWS hay đo trên Neon.

| Thành phần | Docker | Đích AWS |
|---|---|---|
| Giao diện | Next.js cổng 3000 | Amplify Hosting, chờ cấu hình endpoint công khai |
| Đăng nhập, danh sách khách và lịch gọi | Application API cổng 8000 | API Gateway HTTP API → Lambda qua Mangum |
| Điều khiển cuộc gọi | HTTP đến runtime cổng 8080 | API Gateway → Lambda xác thực và gọi AgentCore với cùng `runtimeSessionId` |
| Âm thanh | WebSocket đến runtime cổng 8080 | Trình duyệt ↔ AgentCore qua WSS với URL ký ngắn hạn do backend cấp |
| Agent, chat, C.5, MCP | FastAPI một worker cổng 8080 | Bedrock AgentCore Runtime. Còn phải kiểm thử các route ngoài cuộc gọi và luồng SSE |
| ASR | whisper.cpp cổng 8012 | Lambda chạy whisper.cpp với Whisper Large V3 Turbo |
| TTS | VieNeu-TTS ONNX CPU cổng 8011 | Lambda Web Adapter, phản hồi PCM dạng stream |
| Tìm kiếm | RAG HTTP cổng 8013 | Lambda RAG, BGE-M3 và Qdrant Local trong RAM |
| Lập chỉ mục | Dùng chung tiến trình RAG local | Lambda Indexer dùng cùng image, handler và quyền ghi riêng |
| Chỉ mục, tài liệu C.5 và file ghi âm | Volume riêng | S3 với prefix và quyền riêng |
| Dữ liệu nghiệp vụ, bộ nhớ và checkpoint | PostgreSQL 17 trong Docker | Neon Free, PostgreSQL 17 qua TLS, dùng chung cho API và runtime |

## Ranh giới đã chốt

AgentCore chạy code của dự án. [LLM factory](../../../core/llm/factory.py) tiếp tục gọi OpenAI, DeepSeek hoặc vLLM. Không bắt buộc gọi model Bedrock. Không tích hợp điện thoại thật.

Mỗi cuộc gọi có một phiên AgentCore. Lệnh mở cuộc gọi, nhận máy, chuyển lượt, ngắt lời và kết thúc vẫn đi qua HTTP. WebSocket mang PCM và sự kiện âm thanh. Backend kiểm tra quyền trước khi chuyển lệnh hoặc cấp URL. [Luồng triển khai và tiêu chí kiểm thử](code-flow.md#cuộc-gọi-trên-aws) mô tả cách ghép phiên. Docker giữ nguyên giao thức hiện tại.

Neon quản lý DB bên ngoài tài khoản AWS của dự án. Bỏ VPC, subnet và ENI minh họa cho phương án tự đặt DB trong mạng riêng. Cần kiểm tra đường kết nối TLS từ Lambda và AgentCore, giới hạn tổng số kết nối và khả năng kết nối lại sau khi DB tạm dừng. Giữ nguyên schema và checkpoint PostgreSQL. Chỉ mục RAG lưu ở S3.

## Lưu trữ và chi phí

[Neon Free](https://neon.com/pricing) có hạn mức theo dự án. Tại thời điểm chốt, gói gồm 100 CU-giờ/tháng, 1 GB lưu trữ và 5 GB dữ liệu truyền ra. Dùng dữ liệu demo và theo dõi cả ba chỉ số khi thử tải 100 cuộc/ngày. Credit AWS không chi trả hóa đơn Neon. Việc nâng gói cần duyệt riêng.

S3 lưu phiên bản index bất biến. Lambda RAG đọc con trỏ hiện hành rồi nạp index vào RAM khi khởi động hoặc đổi phiên bản. Truy vấn vẫn cần BGE-M3 để mã hóa câu hỏi. Không chạy BGE-M3 trong runtime agent khi chọn HTTP hoặc Lambda. Mỗi môi trường Lambda có cache riêng.

Phần tốn tài nguyên cần đo trên staging gồm tải model, bộ nhớ đỉnh lúc đổi index, thời gian đến âm thanh đầu tiên, lượng token và số lượt ASR/TTS mỗi cuộc. Chưa có cơ sở dùng các ước tính chi phí của phương án DynamoDB cho bản này.
