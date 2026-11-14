# ui/CLAUDE.md — Web UI cho telesale (C.6)

> Đọc `../CLAUDE.md` và `../docs/plan-m1/c6-san-pham-demo.md` trước. UI **không có logic AI**: mọi thứ đi qua gateway API bọc `CallAgent`.

## Mục tiêu (checklist C.6)

1. Khung hội thoại: khách nhắn, agent trả lời stream từng câu (như CLI `harness-chat`).
2. Call Brief hiện ngay khi khách quen gọi / nhắn lại (dữ liệu `start_call` trả về, đúng `BTC-Data-Vong1-TEAMS/schemas/call_brief.schema.json`, hiển thị thẳng).
3. Dòng thời gian bộ nhớ của khách: các cuộc trước (`episodes`) và sự kiện (`episode_events`), đã có trong Postgres, chưa có view.
4. Kết thúc cuộc gọi: hiện kết quả ghi memory (`outcome`, số `writes`, `summary_ok`).

Demo 3 cuộc trong video (xem c6): lần đầu → quay lại có Brief → gọi lại đổi size / hỏi vận đơn.

## Stack

- Next.js 16 (App Router, RSC) + TypeScript + Tailwind v4. Package manager: **pnpm** (Node 26, pnpm 11 có sẵn).
- shadcn/ui style `base-nova`, base **Base UI** (`@base-ui/react`, không phải Radix): trigger tuỳ biến dùng `render`, không `asChild`. Icon `lucide-react`. Đọc `.claude/skills/shadcn/rules/base-vs-radix.md` khi viết component.
- `AGENTS.md` do `next dev` sinh: Next 16 khác bản cũ, đọc `node_modules/next/dist/docs/` trước khi viết code route / data fetching.
- Backend: FastAPI trong `../gateway/api.py` (entry point `harness-api`), chạy cùng Postgres + Qdrant như CLI. UI gọi API qua `NEXT_PUBLIC_API_URL`.
- Stream trả lời qua SSE (`text/event-stream`), không WebSocket. Không dùng server actions của Next để gọi Python.
- Không thêm state manager, không thêm UI kit nặng. Fetch + React state đủ cho demo. Component tự viết, Tailwind thuần.

## Cấu trúc dự kiến

```text
ui/
├── app/
│   ├── layout.tsx, page.tsx      Màn hình 1 trang: hội thoại (giữa) · Call Brief (phải) · Timeline (phải, dưới)
│   └── globals.css
├── components/
│   ├── ui/                       shadcn (đã add: sidebar, avatar, badge, card, tabs, dropdown-menu, select, scroll-area,
│   │                             textarea, collapsible, dialog, sheet, kbd, spinner, empty, input-group, field, tooltip…)
│   ├── chat/                     MessageList, Composer, StreamingBubble
│   ├── brief/                    CallBriefPanel (map từng field của call_brief.schema.json)
│   └── timeline/                 MemoryTimeline (episodes + events)
├── lib/
│   ├── api.ts                    Client gọi gateway: startCall, streamTurn (SSE), endCall, timeline
│   └── types.ts                  Type từ schema BTC (CallBrief, Episode, EpisodeEvent, ConsolidateResult)
├── .env.example                  NEXT_PUBLIC_API_URL=http://localhost:8000
└── package.json
```

## API contract (gateway/api.py — làm cùng UI, cùng PR)

| Method | Path | Body / trả về | Bọc gì trong `CallAgent` |
|---|---|---|---|
| POST | `/calls` | `{identity: {phone?, zalo_id?, fb_id?}, on?: "YYYY-MM-DD"}` → `{session_id, brief}` | `start_call`; `brief = {}` khi khách mới |
| POST | `/calls/{id}/turns` | `{text}` → SSE: `data: {"chunk": "..."}` …, cuối `data: {"done": true}` | `respond_stream` |
| POST | `/calls/{id}/end` | → `{written, outcome, summary_ok, writes: [...], events: [...]}` | `end_call` → `ConsolidateResult` |
| GET | `/customers/{customer_id}/timeline` | → `{episodes: [...], events: [...]}` | `episodes.recent(limit)` + `episodes.events` (qua `mcp-memory` nếu C.3 xong) |

Ngày cuộc gọi mặc định là `reference_date` của BTC (`2026-10-15`), giống CLI `--on`. Text rỗng là lượt chào kết thúc (CLOSING_CUE), UI không tự gửi.

## Lệnh

```bash
pnpm install
pnpm dev                                   # http://localhost:3000
pnpm lint && pnpm build                    # chạy trước khi báo xong
# backend, từ root repo:
docker compose up -d --wait && .venv/bin/harness-api   # http://localhost:8000 (entry point chưa có, thêm vào pyproject khi viết gateway/api.py)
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
- Hiệu ứng tự viết bằng `motion`: bubble khi stream, panel Brief trượt vào, stagger timeline.

## Quy ước

- Tiếng Việt trên UI, giọng telesale tự nhiên (xưng hô theo Brief: `honorific`). Field BTC giữ nguyên tên trong code (`must_not_ask`, `open_blockers`, …).
- Hiện đúng dữ liệu backend trả về, không tự suy diễn / tự tính trên UI. Thiếu field thì ẩn, không hiện placeholder giả.
- Không lưu PII phía client ngoài state của phiên; không log SĐT ra console. Không hardcode key hay URL production.
- Code: TypeScript strict, không `any`, component function. Comment tiếng Anh ngắn. Docs tiếng Việt.
- Commit `feat(ui): …`, `feat(gateway): …`. Thêm dòng vào `../CHANGELOG.md` khi xong một màn hình.
- `ui/node_modules`, `ui/.next`, `ui/.env*` đã ignore ở `.gitignore` root; không commit.
