# Refactor để đóng gói Alomi

| Khu vực | Thay đổi trong code | Giữ nguyên |
|---|---|---|
| Gateway | Tách bootstrap, router, lifecycle, chat và callback voice trong `gateway/calls/` | Entry point cũ, schema, cookie, SSE và WebSocket |
| API | `infra/application_api/handler.py` chạy độc lập | Đăng nhập, đọc danh sách qua PostgreSQL |
| Runtime | `infra/agent_runtime/main.py`, một worker, thêm `/ping`, `/ws` | Registry, agent, integrations, C.5 cùng tiến trình |
| Provider | `config/providers.py`, `adapters/factory.py`, các Protocol trong `core/` | Factory LLM cũ và cấu hình theo vai trò |
| Âm thanh | Whisper và VieNeu chạy riêng. Gọi qua HTTP hoặc SDK Lambda | Model, chuẩn WAV, PCM, bộ lọc và cache lời thoại |
| RAG | Tách transport, index store, object store | Qdrant Server, BM25, ColBERT, BGE-M3 và quy tắc sau xếp hạng |
| CI/CD | Dockerfile theo workload, Compose, test contract, release thủ công | Không tạo AWS tự động, không đổi schema nghiệp vụ |

## Cách review

- [Hướng dẫn vận hành](../../../infra/README.md) có lệnh chạy, biến môi trường, rollback và cách kiểm tra.
- [Luồng code](code-flow.md) giải thích phần chạy ở API, runtime, MCP, RAG và indexer.
- [Test adapter](../../../tests/test_deployment_adapters.py) so sánh tập route, payload, thứ hạng, ETag giả lập, reload và rollback.
- [Tiến độ](../../plan-tracking/aws-v3.md) tách việc đã kiểm tra và phần cần quyết định.

## Phần còn phải triển khai trước production

1. Kiểm thử [hai kênh cùng phiên](code-flow.md#cuộc-gọi-trên-aws) trên AgentCore. Code cấp URL và điều khiển đã có trong `infra/`. Dùng [quy trình staging](../../../infra/aws/README.md).
2. Cấu hình Neon Free PostgreSQL 17 qua TLS cho API và runtime. Kiểm thử pool khi nhiều phiên chạy đồng thời, kết nối lại sau khi nghỉ và đọc lại checkpoint. Giữ nguyên schema nghiệp vụ.
3. Chốt vùng, quyền từng workload, phân phối model vào Lambda, timeout, dung lượng /tmp, giới hạn payload và ngân sách thử tải. HTTP quản trị, công cụ reindex và dữ liệu ghi âm phải có giới hạn truy cập.
4. Thử trên staging với dữ liệu được phép dùng. Đo chất lượng RAG và độ trễ voice trước khi đưa traffic thật. Không mở public cổng RAG, ASR hoặc TTS.
