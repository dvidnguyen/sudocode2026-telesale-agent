# Chạy dự án (bản dev): chi tiết

Các bước khởi động nằm ở `README.md`, mục **Khởi động dự án (bản dev)**; cả team chạy theo đó. File này giải thích thêm: từng biến cấu hình, script kiểm tra, cách cấu hình provider trên UI, lỗi hay gặp. Kiểm lần cuối 2026-11-16 (macOS, Python 3.12 / 3.14, Node 26, pnpm 11).

```text
Trình duyệt ──► UI Next.js :3000 ──/api/gw/*──► harness-api :8000 ──► CallAgent ──► OpenAI / DeepSeek / TypeSafe
                                                    │                   ├─ mcp-catalog, mcp-memory (subprocess stdio)
                                                    └─ Postgres :5432   └─ Qdrant :6333 (RAG chính sách, BGE-M3)
```

## Biến cấu hình

Key chỉ nằm trong `.env` và `ui/.env.local` (cả hai đã được `.gitignore`). Không commit, không dán vào chat, issue hay PR. Lỡ lộ thì rotate key ngay trên console của provider.

**`.env`** (ở gốc repo), các dòng cần chú ý. Sửa đúng dòng đã có từ `.env.example`: một biến xuất hiện hai lần thì dòng **đầu tiên** được dùng, và comment viết cùng dòng sẽ bị đọc thành giá trị (`check_env.py` cảnh báo cả hai).

| Biến | Bắt buộc khi | Ghi chú |
|---|---|---|
| `AUTH_JWT_SECRET` | luôn luôn | `openssl rand -hex 32`, chép **cùng giá trị** sang `ui/.env.local` |
| `HARNESS_PROVIDER` | luôn luôn | `openai` (mặc định của team, đã đặt trong mẫu) hoặc `deepseek`; cũng là model của bước ghi memory cuối cuộc |
| `OPENAI_API_KEY` | provider `openai`, hoặc trang Models gán vai cho model OpenAI | `OPENAI_MODEL=gpt-5.4-mini` |
| `DEEPSEEK_API_KEY` | provider `deepseek`, hoặc trang Models gán vai cho DeepSeek | |
| `TYPESAFE_API_KEY` | `HARNESS_JUDGE` khác `off` (Jev) | không có key thì để `HARNESS_JUDGE=off` |
| `HARNESS_JUDGE`, `HARNESS_JUDGE_APPROVE` | | đang dùng: `shadow` + approve `on` (chặn `handoff__transfer` khi Jev từ chối) |
| `HARNESS_RAG` | | mặc định `sparse_colbert`; `none` để tắt |
| `HARNESS_POSTGRES_URI` | luôn luôn | mẫu trong `.env.example` khớp `compose.yaml` |

**`ui/.env.local`**:

```bash
# gateway; trình duyệt không gọi thẳng, Next chuyển tiếp /api/gw/*
API_URL=http://localhost:8000
AUTH_JWT_SECRET=<giống hệt .env>
# true = bắt đăng nhập (mục Bật đăng nhập)
AUTH_REQUIRED=false
```

## Script kiểm tra `check_env.py`

```bash
.venv/bin/python scripts/check_env.py --ping
```

Script không in giá trị key nào. Nó kiểm:

- Công cụ: Python, Docker, Node, pnpm, `ui/node_modules`.
- `.env` và `ui/.env.local`: secret có và giống nhau, `API_URL` trỏ đúng gateway, `AUTH_REQUIRED` hai bên khớp nhau.
- Postgres: kết nối được không.
- Model: mỗi vai (agent, decider, observer, extractor, judge) đang dùng model nào và lấy cấu hình từ đâu (trang Models hay `.env`). Provider nào **đang được dùng** mà thiếu key thì báo ✗, kể cả provider của bước ghi memory cuối cuộc (đọc từ file `.env`).
- Key thật sự gọi được không: `--ping` gọi thử mỗi provider đang có key, chỉ liệt kê model nên không tốn token.
- RAG: đủ thư viện, Qdrant có collection `telesale_policy_sparse_colbert` đủ 99 chunk, đã tải BGE-M3 chưa.
- Tài khoản nhân sự (khi bật đăng nhập); cổng 8000 / 3000 đã có tiến trình nghe chưa (chỉ để biết).
- `.env` có biến trùng dòng hoặc comment cùng dòng (cảnh báo, chỉ in tên biến).

Có dòng ✗ thì script trả exit code 1 và in cách sửa ngay dưới dòng đó. Chỉ chạy tiếp khi script báo "Đủ điều kiện chạy".

## Smoke e2e `smoke_e2e.py`

```bash
.venv/bin/python scripts/smoke_e2e.py
```

Script đi đúng đường của trình duyệt: UI `:3000/api/gw/*` → gateway → agent. Nó mở cuộc cho khách C045 (Lâm, CRM BTC), gửi hai lượt và đọc stream, kết thúc cuộc, rồi đọc trace. Kết quả mong đợi:

```text
✓ UI http://localhost:3000 → gateway OK
✓ start_call … khách=known brief=có (48 ms)
✓ lượt: TTFT … ms, tổng … ms, tool ['catalog__search', 'pricing__get_quote'], route chinh_sach_thong_so
✓ lượt: TTFT … ms, tổng … ms, tool -, route hen_goi_lai
✓ end_call outcome=hen_goi_lai writes=5 summary_ok=True
✓ trace 2 lượt
```

Mỗi lần chạy ghi thêm một cuộc vào memory của C045. Muốn thử khách mới thì thêm `--phone 0900000123`; khách mới không được ghi memory, đúng thiết kế. Bật đăng nhập thì thêm `--login <username>`, script sẽ hỏi mật khẩu.

## Dùng trên UI

- **Hội thoại** (`/conversations`): nút Cuộc mới (hoặc ⌘K → Cuộc gọi mới), nhập SĐT. Có thể thử ba cuộc demo C.6:
  1. `0984726714` (chị Hoa) hỏi máy lọc, hẹn gọi lại, bấm Xử lý xong.
  2. Mở cuộc mới cùng SĐT, ngày gọi `2026-10-17`: panel phải có Call Brief, agent không hỏi lại điều đã biết.
  3. Gọi lại đổi size hoặc hỏi vận đơn.
- **Trace**: từng lượt hiện tool, guard lớp 1, Jev, TTFT và token · $.
- **Tri thức**: 99 chunk chính sách kèm trạng thái hiệu lực, tab Thử tìm (agent nhận đoạn nào, đoạn nào bị loại và vì sao), Playbook, Catalog & KM.
- **Models**: xem mục Cấu hình provider.

Danh sách hội thoại nằm trong RAM của `harness-api`: restart gateway là inbox trống. Memory dài hạn của khách thì vẫn còn, vì nằm trong Postgres.

## Bật đăng nhập (tuỳ chọn)

```bash
.venv/bin/harness-user add --username an --email an@example.com --name "Nguyễn Văn An" --role supervisor   # hỏi mật khẩu
```

Đặt `AUTH_REQUIRED=true` ở **cả** `.env` lẫn `ui/.env.local`, rồi restart `harness-api` và `pnpm dev`. Muốn sửa trên trang Models và Tri thức thì tài khoản cần role `supervisor`. Các lệnh `harness-user list | disable | enable` để quản lý tài khoản.

## Cấu hình provider qua UI (trang Models)

Trên UI **không nhập key**. Key chỉ ở `.env`, đây là quyết định ở spec `docs/specs/models-page.md`. Các bước:

1. Điền key vào `.env`, ví dụ `DEEPSEEK_API_KEY=...`, rồi **restart `harness-api`**. Gateway chỉ đọc `.env` lúc khởi động. Key chỉ đặt trong `.env`, đừng `export` trong shell: subprocess `mcp-memory` không nhận biến shell (trừ `DEEPSEEK_*`) mà tự đọc file `.env`.
2. Tab **Provider**: thẻ provider chuyển sang "có key". Bấm **Kiểm tra** để ping: chấm xanh là gọi được, đỏ là lỗi (key sai, hết hạn hay hết tiền), xám là chưa kiểm.
3. Ping thành công thì hiện danh sách **Mới phát hiện**: những model provider đang mở mà danh mục chưa có. Bấm **Thêm** để đưa vào danh mục.
4. Tab **Danh mục**: bật model và nhập giá vào / ra cho mỗi 1M token. Giá này dùng để tính cột $ ở Trace. Model đang được một vai dùng thì không tắt được (báo 409); phải đổi vai trước.
5. Tab **Runtime**: chọn model cho từng vai (agent, decider, observer, extractor) và chế độ Jev, rồi bấm **Áp dụng**. Chỉ **cuộc mới** dùng cấu hình mới, không cần restart. Cuộc đang mở vẫn giữ model cũ.

Lưu ý:

- Runtime đã Áp dụng được lưu trong Postgres (`app_config`) và **ưu tiên hơn `.env`**. Sau khi đã Áp dụng, sửa `HARNESS_PROVIDER` hay `OPENAI_MODEL` trong `.env` sẽ không đổi gì trên gateway. Muốn quay về `.env` thì chạy:
  `docker exec telesale-postgres psql -U telesale -c "DELETE FROM app_config WHERE key='runtime'"` rồi restart `harness-api`.
- Bước ghi memory cuối cuộc chạy trong subprocess `mcp-memory` và dùng model theo `HARNESS_PROVIDER` của `.env`, **chưa** theo vai extractor trên trang Models. Vì vậy provider ghi trong `.env` cũng phải có key; `check_env.py` có kiểm chỗ này.
- Runner eval (`run_eval.py`, `eval/runners/*`) chỉ đọc `.env`, không đọc trang Models.

## Lỗi hay gặp

| Triệu chứng | Nguyên nhân | Sửa |
|---|---|---|
| UI lỗi 500, log `AUTH_JWT_SECRET missing in ui/.env.local` | thiếu secret phía UI | chép secret của `.env` sang `ui/.env.local`, chạy lại UI |
| `/api/gw/...` lỗi 500 / `ECONNREFUSED`, inbox không tải | `harness-api` chưa chạy hoặc `API_URL` sai | xem terminal 1; `curl localhost:8000/health` |
| Đăng nhập xong vẫn bị đẩy về `/login` | secret hai bên khác nhau | `check_env.py` |
| Đổi key / provider trong `.env` mà không có tác dụng | chưa restart gateway, hoặc Runtime trong DB đang ưu tiên | restart `harness-api`; xem dòng "cấu hình vai lấy từ" của `check_env.py` |
| Log gateway có `RAG off (...)`, agent không trích chính sách | thiếu thư viện RAG, Qdrant tắt hoặc chưa index | `check_env.py`, rồi làm lại hai lệnh RAG ở README bước 2 |
| `summary_ok=false` khi Xử lý xong | khách mới (đúng thiết kế), hoặc thiếu key của `HARNESS_PROVIDER` | khách có sẵn mà vẫn false thì chạy `check_env.py --ping` |
| Trang reload liên tục | lỡ chạy `pnpm build` (hoặc hai `pnpm dev`) cùng lúc với `pnpm dev`, chung `ui/.next` | dừng hết, `rm -rf ui/.next`, chạy lại một `pnpm dev` |
| Sửa `.env` mà giá trị không đổi | biến bị trùng dòng hoặc có comment cùng dòng | `check_env.py` chỉ ra tên biến |
| Cổng 5432 đã bị chiếm | máy có Postgres khác | đổi `POSTGRES_PORT` và cổng trong `HARNESS_POSTGRES_URI`, rồi `docker compose up -d --wait` |
| Vài request đầu lỗi 500, log gateway có `AdminShutdown` | Postgres vừa restart / bị tạo lại (`docker compose up`, `install.sh`) khi gateway đang chạy | tự hồi sau vài request; sạch nhất là restart `harness-api` |
| Inbox trống sau khi restart gateway | danh sách cuộc nằm trong RAM | bình thường; memory khách vẫn còn |

## Dừng và dọn

```bash
# Ctrl+C ở hai terminal, rồi:
docker compose stop              # giữ dữ liệu
docker compose down -v           # XOÁ cả memory khách, tài khoản và index RAG (phải index lại)
```
