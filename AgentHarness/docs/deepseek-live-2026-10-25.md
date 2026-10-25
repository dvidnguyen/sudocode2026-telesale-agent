# DeepSeek thật — smoke test 25/10/2026

## Cấu hình

- Provider `deepseek`, LangChain ChatOpenAI qua endpoint chính thức `https://api.deepseek.com`.
- Model mặc định `deepseek-flash`, `thinking.type=disabled`, temperature 0.3, max output 1200 tokens, không tự retry.
- Credential: `DEEPSEEK_API_KEY` hoặc alias `DeepseekKey`; bootstrap đọc `.env` repo root sau cấu hình riêng của harness. Key không được đưa vào state, trace hoặc report.
- Cấu hình local `AgentHarness/.env` đã chọn DeepSeek; không thay key trong root `.env`.

Chọn Flash vì chi phí thấp hơn Pro và hỗ trợ tools theo [bảng model/giá chính thức](https://api-docs.deepseek.com/quick_start/pricing/). Tắt thinking theo [hướng dẫn tool calling](https://api-docs.deepseek.com/guides/tool_calls/) để thử các lượt ngắn; đây không phải cam kết model nào có latency thấp nhất.

## Kết quả gọi API thật

Preflight trả `OK`, content token đầu khoảng 848 ms.

| Lượt harness | Kết quả | Tools/evidence | Thời gian trả lời đã duyệt |
| --- | --- | --- | ---: |
| Facebook, hỏi giá SKU-AP-X | ok; giá 4.890.000đ | catalog.search + pricing.get_quote | 2006 ms |
| Hotline, khách quay lại | ok; nhận chị Hoa, tiếp tục SKU-AP-X | inventory.check + pricing.get_quote trong bước freshness | 1102 ms |

Hai lượt dùng tổng cộng 3 model calls, 7.273 input tokens và 370 output tokens. Ước tính $0,001313 theo giá thấp điểm và giả định toàn bộ input cache miss; đây không phải số dư/bill được truy vấn từ tài khoản. Chưa gồm preflight. Hôm thử là Chủ nhật, nằm ngoài giờ cao điểm theo bảng giá lúc kiểm tra.

Raw responses đã xử lý PII, trace và diagnostics nằm trong `outputs/deepseek-2026-10-25/live/`. `summary.json` có tổng usage và phép ước tính chi phí. Hai lượt là smoke test, không đủ đánh giá p95 hoặc TSR toàn bộ benchmark.

## Chạy

```powershell
.venv/Scripts/python.exe -m AgentHarness --provider deepseek --preflight
.venv/Scripts/python.exe -m AgentHarness --provider deepseek --text 'Giá SKU-AP-X bao nhiêu?'
$env:HARNESS_PROVIDER='deepseek'
.venv/Scripts/python.exe -m AgentHarness.apps.api.main
```

Nếu API cũ đang chạy thì khởi động lại để nạp provider mới; OpenAPI vẫn ở `/docs`.

## Phạm vi

LLM trong các lượt trên là DeepSeek thật. Memory/RAG vẫn mock, commerce vẫn BTC mock tools. Tại thời điểm smoke test, bốn lỗi review còn tồn tại. Cleanup sau đó đã sửa và thêm regression tests cho cả bốn; chưa chạy lại benchmark model thật sau cleanup.

Offline suite sau thêm provider: 61 tests + 128 subtests đạt. Test provider dùng HTTP fixture để kiểm endpoint, alias key, thinking disabled, streaming và tool schema mà không gọi mạng trong suite.
