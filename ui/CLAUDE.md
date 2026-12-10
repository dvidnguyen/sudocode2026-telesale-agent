# ui/CLAUDE.md — Web UI cho telesale (C.6)

> Đọc `../CLAUDE.md` và `../docs/plan-tracking/m1/c6-san-pham-demo.md` trước. UI **không có logic AI**: mọi thứ đi qua gateway API bọc `CallAgent`.

## Mục tiêu (checklist C.6)

1. [x] Khung hội thoại: khách nhắn, agent trả lời stream từng câu (như CLI `harness-chat`) — `components/conversations/`, `components/chat/` (2026-11-15).
2. [x] Call Brief hiện ngay khi khách quen gọi / nhắn lại (dữ liệu `start_call` trả về, đúng `BTC-Data-Vong1-TEAMS/schemas/call_brief.schema.json`, hiển thị thẳng) — `components/brief/call-brief-panel.tsx`.
3. [x] Dòng thời gian bộ nhớ của khách: các cuộc trước (`episodes`) và sự kiện (`episode_events`) — `components/timeline/memory-timeline.tsx`, tab "Dòng thời gian".
4. [x] Kết thúc cuộc gọi: hiện kết quả ghi memory (`outcome`, số `writes`, `summary_ok`) — `components/conversations/end-call-summary.tsx`.
5. [x] Trace từng lượt (tool, guard lớp 1, Jev, TTFT / tổng) — `components/trace/trace-screen.tsx`.

6. [x] Copilot: agent soạn gợi ý, nhân viên duyệt thao tác và gửi; cảnh báo chính sách trước khi gửi, sửa giúp / đổi giọng câu đang gõ, sửa tham số trên thẻ — `components/copilot/{copilot-card,action-form}.tsx` (2026-11-25).

Demo 3 cuộc trong video (xem c6): lần đầu → quay lại có Brief → gọi lại đổi size / hỏi vận đơn.

## Stack

- Next.js 16 (App Router, RSC) + TypeScript + Tailwind v4. Package manager: **pnpm** (Node 26, pnpm 11 có sẵn).
- shadcn/ui style `base-nova`, base **Base UI** (`@base-ui/react`, không phải Radix): trigger tuỳ biến dùng `render`, không `asChild`. Icon `lucide-react`. Đọc `.claude/skills/shadcn/rules/base-vs-radix.md` khi viết component.
- `AGENTS.md` do `next dev` sinh: Next 16 khác bản cũ, đọc `node_modules/next/dist/docs/` trước khi viết code route / data fetching.
- Backend: FastAPI trong `../gateway/api.py` (entry point `harness-api`), chạy cùng Postgres + Qdrant như CLI. Trình duyệt gọi gateway qua rewrite same-origin `/api/gw/*` → `API_URL` (biến server-side, không `NEXT_PUBLIC_`), cookie đi theo request nên gateway tự xác thực.
- Auth: JWT do gateway phát (`core/backoffice/auth`), Next chỉ giữ token trong cookie httpOnly và kiểm chữ ký bằng `jose` (cùng `AUTH_JWT_SECRET`). Xem mục Auth bên dưới.
- Stream trả lời qua SSE (`text/event-stream`), không WebSocket. Voice cũng vậy: mỗi câu khách là một POST WAV, tiếng agent về qua SSE (`docs/architecture/voice/voicestream/`). **Ngoại lệ duy nhất:** chế độ "Lớp mới (server)" ở Test Console dùng WebSocket `/api/gw/calls/{id}/voice/stream` (`lib/voice/stream.ts`): mic stream PCM 16 kHz lên, gateway cắt lượt bằng `core/voice/stream` (`docs/architecture/voice/voicestream/phan-tang.md`). Rewrite `/api/gw/*` của Next chuyển tiếp được WebSocket. Không dùng server actions của Next để gọi Python.
- Không thêm state manager, không thêm UI kit nặng. Fetch + React state đủ cho demo. Component tự viết, Tailwind thuần.

## Cấu trúc

```text
ui/
├── app/
│   ├── layout.tsx                Root: nền pastel `data-glass`, script đặt sáng / tối trước khi vẽ (`lib/theme.ts`), Geist (`--font-geist`, dự phòng ngoài macOS) + Geist Mono, TooltipProvider
│   ├── globals.css               Token shadcn + khối "Apple theme" (liquid glass, sáng và tối) ở cuối file. `--font-sans` khai ở đây: SF Pro của hệ thống rồi tới Geist
│   ├── page.tsx                  Landing công khai ở `/` (không qua gate trong proxy.ts): 3 cảnh cuộn: hero (nền "bát" sáng vẽ trên canvas 96×60; trái: tiêu đề, CTA, 4 số đo; phải: `call-replay.tsx` phát lại 3 cuộc gọi thật của private_v2, chat khách bên trái, màn hình shop bên phải, dữ liệu `demo-data.ts` sinh bằng `scripts/landing_demo.py`, không sửa tay) → câu ghim hiện từng chữ → panel tối + thẻ Call Brief kính → Tác động kinh doanh (đơn / chuyển người / lịch gọi lại / chi phí, đếm từ `eval/runs/2026-11-28-private-v2-final`; máy tính ước tính `impact-calculator.tsx` ghi rõ giả định). Số lấy từ `docs/eval/bao-cao-danh-gia.md`, không đưa số chưa đo. Code: components/landing/ (`landing-motion.tsx` chạy canvas + cuộn, `letters.tsx` tách chữ, `orb-scene.tsx` không còn dùng ở hero), CSS riêng `app/landing.css`
│   ├── login/page.tsx            Đăng nhập (ngoài group (app), không sidebar). `?next=` chỉ nhận path cùng site; đọc searchParams trong <Suspense>
│   ├── call/page.tsx             Trang khách "Gọi tổng đài" (ngoài group (app)): gọi voice (mic ↔ agent) hoặc nhắn tin = VoiceCallScreen (components/voice/), audio ở lib/voice/ (mic + VAD, player, API /voice/*). Thiết kế: ../docs/architecture/voice/voicestream/README.md
│   ├── test-console/page.tsx     Site riêng cho tester (ngoài group (app)): ConsoleScreen = Thiết lập (cột trái thu / mở bằng nút ở header, ⌘B; Chat | Gọi thoại, kênh, khách CRM / số mới, LLM, ASR) · chat hoặc VoiceStage (vòng tròn `components/voice/voice-orb.tsx`; xử lý cuộc gọi dùng chung `use-voice-call.ts` với /call) · Các bước / Memory / Call Brief. Spec `../docs/specs/test-console.md`, client `lib/console.ts`, API `gateway/console_routes.py`
│   ├── api/auth/{login,logout,refresh}/route.ts  BFF: gọi gateway /auth/*, đặt / xoá cookie `access` + `refresh` (httpOnly, Lax). Browser không bao giờ thấy token
│   └── (app)/                    Màn hình có sidebar. Trang khách (`/chat`, sau này) nằm ngoài group này
│       ├── layout.tsx            SidebarProvider + AppSidebar + SidebarInset + AppHeader
│       ├── dashboard/            Dashboard = DashboardScreen: tab Vận hành (GET /dashboard/ops?days=7|30) · tab Chất lượng C.4 (GET /dashboard/eval/runs[/{name}]). Spec `docs/specs/dashboard-page.md`
│       ├── conversations/        Hội thoại (inbox) = ConversationsScreen: list cuộc (GET /calls) · chat stream · Call Brief + timeline — màn hình demo chính (đã làm)
│       ├── customers/            Khách hàng: CRM + bộ nhớ dài hạn (profile có TTL, episodes, open items, xoá dữ liệu)
│       ├── callbacks/            Lịch gọi lại (event callback_scheduled, outcome hen_goi_lai)
│       ├── trace/                Trace = TraceScreen: chọn cuộc → bảng từng lượt: route, tool, guard lớp 1 (badge theo action), Jev (approve từng tool, finding verify), TTFT / tổng, nút Đề xuất gap C.5 (đã làm)
│       ├── knowledge/            Tri thức = KnowledgeScreen: tab Tài liệu (99+ chunk + metadata trạng thái / hiệu lực / đoạn thay thế / ghi chú, sửa trong Sheet, PATCH /knowledge/docs/{id}, đồng bộ vào QdrantRetriever),
│       │                         Thử tìm (GET /knowledge/search: agent nhận gì, loại vì sao), Playbook (chỉ đọc + changelog đã parse), Catalog & KM (chỉ đọc). Spec `docs/specs/knowledge-page.md`
│       ├── knowledge-gaps/       Lỗ hổng kiến thức = KnowledgeGapsScreen: 4 KPI · Hàng đợi Candidate (Sheet duyệt 5 nhóm + Publish RAG nóng) · Kiểm chứng hồi quy (RAG check + chạy thử Agent + duyệt pass/fail) · Đánh giá theo vòng (Round 0 vs Round 1 + 👍/👎 UI) (đã làm)
│       ├── models/               Models = ModelsScreen "Mô hình & khoá": 4 ô số · tab Danh mục (giá / 1M, Bật/Tắt) · Provider (key có/không, ping, Mới phát hiện) ·
│       │                         Runtime (vai nào dùng model nào, chế độ Jev; áp cho cuộc mới). Spec `docs/specs/models-page.md`. Thư mục `models/` phải có ngoại lệ trong .gitignore gốc
│       └── settings/             Cài đặt = SettingsScreen: công tắc memory / RAG / câu chờ (cùng document `runtime`, PUT /runtime)
├── components/
│   ├── nav.ts                    NAV_GROUPS: 3 nhóm (Vận hành · Agent · Hệ thống) → item {title, href, icon}. Thêm mục = thêm ở đây + 1 folder route
│   ├── app-sidebar.tsx           Sidebar collapsible="icon": nhóm là Collapsible (ở chế độ icon mọi nhóm bị ép mở), nút thu / mở ở góc phải header, ⌘B
│   ├── glass/                    LiquidGlass (kính của thanh nổi: bẻ cong ở mép bằng SVG filter, chỉ Chromium; nơi khác là blur), GlidePane (lớp kính trượt theo mục đang chọn, lò xo hai mép `LEAD` / `TRAIL`)
│   ├── theme-toggle.tsx          Nút sáng / tối trên header: class `dark` trên <html>, nhớ ở localStorage
│   ├── app-header.tsx            Thanh trên vùng content: GlobalSearch ở giữa · phải: Tin nhắn (chấm đỏ nếu có), Thông báo, Sáng / tối, Trợ giúp, Cài đặt | Avatar.
│   │                             Chấm đỏ là placeholder tới khi gateway có API. Mobile ẩn Cài đặt + Trợ giúp
│   ├── global-search.tsx         Nút trông như ô tìm kiếm; bấm hoặc ⌘K / Ctrl+K mở CommandPalette
│   ├── command-palette.tsx       CommandDialog (shadcn command, cmdk): nhóm Hành động (Cuộc gọi mới → /conversations?new=1), Điều hướng (NAV_GROUPS), Hội thoại gần đây (GET /calls → /conversations?session=…); chân có phím tắt. Nền mờ = overlay mặc định của Dialog (bg-black/10 + blur-xs)
│   ├── current-user-menu.tsx     Server: `getCurrentUser()` rồi render UserMenu; header bọc trong <Suspense> vì đọc cookie (cacheComponents)
│   ├── user-menu.tsx             Client: avatar (2 chữ cái cuối của display_name) → dropdown tên + email + Đăng xuất (POST /api/auth/logout → /login); user null → GuestMenu
│   ├── login-form.tsx            Client: FieldGroup + Field, lỗi theo `code` của gateway (invalid_credentials, user_disabled, gateway_down)
│   ├── section-placeholder.tsx   Empty "Chưa có nội dung" cho route chưa làm
│   ├── conversations/            ConversationsScreen (client, state của phiên; prop `user` = nhân sự đang đăng nhập từ page.tsx qua getCurrentUser; đọc `?session=` để mở cuộc và `?new=1` để mở dialog Cuộc mới),
│   │                             CallList (tìm, lọc trạng thái / kênh, hàng = avatar, tên, snippet, chip kênh + trạng thái, phụ trách, thời gian tương đối),
│   │                             CallPanel (3 dòng gọn: tên + trạng thái · SĐT · mã khách · kênh · phụ trách · giờ · ngày gọi · lượt; rồi tab Call Brief / Dòng thời gian tự cuộn, panel không cuộn cả cột),
│   │                             NewCallDialog (SĐT / Zalo / FB + ngày gọi), EndCallSummary (ConsolidateResult: outcome, writes, summary_ok).
│   │                             Header chat: trạng thái Đang mở / Xử lý xong, phụ trách, nút Nhận xử lý (PATCH /calls/{id}, cần đăng nhập), Xử lý xong (= end_call), ẩn / hiện panel phải.
│   │                             Bố cục theo inbox AcoLeads (tham chiếu 2026-11-15): khách bên trái, bên mình bên phải, tên người gửi nhỏ trên bubble
│   ├── chat/                     MessageList (bubble + dòng tên người gửi: Khách / Agent AI / Nhân sự · giờ · dấu đã gửi; con trỏ khi đang stream), Composer (Enter gửi, Shift+Enter xuống dòng, dòng gợi ý phím; prop `voice` = nút mic, `voice-input.tsx`: nghỉ 0,5 s thì chốt một câu → ASR → chữ hiện ngay trong ô (đang nói thì chữ xám tạm), sóng giọng dưới ô, bấm mic lần nữa để dừng rồi gửi; đang bật ở Test Console)
│   ├── brief/call-brief-panel.tsx  Map từng field của call_brief.schema.json theo thứ tự sale cần: cảnh báo cũ → câu mở đầu → việc nên làm → sản phẩm → facts → rào cản / câu hỏi → đơn → lần trước → không hỏi lại; field thiếu thì ẩn; profile_facts {value, observed_at, stale}
│   ├── timeline/memory-timeline.tsx  episodes (mới nhất trước) + episode_events gộp theo session
│   ├── trace/trace-screen.tsx    Bảng trace (shadcn table) từ GET /calls/{id}/trace, cột token · chi phí
│   ├── models/                   ModelsScreen, CatalogTable (Switch bật tắt, giá nhập + Lưu, 409 model_in_use → báo đổi vai trước), ProvidersTab (ping, thêm model phát hiện),
│   │                             RuntimeTab (Select theo vai chỉ liệt kê model đang bật đúng loại; remount theo applied_at)
│   ├── dashboard/                DashboardScreen, OpsTab, EvalTab, charts.tsx (HTML/CSS/SVG, không thư viện: DayBars, SegmentedBar, Ring, HeatCalendar, Donut, BarList, Meter, CountUp; mọc từ 0 có so le, tôn trọng reduced motion; DayBars có nút Xem bảng; màu `--viz-*` trong globals.css đã qua validate_palette), Tile (dùng chung với Models, Lỗ hổng)
│   ├── settings/settings-screen.tsx  Ba Switch cho runtime.switches
│   ├── knowledge/                KnowledgeScreen, DocsTab (lọc file / trạng thái / chữ, Sheet editor), SearchTab, PlaybookTab (Collapsible từng mục), CatalogTab
│   └── ui/                       shadcn; các file đã sửa tay liệt kê ở Quy ước (đã add: sidebar, avatar, badge, card, tabs, dropdown-menu, select,
│                                 scroll-area, textarea, collapsible, dialog, sheet, kbd, spinner, empty, input-group, field, tooltip, table, switch, command…)
├── lib/
│   ├── utils.ts                  cn()
│   ├── auth/config.ts            `AUTH_REQUIRED` (env, mặc định false): công tắc gate
│   ├── auth/cookies.ts           Tên cookie + set / clear (dùng chung route handler và proxy). Cookie access sống bằng refresh để proxy phân biệt "hết hạn" với "chưa đăng nhập"
│   ├── auth/token.ts             `verifyAccessToken` (jose, HS256) → `SessionUser` | expired | invalid. Chạy ở proxy và server component
│   ├── auth/gateway.ts           fetch server-side tới gateway /auth/login | refresh | logout; lỗi trả `{code, message}`
│   ├── auth/session.ts           DAL `getCurrentUser()` (server-only, đọc cookies()) → user, hoặc null khi gate tắt, hoặc redirect /login khi gate bật
│   ├── api.ts                    Client gọi gateway qua /api/gw/*: listCalls, getCall, startCall, streamTurn (SSE qua fetch + ReadableStream, yield từng `data:`),
│   │                             endCall, getTrace, getTimeline; 401 token_expired → POST /api/auth/refresh rồi gọi lại một lần
│   ├── dashboard.ts              Type + fetcher của /dashboard/* (tách khỏi types.ts), thứ tự / màu kênh
│   ├── format.ts                 vnd(), ms(), nhãn outcome / channel, who(customer)
│   └── types.ts                  Type theo gateway/call_routes.py và schema BTC (CallBrief, TurnRow, TraceRow, EndCallResult, Episode, EpisodeEvent)
├── proxy.ts                      Gate trang (Next 16 đổi tên middleware): access hợp lệ → đi; hết hạn + có refresh → gọi gateway đổi token, ghi cookie mới
│                                 và sửa header Cookie của request cho server component; còn lại → /login?next=…, xoá cookie. Không chạy cho /api, _next, file tĩnh
├── next.config.ts                cacheComponents on; rewrite `/api/gw/:path*` → `API_URL/:path*`
└── package.json
```

M1 làm trước: Hội thoại, Khách hàng, Trace. Sau: Lịch gọi lại. Để M2: Lỗ hổng kiến thức, Cài đặt.

## Auth (đã làm, `../core/backoffice/auth` + `../gateway/auth_routes.py`)

- **Đang tắt gate** (`AUTH_REQUIRED=false` trong `../.env`, `lib/auth/config.ts`): proxy cho qua mọi trang, `getCurrentUser()` trả `null`, menu avatar hiện "Chưa đăng nhập" + nút Đăng nhập; đăng nhập vẫn chạy được. Bật lại khi làm phân quyền: `AUTH_REQUIRED=true`, restart dev server.
- Users và sessions trong Postgres (bảng `users`, `sessions`, schema ở `core/backoffice/auth/db.py`). Tạo tài khoản bằng CLI `harness-user add` (không có màn đăng ký). Role `staff | supervisor` mới chỉ lưu, chưa phân quyền.
- Access JWT HS256 30 phút (claims `sub, sid, username, email, name, role`), refresh token random 7 ngày, chỉ lưu SHA-256; mỗi lần refresh xoay token, dùng lại token cũ = thu hồi cả session; logout = `revoked_at`.
- Lỗi gateway: `{"detail": {"code", "message"}}`, code ổn định: `unauthenticated`, `invalid_token`, `token_expired`, `invalid_credentials`, `user_disabled`, `session_revoked`, `token_reused`. Client fetch `/api/gw/*` gặp 401 `token_expired` thì POST `/api/auth/refresh` rồi gọi lại (sẽ nằm trong `lib/api.ts`).
- Thêm endpoint cần đăng nhập: `Depends(current_user)` từ `gateway/deps.py`.

## API contract (gateway/api.py — làm cùng UI, cùng PR)

| Method | Path | Body / trả về | Bọc gì trong `CallAgent` |
|---|---|---|---|
| POST | `/auth/login` | `{login, password}` → `{session_id, access_token, access_exp_at, refresh_token, refresh_exp_at, user}` | `AuthService.login` (không qua CallAgent) |
| POST | `/auth/refresh` | `{refresh_token}` → như login (token mới, session cũ) | `AuthService.refresh` |
| POST | `/auth/logout` | Bearer hoặc `{refresh_token}` → `{revoked}` | `AuthService.logout` |
| GET | `/auth/me` | Bearer / cookie `access` → user | `AuthService.get_user` |
| GET | `/calls` | → `{calls: [{session_id, identity, on, channel, started_at, customer, ended, n_turns, outcome, has_brief}]}` | registry trong RAM của gateway (cuộc mở trên tiến trình này) |
| POST | `/calls` | `{identity: {phone?, zalo_id?, fb_id?}, on?: "YYYY-MM-DD", channel?, session_id?}` → `{session_id, brief, customer}` | `start_call`; `brief = {}` khi khách mới; `customer` = {status, customer_id, name, honorific}, không có SĐT |
| GET | `/calls/{id}` | → summary + `brief`, `turns` (quick row từng lượt), `result` | registry |
| PATCH | `/calls/{id}` | `{assignee: string \| null}` → summary (summary có thêm `assignee`, `updated_at`, `last_text`) | registry (phân công nhân sự, chỉ trong RAM) |
| POST | `/calls/{id}/turns` | `{text}` → SSE: `data: {"chunk": "..."}` …, cuối `data: {"done": true, "turn": row}` (row: tool_calls, ttft_ms, ttft_content_ms, total_ms, route, retrieval, guard, judge_tool; kèm `customer` / `brief` nếu vừa nhận diện giữa cuộc); lỗi → `data: {"error"}` | `respond_stream` + `stream_stats`, state checkpoint |
| PUT | `/calls/{id}/mode` | `{mode: auto \| copilot}`; còn lượt chưa trả lời mà về auto → 409 `draft_pending`. Chế độ copilot thì `/turns`, `/voice/*` trả 409 `copilot_mode` | registry |
| GET / POST | `/calls/{id}/copilot`, `…/copilot/{suggest,rewrite,decide,revise,check,send}` | gợi ý `pending` {kind: reply \| action \| empty, text, actions, docs}; field của thao tác có `edit` (sửa được kiểu gì, null = chỉ đọc) và `note`; `decide` nhận `edits`; `revise` {text, hint?} → {text, findings}, không lưu gì; `send` có lỗi mà thiếu `acknowledged` → 422 `policy_warning`; row có `copilot: {suggested, edited, author, acknowledged, kind, assists, actions}` | `CallAgent.suggest / rewrite / decide / revise / check_reply / send_reply` |
| GET / PATCH | `/lessons`, `/lessons/{id}` | bài học Reflection + các vòng; duyệt / loại / gỡ cần tên người duyệt (supervisor khi gate bật) | `core/backoffice/improve/reflection` (không qua CallAgent) |
| GET | `/calls/{id}/trace` | → turns kèm `intent, questions, claims, facts, facts_used, judge` (đợi observe xong) | `turn_notes` |
| POST | `/calls/{id}/end` | → `{written, deleted, outcome, summary_ok, writes: [...], events: [...]}`; cuộc đã kết thúc thì `/turns` trả 409 `call_ended` | `end_call` → `ConsolidateResult` |
| GET | `/customers/{customer_id}/timeline` | → `{episodes: [...], events: [...]}` | `context.long_term_memory.episodes.recent / events` (MemoryProxy qua `mcp-memory`) |
| GET / POST | `/models`, PATCH `/models/{id}` | danh mục model + `summary` (tổng, đang bật, provider có key / ping ok / lỗi, chi phí / cuộc) | `core/llm.ModelStore` (Postgres `llm_models`) |
| GET | `/providers`, POST `/providers/{name}/ping` | key có/không, base URL, ping + `discovered` | `core/llm.providers` |
| GET / PATCH | `/knowledge/docs`, `/knowledge/docs/{chunk_id}` | 99 chunk + metadata (`kb_chunk_meta`); sửa cần `supervisor` khi gate bật | `core/knowledge/chunk_meta.KbStore` |
| GET | `/knowledge/search?q=`, `/knowledge/playbook`, `/knowledge/changelog`, `/knowledge/catalog` | retriever thật kèm lý do loại; playbook theo mục; changelog đã parse; catalog | `core/knowledge/chunk_meta.search.explain`, `core/agent/prompts`, `versions.py`, BTC `catalog/` |
| GET | `/dashboard/ops?days=`, `/dashboard/eval/runs`, `/dashboard/eval/runs/{name}` | Số vận hành (bảng `ops_calls` / `ops_turns`, gateway ghi mỗi lượt và lúc end) · chỉ số C.4 của một eval run so với baseline | `core/backoffice/ops.OpsStore`, `eval/runs/*/report.json` (không qua CallAgent) |
| GET / PUT | `/runtime` | `{roles: {agent, decider, observer, extractor, judge{model, verify, approve}}, switches: {memory_enabled, rag, filler}}` → lưu `app_config` và **dựng lại CallAgent cho cuộc mới** | `gateway/api.py: rebuild` |
| POST | `/calls/{id}/turns/{turn}/feedback` | `{vote: "up"|"down", reason?, note?, create_gap?, question?}` → lưu `public.ui_turn_feedback` (che PII) & tùy chọn tạo candidate C.5 | `gateway/call_routes.py` + `UiStore` |
| GET / POST | `/c5/summary`, `/c5/candidates`, `/c5/propose`, `/c5/candidates/{id}/{review,publish}`, `/c5/regressions*`, `/c5/rounds` | vòng Knowledge Gap Loop (opt-in `C5_SYNTHETIC_AUTHORIZED=true`; review/publish cần `supervisor` khi gate bật; publish reindex Qdrant nóng) | `gateway/c5_routes.py` + `core/backoffice/improve/*` |

Ngày cuộc gọi mặc định là `reference_date` của BTC (`2026-10-15`), giống CLI `--on`. Text rỗng là lượt chào kết thúc (CLOSING_CUE), UI không tự gửi. `/calls/*` chỉ đòi đăng nhập khi `AUTH_REQUIRED=true` ở phía gateway (`gateway/deps.py: optional_user`); ghi trên trang Models cần `supervisor` khi gate bật (`supervisor_or_open`). Row trace có `tokens` và `cost_usd` (giá model agent trong danh mục × token), summary cuộc có `model`, `cost_usd`. Gateway dựng agent như CLI: MCP servers, Postgres, RAG theo `HARNESS_RAG` (mặc định sparse_colbert, `none` tắt), Jev theo `HARNESS_JUDGE*`. Test: `tests/test_gateway_calls.py` (agent giả, không cần key provider).

## Lệnh

```bash
pnpm install
pnpm dev                                   # http://localhost:3000
pnpm lint && pnpm build                    # chạy trước khi báo xong
# Đã `pnpm build` mà dev server đang chạy (hoặc ngược lại) → trang reload liên tục: dừng dev, `rm -rf .next`, chạy lại
# Chụp màn hình kiểm tra: dev server + playwright-core với Chrome có sẵn trên máy (không có chromium-cli); macOS không có `timeout`, poll bằng vòng lặp
# backend, từ root repo (cần AUTH_JWT_SECRET trong .env, UI đọc cùng file đó qua next.config.ts):
docker compose up -d --wait && .venv/bin/harness-api   # http://localhost:8000 (API_HOST / API_PORT)
.venv/bin/harness-user add --username an --email an@example.com --name "Nguyễn Văn An"   # hỏi mật khẩu; list | disable | enable
```

## Skills (ui/.claude/skills, lock ở ui/skills-lock.json)

| Skill | Dùng khi | Nguồn |
|---|---|---|
| `shadcn` | Thêm / compose component shadcn, rule styling (semantic token, `cn()`, không `space-y-*`), forms | copy từ pack `clouds-f` (bản chính thức shadcn) |
| `vercel-react-best-practices` | Viết / review component, data fetching, bundle, RSC vs client | vercel-labs/agent-skills |
| `ui-ux-pro-max` | Chọn palette / typography / layout, checklist UX, `prefers-reduced-motion` | nextlevelbuilder |
| `ui-taste` | Review visual cuối, chống "AI slop" | uizze.sh |
| `ios-design` | Không dùng (đi kèm uizze.sh, cho SwiftUI); xoá được bằng `npx skills remove ios-design` | uizze.sh |

Cập nhật: `npx skills update -p`. Pack `clouds-f` đầy đủ ở `~/Downloads/clouds-f/skills/` (không commit vào repo), cần thêm skill nào thì copy thư mục đó.

## Animation

- Lớp nền: shadcn (Base UI) + `motion` (`motion/react`). Mọi animation tôn trọng `prefers-reduced-motion`.
- Trên đó dùng **animate-ui v2** (`@animate-ui/react` + `@animate-ui/cli`): CLI `animate all` sửa import của component shadcn đã cài sang primitive có Motion bên trong (Dropdown, Tabs, Tooltip, Dialog, Sidebar, Accordion…), giữ nguyên API / props / markup. Không phải bộ component thay shadcn.
- Thứ tự bắt buộc: `shadcn add` các component → commit → `npx @animate-ui/cli@latest animate all` → đọc diff (CLI xoá class `animate-in` / keyframes của shadcn) → commit riêng `feat(ui): animate shadcn primitives`.
- Phiên bản ghim trong `package.json`; animate-ui ra bản mới hàng tuần (2.2.0 từng bị deprecate), không `update` tuỳ tiện. License MIT + Commons Clause: dùng trong sản phẩm được, không bán lại component.
- Skill: `npx skills add imskyleen/animate-ui` (clone lớn, có thể quá 3 phút; thử lại nếu lỗi). Docs: animate-ui.com/docs/cli, /docs/skills.
- Spec chuyển động lấy theo animate-ui (animate-ui.com/docs/primitives/base-ui/dropdown-menu, mục Animation): popup fade + scale từ 0.9 trong 220ms; hàng stagger 33ms (quá 10 hàng thì 33 × √(10/n)), mỗi hàng trượt 8px + xoá blur 4px + fade trong 0.3s, ease `cubic-bezier(0.215, 0.61, 0.355, 1)`; đóng không stagger; reduced motion tắt stagger. Nhóm sidebar đã áp spec này bằng CSS keyframes `--animate-sidebar-row-in` trong `globals.css` (chưa cần Motion). Tabs: một nền (`Tabs.Indicator` của Base UI, biến `--active-tab-left/width/top/height`) trượt sang tab được chọn trong 250 ms cùng ease; nội dung tab fade + trượt 8px từ phía tab mới (`data-activation-direction`, keyframes `--animate-tab-panel-in`, fill `backwards` để không để lại transform).
- Hiệu ứng tự viết bằng `motion` (sau): bubble khi stream, panel Brief trượt vào, stagger timeline, highlight trượt theo item active (spring stiffness 500 / damping 40 như menu animate-ui).

## Quy ước

- Tiếng Việt trên UI, giọng telesale tự nhiên (xưng hô theo Brief: `honorific`). Field BTC giữ nguyên tên trong code (`must_not_ask`, `open_blockers`, …).
- Hiện đúng dữ liệu backend trả về, không tự suy diễn / tự tính trên UI. Thiếu field thì ẩn, không hiện placeholder giả.
- Không lưu PII phía client ngoài state của phiên; không log SĐT ra console. Không hardcode key hay URL production.
- Code: TypeScript strict, không `any`, component function. Comment tiếng Anh ngắn. Docs tiếng Việt.
- Commit `feat(ui): …`, `feat(gateway): …`. Thêm dòng vào `../CHANGELOG.md` khi xong một màn hình.
- Bảng dữ liệu: `Table className="table-fixed"`, cột chữ dài `max-w-0` + `truncate` / `line-clamp-2`, cột phụ `hidden md:table-cell`; vùng nội dung trong `(app)/layout.tsx` có `min-w-0` để bảng rộng cuộn trong khung thay vì kéo cả trang (đo bằng `document.documentElement.scrollWidth` ở 900 / 1100 px trước khi báo xong).
- Theme: tinh thần Apple + liquid glass. Nền pastel xanh lá / xanh dương; kính trong, viền trắng, bóng xám, không tự nhuộm màu (`--glass-fill`, `--glass-edge`, `--glass-drop`). Khối nội dung dùng `Card`, bảng (tự có kính) hoặc class `pane`; không thêm đường kẻ chia cột, gradient hay viền sáng riêng. Xanh dương chỉ cho nút chính, tin của agent và mục đang chọn (`--link`). Hàng thẻ vào so le: class `stagger`.
- Trong một khối kính (`isolate`), không để phần tử con có `mix-blend-mode`: backdrop-filter mất blur (Avatar đã tắt).
- Màu: `--success` (xanh lá) cho trạng thái tốt / đang mở; lỗi dùng `--destructive`, cảnh báo `--warning`, chưa kiểm `muted-foreground/40`. Không dùng màu Tailwind cứng (`amber-500`…). `SidebarGroupContent` có `ml-2.5` (đường kẻ nhóm) nên phải kèm `w-auto`, không thì `w-full` mặc định tràn 10px và góc phải item bị cắt. Đổi brand thì sửa token trong `globals.css`, không hardcode màu trong component.
- Focus của ô nhập (input, textarea, select, input-group) và tab: viền xám than (`--ring`), không ring 3 px nhạt; chỉ hiện khi dùng bàn phím với tab (`focus-visible`); sửa tay trong các component shadcn đó.
- Component shadcn đã sửa tay, không `shadcn add --overwrite` đè lên: `ui/command.tsx` (thanh cuộn hiện), `ui/command.tsx` + `ui/dropdown-menu.tsx` + `ui/select.tsx` (thêm `GlidePane` vẽ mục đang chọn), `ui/input.tsx`, `ui/textarea.tsx`, `ui/input-group.tsx` (focus viền đậm), `ui/select.tsx` (focus viền đậm; `alignItemWithTrigger` mặc định false để popup rơi xuống dưới trigger có fade + scale 0.9 trong 220 ms như spec animate-ui; mặc định true của shadcn tắt animation), `ui/collapsible.tsx` (animate chiều cao panel bằng `--collapsible-panel-height` + `data-starting-style` / `data-ending-style` của Base UI), `ui/sidebar.tsx` (item active: `bg-sidebar-primary/10` + `text-sidebar-primary` + semibold, tách khỏi hover), `ui/tabs.tsx` (`TabsList` tự render `TabsIndicator` làm nền trượt, trigger không tự tô nền / shadow khi active; viền focus xám than; `TabsContent` có animation vào theo hướng). Khi cần update từ upstream dùng `--diff` rồi merge tay.
- `ui/node_modules`, `ui/.next` đã ignore ở `.gitignore` root; không commit.
