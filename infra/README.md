# Vận hành Alomi

Tất cả lệnh chạy tại thư mục gốc. `compose.yaml`, `harness-api` và script dev cũ vẫn dùng được. Bản Docker đầy đủ có một cổng host tại [localhost:3000](http://localhost:3000).

## Chạy Docker

1. Dùng Docker Desktop ở chế độ Linux containers, CPU x86-64 và Compose v2 hỗ trợ `env_file.required` cùng `depends_on.required`. Cần Internet cho lần build và tải model đầu. Dành đủ bộ nhớ cho ba model chạy đồng thời. BGE-M3 có thể tải nhiều định dạng trọng số vào cache.
2. So sánh [mẫu Docker](env/docker.env.example) với `.env` gốc. Giữ khóa cũ. Đặt `HARNESS_PROVIDER` khớp khóa đã điền. Kiểm tra cả provider của observer nếu đã cấu hình. Đặt `AUTH_JWT_SECRET` ngẫu nhiên từ 32 ký tự. Mặc định Compose chỉ dành cho máy cá nhân, xác thực tắt và secret dự phòng dùng cho dev. Chỉ agent-runtime đọc toàn bộ `.env`. Chạy từ gốc để Compose đọc đúng file. Không đưa khóa vào image. Nếu muốn chọn provider tạm thời trong PowerShell, đặt `$env:HARNESS_PROVIDER="deepseek"` trước khi chạy Compose. Khóa tương ứng vẫn lấy từ `.env`.
3. Chạy lệnh sau. Trong Git Bash có thể chạy `bash infra/scripts/start-local.sh`.

```sh
docker compose -f infra/compose/compose.local.yaml up -d --build --wait
docker compose -f infra/compose/compose.local.yaml ps
docker compose -f infra/compose/compose.local.yaml logs -f rag asr tts
```

Mỗi lần khởi động, API và runtime khởi tạo schema còn thiếu. RAG chỉ lập index khi chưa có. Index, cache model, documents, recordings và PostgreSQL sử dụng volume riêng. `docker compose -f infra/compose/compose.local.yaml down` giữ các volume. Không thêm `-v` nếu muốn giữ dữ liệu.

`bash infra/scripts/init-data.sh` khởi tạo trước DB và index. `bash infra/scripts/smoke-test.sh` gọi API và runtime qua Next.js, không gọi LLM. Dùng UI ở chế độ server để thử stream PCM. Cổng ASR, TTS, RAG, API và PostgreSQL không xuất ra host.

### Kiểm tra với khóa giả

Chạy project Compose riêng. Overlay sau loại bỏ file môi trường của runtime. Model công khai vẫn cần tải nếu máy chưa có cache. Không dùng cấu hình này để chat với LLM thật.

```sh
docker compose -p alomi-verify -f infra/compose/compose.local.yaml -f infra/compose/compose.offline.yaml up -d --build --wait
docker compose -p alomi-verify -f infra/compose/compose.local.yaml exec -T agent-runtime python - < infra/scripts/verify_runtime.py
docker compose -p alomi-verify -f infra/compose/compose.local.yaml exec -T agent-runtime python - < infra/scripts/verify_models.py
docker compose -p alomi-verify -f infra/compose/compose.local.yaml -f infra/compose/compose.offline.yaml down
```

`verify_runtime.py` tạo cuộc gọi thử, gửi frame im lặng và kiểm tra WebSocket. Chỉ chạy trong project test. Các test PostgreSQL sử dụng DB tạm trong [compose.test.yaml](compose/compose.test.yaml). Đặt `HARNESS_POSTGRES_URI` và `C5_TEST_POSTGRES_URI` về `postgresql://postgres:isolated@127.0.0.1:55439/postgres` khi chạy test, không dùng URI của hệ thống thật.

### Chuyển provider

- [Mẫu dev](env/local.env.example) giữ Qdrant Server và ASR theo `ASR_BACKEND`. Nếu muốn dùng file ngoài Docker, đặt `VECTOR_STORE_PROVIDER=qdrant_local`, `INDEX_STORAGE_PROVIDER=filesystem` và `INDEX_STORAGE_PATH`. Chạy `python -m core.knowledge.sparse_colbert.impl.indexer --no-report` với các biến đã export vào shell và môi trường có extra `rag`.
- Docker dùng `qdrant_local` mặc định. Đặt `VECTOR_STORE_PROVIDER=qdrant_server` và thêm `--profile qdrant` trước `up` nếu cần server. Hai kho độc lập, không tự sync dữ liệu. Khi tạo kho mới từ image, corpus là bản trong image. Nếu C.5 đã thay đổi, cần xuất lại corpus hiện tại trước khi dùng kho mới.
- `HARNESS_RAG_VIA=mcp|inproc` giữ hai đường agent cũ. `RAG_TRANSPORT=inprocess|http|lambda` đặt phía thực thi. ASR có `local|http|lambda`, TTS có `http|lambda`. Docker dùng HTTP nội bộ. `VOICE_RECORD=false` mặc định. Với filesystem dev, giữ `VOICE_RECORD_DIR` nếu không đặt `RECORDING_STORAGE_PATH`.
- [Mẫu AWS](env/aws.env.example) chia biến theo workload. Prefix tài liệu dùng `published.json` chứa Markdown đã duyệt và case regression. Dùng cây làm việc riêng cho runtime khi bật kho ngoài vì khởi động sẽ khôi phục cây này từ kho. Không trỏ vào checkout dev có thay đổi chưa lưu.

### Rollback chỉ mục

Ghi lại nội dung `current.json` của phiên bản tốt gồm `version` và `sha256`. Sau khi kiểm tra tài liệu tương ứng, chạy lệnh dưới đây trong môi trường có quyền ghi index. CLI xác minh manifest và từng tệp, nạp thử rồi đổi con trỏ bằng điều kiện phiên bản. Không khôi phục PostgreSQL hay tài liệu khi chỉ rollback vector.

```sh
docker compose -f infra/compose/compose.local.yaml exec rag python -m infra.rag.rollback VERSION SHA256
```

## AWS và CI/CD

**Triển khai mới** theo [hướng dẫn Terraform](terraform/README.md) và [thứ tự phát hành](aws/README.md). Phần hạ tầng nền chạy trước khi đẩy image. Terraform quản lý các phiên bản dịch vụ và alias.

`bash infra/scripts/build-images.sh` build tại máy. Có thể truyền từng tên `application_api agent_runtime asr tts rag web`. RAG và Indexer dùng cùng image. CMD lần lượt là `infra.rag.handler.handler` và `infra.rag.indexer.handler`. Lambda ASR dùng `infra.asr.handler.handler`, API dùng `infra.application_api.handler.handler`. TTS dùng [Lambda Web Adapter](https://github.com/aws/aws-lambda-web-adapter) với response streaming. Cần kiểm thử framing và timeout trên AWS trước khi đưa vào sử dụng.

- PR chạy lint, test contract, kiểm tra Compose và build web hoặc runtime/API theo thay đổi. Chạy thủ công **Container checks** để build thêm các model và thử stack. Runner cần đủ dung lượng đĩa và RAM.
- **AWS Terraform release** chạy thủ công. Dùng `foundation-plan` và `foundation-apply` trước lần phát hành đầu. `publish` kiểm tra ECR rồi build cả năm image. `services-plan` và `services-apply` dùng digest theo cùng Git SHA.
- Chạy `bootstrap-index` cho kho mới rồi `verify` và `verify-session` trên staging. Cấu hình kết nối Amplify, GitHub OIDC, Secrets Manager và Neon theo [hướng dẫn](aws/README.md).
- Trước AWS cần chuẩn bị cache trọng số hoặc đóng model vào image sau khi đo kích thước. Lambda mặc định chưa có cache, cần cấu hình dung lượng `/tmp`, bộ nhớ, quyền và timeout phù hợp. Kiểm tra kích thước WAV base64 và tập chunks trước khi gọi Lambda. Độ trễ cold start có thể vượt timeout retrieval đang giữ nguyên. [Kiến trúc và các quyết định còn mở](../docs/architecture/aws/README.md).
