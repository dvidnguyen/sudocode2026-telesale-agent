# Phát hành Alomi lên AWS

[Kiến trúc](../../docs/architecture/aws/README.md) · [Terraform](../terraform/README.md) · [Workflow](../../.github/workflows/deploy-aws.yml) · [Biến môi trường](../env/aws.env.example)

## Chuẩn bị

- Tạo bucket state một lần theo [hướng dẫn bootstrap](../terraform/README.md), hoặc dùng bucket state hiện có.
- Dùng GitHub Environment riêng cho `staging` và `production`. Đặt biến `AWS_REGION`, `AWS_ACCOUNT_ID` và `ALOMI_PREFIX` (ví dụ `alomi-staging`). Khai báo `AWS_ROLE_ARN` trong GitHub Secrets cho role OIDC đã giới hạn theo repo, nhánh và môi trường. Role cần quyền quản lý các tài nguyên trong Terraform, chuyển các role ứng dụng và đọc ghi state tương ứng. Có thể đặt `AWS_PUBLISH_ROLE_ARN` riêng chỉ cho ECR. Bật duyệt phát hành production trong GitHub.
- Trước bước services, chuẩn bị Neon PostgreSQL 17 riêng theo môi trường và tài khoản demo theo quy trình tạo người dùng của dự án. Dùng URI trực tiếp có TLS, tối thiểu `sslmode=require`.
- Tạo hai secret JSON trong Secrets Manager cùng tài khoản và region. Secret ứng dụng chứa `HARNESS_POSTGRES_URI` và `AUTH_JWT_SECRET` dài ít nhất 32 ký tự. Secret model chứa `DEEPSEEK_API_KEY` theo mặc định. Đặt hai ARN lần lượt trong các biến GitHub `APP_SECRET_ARN` và `MODEL_SECRET_ARN`. Chỉ runtime đọc secret model. Không đưa nội dung secret vào Terraform hoặc frontend.

## Thứ tự trên GitHub Actions

Trong **AWS Terraform release**, chọn môi trường và chạy từng action thủ công. Giữ cùng commit trong suốt lần phát hành.

| Bước | Action | Kết quả |
|---|---|---|
| 1 | `foundation-plan` | Xem trước thay đổi tài nguyên nền, chưa cần image |
| 2 | `foundation-apply` | Tạo ECR, S3, IAM, log và HTTP API |
| 3 | `publish` | Kiểm tra foundation và ECR rồi build song song 5 image theo Git SHA. AgentCore dùng ARM64, Lambda dùng amd64 |
| 4 | `services-plan` | Tra đủ 5 digest theo SHA, xem thay đổi dịch vụ. RAG và Indexer dùng chung image |
| 5 | `services-apply` | Triển khai các Lambda, alias, AgentCore và route HTTP API. Lấy output `api_url` cho Amplify |
| 6 | `bootstrap-index` | Chỉ dùng khi khởi tạo kho mới. Indexer lấy corpus trong image, bỏ qua nếu đã có phiên bản |
| 7 | `verify` | Thử health, từ chối yêu cầu chưa đăng nhập và truy vấn RAG |
| 8 | `verify-session` | Chỉ staging, cần GitHub secrets `SMOKE_LOGIN` và `SMOKE_PASSWORD`. [Thử cuộc gọi](../scripts/verify_aws.py) bằng PCM im lặng, ngắt lời, kết thúc và kiểm tra từ chối cấp lại URL |

Mỗi action apply tạo lại plan rồi áp dụng đúng file plan đó trong cùng job. Plan xem trước từ lần chạy riêng có thể khác nếu có thay đổi ở giữa. Nếu chỉ đổi code, bắt đầu từ bước 3, bỏ qua bước 6 với kho đã có dữ liệu. Trước khi triển khai lại kho có tài liệu C.5 đã sửa, đối chiếu corpus đang dùng.

## Frontend và rollback

Kết nối repo và nhánh với Amplify Hosting. Dùng [amplify.yml](../../amplify.yml), `AMPLIFY_MONOREPO_APP_ROOT=ui` và `API_URL` bằng output `api_url`, không có dấu gạch chéo cuối. Amplify xác thực qua `/auth/session`. Kiểm tra đăng nhập và voice server ở `/test-console`.

Để quay lại bộ image cũ, cung cấp SHA đủ 40 ký tự ở `image_tag` cho cả `services-plan` và `services-apply`. Bước này dùng cấu hình Terraform đang chọn. Kiểm tra tương thích schema và dữ liệu trước khi áp dụng. [Rollback index](../README.md) là thao tác riêng.

## Trước production

Đo cold start, giới hạn bộ nhớ, tải model BGE-M3 và VieNeu-TTS, ASR/TTS thật, mất mạng và nhiều phiên đồng thời trên staging. Đường HTTP hiện gom SSE, RAG có timeout 5 giây từ agent. Theo dõi chi phí AWS gồm cả ECR, Secrets Manager, logs và lưu trữ, cùng hạn mức Neon và phí model bên ngoài. Kiểm thử staging có thể gọi model tính phí.
