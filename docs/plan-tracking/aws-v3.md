# Plan v3 · Refactor triển khai

- [x] Giữ API và công cụ dev cũ. Tách bootstrap và logic phiên dùng chung.
- [x] Tách gói chạy trong `infra/`. Chỉ chuyển route độc lập khỏi tiến trình agent.
- [x] Adapter ASR, TTS, RAG, lưu tài liệu và ghi âm. Tái sử dụng LLM factory.
- [x] Qdrant Server và Local Mode với index filesystem hoặc S3, rollback theo checksum.
- [x] Compose, test contract, build và workflow phát hành thủ công.
- [ ] Đo hồi quy retrieval trên tập QA chuẩn, chất lượng cuộc gọi, tài nguyên và thời gian cold start AWS.
- [x] Chốt [thiết kế demo](../architecture/aws/README.md) ngày 16/12/2026. Neon Free PostgreSQL 17, HTTP qua backend và WebSocket âm thanh trực tiếp đến cùng phiên AgentCore.
- [x] Hỗ trợ URI PostgreSQL qua TLS, giới hạn pool AWS và nạp bí mật theo dịch vụ.
- [x] Chuyển lệnh HTTP, cấp URL WSS theo cuộc gọi và kiểm soát quyền bằng PostgreSQL. Giữ route Docker.
- [x] [Terraform](../../infra/terraform/README.md) cho state, ECR, S3, IAM, logs, API, runtime, ASR, TTS, RAG và Indexer. [Workflow](../../infra/aws/README.md) kiểm tra hạ tầng nền trước khi đẩy image.
- [ ] Kết nối Neon thật, kiểm tra pool, kết nối lại, checkpoint và hạn mức khi chạy thử 100 cuộc/ngày.
- [ ] [Kiểm thử hai kênh](../architecture/aws/code-flow.md#cuộc-gọi-trên-aws) trên AgentCore thật, đo tác động của việc gom phản hồi SSE.
- [ ] Thử AWS staging, duyệt chi phí và rollback trước production.

[Luồng code](../architecture/aws/code-flow.md) · [Hướng dẫn](../../infra/README.md)

## Kiểm tra sau khi chốt Neon và AgentCore

- 65 test qua trong nhóm CI chạy local, gồm [test phiên AWS](../../tests/test_agentcore.py). Test dùng PostgreSQL 17 riêng, mô phỏng AgentCore, xác thực và luồng mic. Kiểm tra chuyển lượt khi socket còn mở, ngắt lời, đóng phiên, đổi người dùng và tạo lại môi trường API.
- Docker build được Lambda API amd64 và runtime ARM64. Runtime nạp được ứng dụng trong container ARM64 giả lập. Mangum nhận event HTTP v2 với PostgreSQL 17 bật TLS, trả 200 cho health và 401 khi thiếu xác thực.
- Next.js build 18 trang với cấu hình AWS và endpoint giả. Ruff, ESLint trên phần UI thay đổi và actionlint đã qua. Chưa chạy GitHub Actions từ xa, chưa thử dịch vụ thật.
- Terraform CLI đã kiểm tra ba thư mục triển khai và sáu bài test dùng provider giả lập. Khởi tạo S3 backend thử trên máy với endpoint mô phỏng. Chưa chạy plan trên tài khoản thật.

## Biên bản chạy thử local ngày 16/12/2026

Project tạm `alomi-verify` dùng PostgreSQL và volume tách riêng, Docker có khoảng 7,57 GiB RAM. Chạy overlay offline với khóa giả, không gọi model trả phí. Đây là quan sát trên máy dev, chưa phải kết quả đo production.

| Bài thử | Kết quả |
|---|---|
| Compose, Next.js production | 7 container cùng báo healthy. Health, ping, calls, customers, callbacks và console/asr trả 200 qua proxy |
| HTTP mở cuộc gọi và WS | Cả `/ws` và URL cũ nhận frame PCM im lặng và phản hồi ping. Lần đầu bị timeout dưới tải build, chạy lại với thời gian chờ dài hơn thành công |
| Index | BGE-M3 mã hóa 100 chunks. Tạo lại container RAG nạp được snapshot trên volume. Search và đọc lại nội dung 5 ID thành công |
| Next.js → MCP → RAG | Khi máy chịu tải cao có một lần quá timeout. Lần chạy lại trả 12 ứng viên, còn 5 sau lọc, thời gian bên trong retriever 3.462 ms |
| TTS → ASR → RAG | VieNeu tạo 96.000 byte PCM cho 2 giây thoại. Whisper mất 39.208 ms, nhận sai từ đầu nhưng còn nhận ra nội dung đổi trả. RAG trả 5 hàng thô |
| Kiểm tra tùy chọn ASR | Thử riêng `ASR_CPP_AUDIO_CTX=768` với một lần tổng hợp khác cùng câu. Mất 12.254 ms nhưng đọc sai cụm “đổi trả”. Giữ nguyên mặc định |

Chưa đủ điều kiện kết luận thoại thời gian thực. Cần đo lại với nhiều mẫu và máy đủ RAM, tránh vừa build vừa đo. Không đánh đổi độ chính xác để giảm độ trễ khi chưa có đánh giá WER.

Hai test nhận diện trong `tests/test_app.py` là `test_draft_is_redone_when_identity_changes` và `test_draft_is_not_streamed_when_the_decider_may_change_the_prompt` thất bại cả trên HEAD gốc lẫn bản refactor khi chạy riêng. Không thay đổi quy tắc nhận diện. Kiểm thử S3 và Lambda ở mức contract dùng client giả lập.

## Đối chiếu bản gốc và phạm vi kiểm thử

- Bản sao cô lập chạy nhóm tests, core/knowledge, voice và MCP knowledge. Có 628 ca đạt, 4 ca thất bại, 6 lỗi thiết lập và 1 ca bỏ qua. Chạy lại các nhóm cần CSV, manifest và cache LLM trong workspace đầy đủ cùng test adapter và voice đạt 71/71. Sau khi đối chiếu theo tên, 636/639 ca đã đạt ít nhất một lần. Đây là kết quả gộp các lần chạy. Ca voice dùng tệp WAV của nhóm chưa thể chạy vì máy thiếu dữ liệu âm thanh nguồn.
- Kiểm tra Qdrant Server 1.15.4 tạm và Local Mode với hai điểm thử cho cùng thứ tự T2 → T1. Client 1.20.1 cảnh báo lệch phiên bản server. Cần kiểm tra lại cặp phiên bản trước khi chọn profile server cho production.
- Sáu Dockerfile đạt `docker build --check`. Đã build image Lambda của API và gọi trực tiếp handler Mangum bằng event HTTP v2 mô phỏng với PostgreSQL 17 tạm, nhận 200. Chưa chạy môi trường Lambda thật hoặc workflow trên GitHub.
- Đã dừng stack thử và giữ volume để có thể khởi động lại bằng `docker compose -p alomi-verify -f infra/compose/compose.local.yaml -f infra/compose/compose.offline.yaml start`. Cổng thử đã tạo là 33091, dùng khóa giả. Cổng mặc định khi tạo project mới là 3000.
