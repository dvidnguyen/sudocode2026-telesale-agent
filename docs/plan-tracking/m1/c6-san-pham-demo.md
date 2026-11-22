# C.6 Sản phẩm & demo — tình trạng

> Tiêu chí 6 (13%): giao diện dùng được cho telesale thật · hội thoại tiếng Việt tự nhiên · demo thuyết phục · ước lượng tác động kinh doanh · sáng tạo. Tiêu chí 7 (5%): mở rộng, chi phí / cuộc gọi. Tiêu chí 8 (5%): trình bày.
> Cập nhật: **2026-11-17** (đối chiếu trực tiếp gói `BTC-Data-Vong1-TEAMS/` sau khi hoàn thiện Web UI + tích hợp C.5 Knowledge Gap Loop).

## Checklist M1 (yêu cầu đề ↔ đã làm)

Giao diện (mentor Team 5 câu 9: agent tự trả lời khách; copilot là M2)
- [x] Web UI Next.js (`ui/` + `harness-api`): khung hội thoại SSE (`/conversations`), phân công nhân sự, kết thúc cuộc gọi & tóm tắt bộ nhớ — `ui/components/conversations/`
- [x] Call Brief hiện khi khách gọi / nhắn lại (`call_brief.schema.json`) — `ui/components/brief/call-brief-panel.tsx`
- [x] Dòng thời gian bộ nhớ của khách (`episodes` + `episode_events` qua `mcp-memory`) — `ui/components/timeline/memory-timeline.tsx`
- [x] Trang `Trace`, `Tri thức` (nối `kb_chunk_meta` vào `QdrantRetriever`), `Models`, `Cài đặt` & **`Lỗ hổng kiến thức` (`/knowledge-gaps` — tích hợp C.5 + nút 👍/👎 trên hội thoại & đề xuất từ Trace)**
- [x] CLI `harness-chat` chạy được từng ca (khách quen, có lịch sử, chung SĐT, Zalo / FB, khách mới) — `gateway/cli.py`
- [ ] Trang `/customers` (hồ sơ CRM + sửa TTL) và `/callbacks` (hàng đợi gọi lại) — đang là placeholder, không chặn M1 nhưng hữu ích khi demo vận hành

Kịch bản demo (bắt buộc trong video 5–8 phút)
- [ ] Cuộc 1: liên hệ lần đầu, tư vấn, báo giá + KM, hẹn "để hỏi người nhà" — chạy được trên Web UI & CLI, cần quay video
- [ ] Cuộc 2: nhận diện, Call Brief, mở đầu tiếp nối, không hỏi lại, chốt đơn — chạy được trên Web UI & CLI, cần quay video
- [ ] Cuộc 3: gọi lại sau khi đặt để đổi size / hỏi vận đơn, hệ thống biết đơn nào và cập nhật bộ nhớ — chạy được, cần quay video
- [x] Script đánh giá tự động (`run_eval.py` + `BTC reference_eval.py`) chạy một lệnh và in bảng A.6 so với baseline

Ràng buộc D
- [x] Tiếng Việt tự nhiên, xưng hô theo ngữ cảnh (`honorific`) — prompt + guard
- [x] Agent không giả làm người khi bị hỏi — guard PB-07
- [x] Mã nguồn chạy được theo `README.md` (`harness-api` + `pnpm --dir ui dev` + `scripts/check_env.py`, hỗ trợ đầy đủ Windows `SelectorEventLoop`)

Sản phẩm nộp (F)
- [x] Tài liệu kiến trúc: `docs/architecture/` (`pipeline/`, `identity/`, `rag/`, `mcp/`)
- [x] Mô tả dataset — `docs/data-simulator/dataset-report.md`
- [x] Báo cáo đánh giá & ước tính chi phí / cuộc gọi — `docs/eval/reports/2026-11-12/round0-test-v1.md`, `docs/eval/reports/2026-11-16/c5-m1-eval-2026-11-16.md` (`eval.runners.cost`, ~$0,018–0,019/cuộc với `gpt-4.1-mini`)
- [ ] Video demo (5–8 phút), slide ≤ 15 *(chưa quay/đóng gói bản nộp cuối; đã có slide workflow C.5 `docs/plan-tracking/m1/c5-m1-workflow.pdf`)*

## Ghi chú cho người làm UI (khi tới lúc)

- Backend chỉ cần bọc `CallAgent` (`start_call` / `respond` / `end_call`) + một endpoint đọc timeline từ `LongTermMemory.episodes.recent` + `events`. Không có logic AI trong UI.
- Call Brief trả về từ `start_call` đã đúng `call_brief.schema.json`, hiển thị thẳng.
- Nếu C.3 xong trước, UI đọc timeline qua `mcp-memory` thay vì Postgres trực tiếp.
