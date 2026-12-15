# Quản lý Alomi bằng Terraform

[Workflow GitHub](../../.github/workflows/deploy-aws.yml) · [Các bước phát hành](../aws/README.md) · [Thiết kế](../../docs/architecture/aws/README.md)

| Thư mục | Khi chạy | Tài nguyên |
|---|---|---|
| [bootstrap](bootstrap/main.tf) | Một lần nếu chưa có bucket state | S3 lưu state, mã hóa, versioning và chặn public |
| [foundation](foundation/main.tf) | Trước khi CI đẩy image, hoặc khi thay đổi hạ tầng nền | 5 ECR repo có tag bất biến, S3 ứng dụng, IAM, CloudWatch log groups, HTTP API và stage |
| [services](services/main.tf) | Sau khi ECR có đủ image | 5 Lambda, alias, quyền theo workload, AgentCore, tích hợp và route HTTP API |
| [modules/lambda](modules/lambda/main.tf) | Dùng lại trong services | Lambda amd64 theo digest, phiên bản và alias |

## Khởi tạo state

Dùng Terraform 1.17.3 như CI, AWS CLI và một AWS profile được phép tạo bucket. Chạy PowerShell từ gốc repo sau khi kiểm tra đúng tài khoản. Các lệnh apply sau đây tạo tài nguyên thật.

```powershell
$env:AWS_REGION = "ap-southeast-1"
$env:TF_VAR_region = $env:AWS_REGION
$env:TF_VAR_account_id = aws sts get-caller-identity --query Account --output text
terraform -chdir=infra/terraform/bootstrap init -lockfile=readonly
terraform -chdir=infra/terraform/bootstrap plan -out=bootstrap.tfplan
terraform -chdir=infra/terraform/bootstrap apply bootstrap.tfplan
terraform -chdir=infra/terraform/bootstrap output -raw state_bucket
```

Giữ bản sao an toàn của state bootstrap cục bộ. Bootstrap mặc định quản lý bucket `alomi-tfstate-<account>-<region>`. Nếu đã có bucket riêng được bảo vệ tương đương, bỏ qua bootstrap và đặt biến GitHub `TF_STATE_BUCKET` bằng tên bucket có sẵn. Không lưu state hoặc plan vào Git.

## State của từng môi trường

[Script Terraform](../scripts/terraform.sh) kiểm tra tài khoản AWS, chủ bucket và hậu tố môi trường trước khi khởi tạo S3 backend. Mỗi thư mục có state và khóa ghi riêng. Ví dụ với staging

```text
alomi-staging/foundation/terraform.tfstate
alomi-staging/services/terraform.tfstate
```

Cấp quyền đọc danh sách bucket, đọc và ghi từng state, tạo, đọc và xóa tệp khóa `.tflock`. Giới hạn quyền theo prefix của từng môi trường. Không dùng chung state giữa staging và production. GitHub Actions chạy tuần tự theo môi trường.

Script truyền output JSON của foundation vào services. Terraform kiểm tra lại account, region, prefix và stage. Mật khẩu, JWT và khóa model chỉ do ứng dụng lấy từ Secrets Manager. Terraform chỉ tham chiếu ARN.

## Kiểm tra offline

```powershell
terraform fmt -recursive -check infra/terraform
foreach ($root in @("bootstrap", "foundation", "services")) {
  terraform "-chdir=infra/terraform/$root" init -backend=false -input=false -lockfile=readonly
  terraform "-chdir=infra/terraform/$root" validate
  terraform "-chdir=infra/terraform/$root" test
}
```

Các test dùng AWS provider mô phỏng. Nếu đã từng tạo tài nguyên bằng công cụ khác, kiểm kê và import đúng state trước khi apply. Không chạy hai công cụ quản lý cùng tài nguyên. Đổi prefix sẽ chọn state mới, có thể tạo thêm tài nguyên tính phí.
