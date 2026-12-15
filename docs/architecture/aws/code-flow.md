# Luồng code sau refactor

## Một cuộc gọi Docker

1. Trình duyệt gọi `/api/gw/*`. [Next.js](../../../ui/next.config.ts) chuyển `auth/*`, `customers`, `callbacks`, `health` sang API. Các đường còn lại đi runtime, kể cả chi tiết khách, lịch sử và xóa bộ nhớ.
2. [Bootstrap](../../../gateway/bootstrap.py) nạp cấu hình PostgreSQL, model theo vai trò, MCP và agent. Mỗi tiến trình có một registry phiên. [Gateway cũ](../../../gateway/api.py) vẫn gộp tất cả route cho `harness-api`.
3. `POST /calls` qua [lifecycle](../../../gateway/calls/lifecycle.py) mở cuộc gọi và lưu trạng thái đầu. [Chat](../../../gateway/calls/chat.py) giữ SSE. Voice vẫn hỗ trợ WAV và WebSocket.
4. Với voice server, `/calls/{id}/voice/stream` và `/ws?session_id={id}` cùng kiểm tra cookie, session và sample rate. StreamSession giữ DFN3, Silero và endpointer. VoiceRuntime gọi ASR rồi chuyển văn bản cho CallAgent, gọi TTS và trả PCM từng phần. Pickup, barge, interject, end vẫn dùng HTTP. Không đổi VAD mặc định trên trình duyệt.
5. [CallAgent](../../../app.py) dùng graph, tool, bộ nhớ, judge và prompt cũ. Khi kết thúc, lifecycle giữ xử lý xóa dữ liệu, usage, C.5 và tổng kết. File ghi âm chỉ được tạo khi bật `VOICE_RECORD`.

## Cuộc gọi trên AWS

**Đã có code, chờ kiểm thử staging.** Docker tiếp tục dùng các route ở trên. Chỉ bật các adapter sau khi đặt `DEPLOYMENT_MODE=aws`.

- [Lambda API](../../../infra/application_api/agentcore.py) dùng một UUID làm cả mã cuộc gọi và mã phiên AWS. Bảng kỹ thuật `agentcore_calls` lưu người sở hữu, ARN, qualifier, thời điểm mở và trạng thái đóng. API tạo bảng khi khởi động lần đầu, giữ nguyên các bảng nghiệp vụ.
- [Runtime](../../../infra/agent_runtime/invocations.py) tiếp nhận HTTP ở `/invocations`, kiểm tra mã phiên và JWT rồi chuyển vào router FastAPI có sẵn. [ServerMic](../../../ui/lib/voice/stream.ts) gọi `POST /calls/{id}/voice/ws-url` để lấy URL ký 60 giây khi mở mic.
- **Giới hạn**. Các phản hồi HTTP gồm cả SSE được gom vào một kết quả trước khi trả về. Chat vẫn nhận khung SSE nhưng mất hiệu ứng stream từng token qua đường này. Đường WSS truyền sự kiện và PCM trực tiếp. Kích thước mỗi chiều qua adapter HTTP tối đa 4.000.000 byte trước base64. Lambda API cấu hình 30 giây. Cần đo lượt chat, pickup và kết thúc chậm trên staging.

1. Trình duyệt gửi `POST /calls` qua API Gateway. Application API xác thực người dùng, cấp một `runtimeSessionId` riêng cho cuộc gọi (ví dụ UUID 36 ký tự) và gọi `InvokeAgentRuntime`. Adapter HTTP tại `/invocations` chuyển lệnh cho lifecycle hiện có.
2. Sau khi mở thành công, backend phải tra được quan hệ giữa người dùng, mã cuộc gọi của ứng dụng và `runtimeSessionId` qua nhiều lần chạy Lambda. Không dùng biến toàn cục trong Lambda hoặc tin mã phiên do trình duyệt tự cung cấp. Dùng cùng runtime và cùng phiên bản triển khai cho cả hai kênh.
3. Backend cấp URL WSS ký ngắn hạn cho phiên đã mở. Trình duyệt nối trực tiếp tới AgentCore. Adapter `/ws` ánh xạ phiên AWS đã xác thực về cuộc gọi đang mở, rồi chuyển PCM và sự kiện cho VoiceRuntime. Cookie của ứng dụng chỉ dùng ở backend. Không gửi khóa AWS cho trình duyệt hay ghi URL ký vào log.
4. Pickup, turn, barge, interject và end tiếp tục đi qua HTTP. Backend kiểm tra chủ cuộc gọi rồi dùng lại `runtimeSessionId`. Khi mất kết nối, chỉ cấp lại URL cho cuộc gọi còn hoạt động. Nếu runtime mất trạng thái trong RAM, báo phiên đã mất và tránh tạo cuộc gọi thứ hai.
5. Khi kết thúc, xử lý tổng kết theo lifecycle hiện có, đóng luồng âm thanh và từ chối lệnh hoặc kết nối lại cho cuộc gọi đã đóng.

**Kiểm thử bắt buộc trên staging** gồm hai người dùng gọi song song, từ chối truy cập chéo, ngắt lời và kết thúc qua HTTP khi WSS đang truyền PCM, kết nối lại sau mất mạng, URL hết hạn và lặp lệnh kết thúc. Xác nhận đúng phiên bằng mã tương quan ở cả hai kênh. Kiểm tra riêng phản hồi SSE của chat và các route C.5.

Tham khảo [quy tắc phiên AgentCore](https://docs.aws.amazon.com/bedrock-agentcore/latest/devguide/runtime-sessions.html) và [WebSocket với URL ký trước](https://docs.aws.amazon.com/bedrock-agentcore/latest/devguide/runtime-get-started-websocket.html).

## Tra cứu

```text
CallAgent → Retriever
             ├─ HARNESS_RAG_VIA=mcp → KnowledgeProxy → mcp-knowledge
             └─ HARNESS_RAG_VIA=inproc → QdrantRetriever trực tiếp
                                          ↓
             QdrantRetriever → RAG_TRANSPORT → SparseColBERT
                      ↑             inprocess | HTTP | Lambda
                      │             BGE-M3 → BM25 → ColBERT MaxSim
                      └──── hàng thô, điểm và thứ hạng
```

`HARNESS_RAG_VIA` chọn biên MCP. `RAG_TRANSPORT` chọn nơi tính embedding và search. Metadata, quy tắc ẩn nội bộ, chính sách cũ, sửa văn bản, ngưỡng điểm và top-k vẫn ở [retriever](../../../core/knowledge/retriever.py). Công cụ reindex dành cho quản trị. Không thêm tool cho LLM.

## Từ C.5 tới bản index mới

- Duyệt, sửa hoặc gỡ tài liệu dùng quy trình hiện tại. C.5 tạo lại chunks, ghi bản tài liệu và ca regression vào `published.json` nếu bật kho ngoài, cập nhật metadata rồi gọi reindex. MCP đọc file chunks do gateway cùng container tạo và gửi toàn bộ chunks cho RAG qua HTTP hoặc Lambda.
- [Indexer](../../../core/knowledge/sparse_colbert/impl/indexer.py) mã hóa corpus. Với `qdrant_server`, hành vi thay collection cũ giữ nguyên. Với `qdrant_local`, một phiên bản có `chunks.jsonl`, `dense.npy`, `bm25.npz`, `sparse.npz`, `colbert.npz` và `manifest.json`.
- [Snapshots](../../../adapters/vector/index_snapshot.py) lưu model, giới hạn token, độ dài BM25, số điểm và SHA-256. Dữ liệu số dùng offsets, không pickle. Index mới phải đọc lại thành công, dựng Qdrant RAM và đủ điểm mới được đổi `current.json`. Filesystem dùng khóa và replace, S3 dùng điều kiện ETag. Hai publisher cùng xuất phát từ một revision chỉ có một lần ghi thành công.
- Worker kiểm tra revision mỗi lần tra. Nếu reload lỗi, worker ấm tiếp tục bản đã nạp và ghi log. Worker lạnh báo lỗi khi không có bản hợp lệ. Không tự xóa index lỗi hoặc tự chuyển provider.

**Giới hạn vận hành** — Tài liệu, PostgreSQL và index không cùng một transaction. Nếu reindex thất bại sau khi lưu tài liệu, đối chiếu lại trạng thái C.5 và index trước khi retry. Chỉ chạy một writer C.5. Chưa đồng bộ nhiều registry hay nhiều bản cây tài liệu đang hoạt động. Snapshot không tự di chuyển dữ liệu từ Qdrant Server.
