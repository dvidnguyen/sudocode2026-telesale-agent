# Spec: trang Models (Mô hình & khoá) và Runtime

Trạng thái: duyệt 2026-11-16 (scope chốt trong chat, tham chiếu trang Models của AcoLeads). Mình ở phía **dùng** model, không làm key-pool luân phiên.

## Mục tiêu

Một chỗ cho công ty quản lý: danh mục model (provider, loại, tool-call, giá, bật / tắt), tình trạng provider (có key, ping được, model nào provider đang mở), và **vai nào dùng model nào** lúc chạy (agent, decider, observer, extractor, judge). Đổi trên UI, cuộc mới dùng ngay, không restart. Key không bao giờ rời `.env`.

## Dữ liệu (Postgres, cùng DB với memory và auth)

```sql
llm_models (id TEXT PK uuid7, provider TEXT, model TEXT, kind TEXT chat|judge|embedding,
            tool_call BOOL, price_in NUMERIC NULL, price_out NUMERIC NULL,   -- USD / 1M token
            enabled BOOL, source TEXT seed|discovered|manual, note TEXT NULL,
            created_at, updated_at, UNIQUE (provider, model))
app_config (key TEXT PK, value JSONB, updated_at, updated_by TEXT NULL)       -- key = 'runtime'
```

Seed lần đầu (`core/llm_registry/store.py: seed()`), bật sẵn những con env đang trỏ tới nếu provider có key:
`deepseek/deepseek-chat`, `deepseek/deepseek-v4-flash`, `openai/gpt-5.4-mini`, `openai/gpt-5.4`, `openai/gpt-4.1-mini`
(giá 0.40 / 1.60 theo `eval/runners/cost.py`, nguồn OpenAI 2026-11-12), `typesafe/jev-1.14.0` (judge), `local/bge-m3`
(embedding, chỉ đọc). Giá khác để trống, người dùng nhập; UI không bịa số.

`runtime` (JSON):

```json
{"roles": {"agent": {"provider": "openai", "model": "gpt-5.4-mini"}, "decider": {...}, "observer": {...}, "extractor": {...},
           "judge": {"model": "jev-1.14.0", "verify": "shadow", "approve": "on"}},
 "switches": {"memory_enabled": true, "rag": "sparse_colbert", "filler": true}}
```

Thứ tự ưu tiên: DB `runtime` → `.env` (`HARNESS_PROVIDER`, `OPENAI_MODEL`…, `HARNESS_JUDGE*`, `HARNESS_RAG`, `HARNESS_FILLER`) → mặc định code. Runner eval chỉ đọc `.env`; trang Runtime ghi rõ điều này. `MEMORY_HISTORY_TURNS` đọc lúc import (`nodes.HISTORY_TURNS`), không đổi được lúc chạy → không có trên UI.

## Provider (`core/llm_registry/providers.py`)

| name | key env | base URL | ping | liệt kê model |
|---|---|---|---|---|
| openai | `OPENAI_API_KEY` | `OPENAI_BASE_URL` / api.openai.com | `GET /v1/models` | có, lọc tiền tố gpt-, o |
| deepseek | `DEEPSEEK_API_KEY` | `DEEPSEEK_BASE_URL` / api.deepseek.com | `GET /models` | có |
| vllm | `VLLM_API_KEY` nếu server yêu cầu | `VLLM_BASE_URL` / `http://127.0.0.1:18000/v1` | `GET /models` | có, theo ID server |
| typesafe | `TYPESAFE_API_KEY` | SDK | `AsyncTypeSafeClient` `GET /models` | có |
| local | — | — | luôn ok | bge-m3 |

Ping là thao tác tay (nút Kiểm tra), kết quả `{ok, ms, at, error, discovered: [tên chưa có trong danh mục]}` giữ trong RAM gateway. Model "Mới phát hiện" thêm vào danh mục với một nút, mặc định Tắt, `source = discovered`.

## Gateway (`gateway/models_routes.py`)

| Method | Path | Body → trả về |
|---|---|---|
| GET | `/models` | `{models: [...], summary: {total, enabled, providers_ok, providers_failed, cost_per_call_usd (trung bình các cuộc đã kết thúc có giá)}}` |
| POST | `/models` | `{provider, model, kind, tool_call}` → model (từ Mới phát hiện hoặc nhập tay) |
| PATCH | `/models/{id}` | `{price_in?, price_out?, tool_call?, enabled?, note?}` → model; tắt model đang được một vai dùng → 409 `model_in_use` |
| GET | `/providers` | `[{name, label, has_key, base_url, default_model, last_ping}]` |
| POST | `/providers/{name}/ping` | → `last_ping` |
| GET | `/runtime` | runtime + `applied_at`, `source: db|env`, `model_label` |
| PUT | `/runtime` | runtime → validate (model có trong danh mục và đang bật, provider có key) → lưu `app_config` → **dựng lại `CallAgent`** cho cuộc mới → trả runtime |

Dựng lại: `gateway/api.py` giữ tài nguyên dùng chung (MCP client, `MemoryDB`, retriever đã warm-up) và một closure `rebuild(runtime)` tạo `CallAgent(model=build_model(p, m), decider=LLMDecider(factory=…), observer=…, extractor=…, judge=Judge(model, verify_mode, approve_mode), memory_enabled, retriever nếu rag ≠ none)`, rồi `agent.harness_filler = switches.filler`. Cuộc đang mở giữ agent cũ (cùng checkpoint DB). `core/loop/llm.py: build_model(provider=None, model=None)` thêm hai tham số, mặc định env như cũ (plumbing, không đổi hành vi agent).

Quyền: khi `AUTH_REQUIRED=true`, `POST /models`, `PATCH /models/*`, `PUT /runtime`, `POST /providers/*/ping` cần `role = supervisor`; GET cần đăng nhập. Gate tắt thì mở như `/calls`.

Chi phí: row trace mỗi lượt có `tokens {input, output}` (usage của các lần gọi model agent trong lượt, như `_tokens` của eval) và `cost_usd` = tokens × giá của model agent lúc đó; `GET /calls/{id}` cộng `cost_usd` cả cuộc. Không có giá → `null`, UI hiện "–".

## UI

- `nav.ts`: nhóm Agent thêm **Models** (`/models`, icon Cpu). Cài đặt giữ phần công tắc.
- `components/models/models-screen.tsx`: 4 ô số · tab **Danh mục** (bảng: provider, model + badge Mới phát hiện / Đã ngừng, loại, tool-call, giá vào · ra là hai ô nhập + Lưu, Switch Bật/Tắt) · tab **Provider** (thẻ: key có / chưa có, base URL, model mặc định, nút Kiểm tra, danh sách phát hiện với nút Thêm) · tab **Runtime** (5 vai, mỗi vai một Select chỉ liệt kê model đang bật đúng loại; judge kèm hai chế độ; nút Áp dụng; dòng "áp dụng cho cuộc mới, eval vẫn theo .env").
- `app/(app)/settings`: memory, RAG, câu chờ harness từ cùng `runtime.switches`.
- Inbox header và Trace hiện `model_label` của cuộc; Trace thêm cột chi phí.
- shadcn thêm `switch`.

## Test

- `core/llm_registry/tests/test_store.py`: seed idempotent, toggle, price, runtime get/put (Postgres schema tạm, skip khi không có).
- `tests/test_gateway_models.py`: routes với agent giả và `rebuild` giả (đếm lần gọi, nhận runtime đúng), ping provider giả, 409 khi tắt model đang dùng, 401/403 khi gate bật.
- Chạy thật: đổi agent sang `gpt-4.1-mini` trên UI, mở cuộc mới, trace ghi `_model` mới.

## Thứ tự làm

1. `core/llm_registry` + `build_model(provider, model)` + test store.
2. Gateway routes + rebuild + cost + test.
3. UI Models (ba tab) + Settings + badge model ở inbox / Trace.
4. Docs: `ui/CLAUDE.md`, `REPO_GUIDE.md`, CHANGELOG.

Ngoài scope: key-pool, nhập key trên UI, giới hạn chi tiêu, đổi `MEMORY_HISTORY_TURNS` lúc chạy.
