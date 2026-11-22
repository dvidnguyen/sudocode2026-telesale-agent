# Plan: đóng M1. Sửa lỗi, đo lại minh bạch, chi phí, trang /customers và /callbacks

## Context

M1 đã có đủ khung, nhưng số liệu chưa dùng để báo cáo được:
- Mọi lượt đo đều chạy trên tập đã dùng để sửa (public = dev cũ, private_v1, private_v2).
- HR giá & KM dao động từ 0,8 đến 6,8 %; một phần do observer của team gán claim nhầm sản phẩm.
- TSR trên dev sát ngưỡng; còn các ca lỗi lặp lại (J093, J094, J126, J042…).
- Chi phí mới đo trên 1 journey.
- Hai trang `/customers` và `/callbacks` còn là placeholder.

Mục tiêu: một lượt đo chính thức trên tập báo cáo mới, đóng băng, chạy một lần, tái lập được bằng lệnh. Kèm chi phí đại diện và hai trang UI.

Không thuộc plan này: video demo, slide, các việc nhỏ C.3 và C.5, ASR. ASR giữ whisper.cpp turbo và bỏ phần map SKU.

Đã chốt với người phụ trách (2026-11-21):
- 24 journey mới (J110, J138, J142, J146–J166) vào tập **public**, đúng mục đích ban đầu.
- **Sinh mới khoảng 40 journey, khách mới**, làm tập `report_v1`.
- `/customers`: xem và đánh dấu hết hạn, không sửa TTL.

## Bước 0. Đồng bộ checkout chính

Checkout chính đang chậm 12 commit so với `main` (chưa có đợt sắp xếp lại `core/` của PR #50 và bản sửa extractor của PR #51). Trên đó còn khoảng 104 file chưa commit: đổi tên `dev` → `public`, `test_v1` → `private_v1`, `test_v1_1` → `private_v2`, và 24 journey mới.

1. Tạo nhánh `chore/testsets-rename` từ trạng thái hiện tại và commit phần dở theo nhóm: data / eval / docs (conventional commits). **Hỏi người phụ trách trước khi commit**, vì đây là việc của họ.
2. Rebase hoặc merge lên `main` mới. Sửa import trong eval runners theo bố cục mới:
   - `core.loop` → `core.agent`
   - `core/btc_*` → `core/btc/`
   - `core/c5` → `core/backoffice/improve`
3. Mọi bước sau làm trên nhánh mới cắt từ đây.

Kiểm:
```bash
.venv/bin/python -m pytest -q
.venv/bin/ruff check .
python -m eval.testsets.build_from_dev --check
```
`build_from_dev --check` phải khớp, `protocol.json` vẫn nhận ra các tập cũ qua mã băm.

### Kết quả bước 0 (2026-11-21, đã làm)

Nhánh `chore/testsets-rename` trong checkout chính, 5 commit:
- 4 commit của phần dở: `data(journeys)`, `refactor(eval)` (đổi tên tập), `docs(eval)`, `fix(voice)`.
- 1 commit merge `origin/main` (12 commit, gồm đợt sắp xếp lại `core/` và bản sửa extractor).

Hai file journey xung đột (`data/journey_drafts.json`, `eval/review/journeys.json`). Chọn bản của `main`: nó đã chứa đủ 24 journey cùng các sửa spec ngày 11-21 (commit `a7fb3f2`).

Hai điều chỉnh so với plan gốc:
1. **Các J mới đã được sinh sẵn trên `main`** (khi khảo sát, checkout chính chưa có commit này). `data/sim_2026-11-21/` có 23 phiên, `eval/testsets/add_2026-11-21/` có 10 kịch bản (9 public, 1 private). Cần xác định 14 journey còn lại đã sinh chưa, rồi đưa phần public vào `public/`. Cả 24 J vẫn **không** dùng làm `report_v1` (khách trùng).
2. `ruff` chưa có trong `.venv`; đã cài (`uv pip install ruff`).

Kiểm sau merge: `ruff` xanh; `build_from_dev --check` khớp; `pytest` 537 pass, 62 skip, 1 fail là `tests/test_c5.py::test_reuse_deduplicate_resume_and_independent_fallback` vì thiếu `HARNESS_POSTGRES_URI` (Docker đang tắt), không liên quan merge. Chạy lại khi bật Docker.

## Bước 1. Sửa lỗi trước khi đóng băng (trên tập public)

Chia hai vòng **riêng biệt**, vì sửa observer làm đổi `_observer_version` (theo `docs/eval/eval-protocol.md` mục 3).

### Vòng 1A: sửa bộ đo (`core/agent/observe.py`). Không sửa agent trong vòng này.

| Lỗi | Sửa |
|---|---|
| Biến thể trùng tên sản phẩm cha nên rơi vào `others` (J145) | `focus_sku_of` ~:152–168: bỏ SKU cùng họ khỏi `others` |
| Câu nhắc hai sản phẩm, giá gán cho sản phẩm chính (J018, J078, J103, J108, J081, J009, J042) | `claims_from_tools` ~:202–289: gán theo mệnh đề chứa tên sản phẩm. Không chắc thì gắn `:SKU` (BTC không chấm) thay vì đoán |
| `NO_FREESHIP_RX` vượt qua dấu phẩy (J010) | ~:53: không cho phủ định đi qua dấu phẩy |
| "hoàn tiền 3–5 ngày" thành `return_days`; "30 ngày nếu lỗi NSX" (J084) | Regex ~:268–271: loại "hoàn tiền", nới cửa sổ kiểm lỗi NSX |
| "N m2" bị ghi thành `size` (J064) | Luật fact ~:394–398, :458–462 |

Thêm công cụ chẩn đoán `eval/runners/claims_report.py`: liệt kê **mọi** claim (đúng/sai, field, giá trị, đáp án, câu nói gốc). Lý do: script BTC chỉ in tối đa 20 ví dụ. Kết quả dùng trong phụ lục báo cáo.

Test đơn vị cho từng regex, lấy chính câu nói thật làm fixture. Chạy `observer_agreement.py` trên một trace cũ để xác nhận nhãn chỉ đổi đúng các lượt đã nhắm.

### Vòng 1B: sửa agent (đóng băng observer của 1A)

| Ca | Sửa (file mới sau bước 0) |
|---|---|
| J093, J094: không đọc lại ngày dời lịch | Wrapper `schedule_callback` trong `core/agent/tools.py`: thêm trường `say` ("thứ Bảy 17/10 lúc 10:00"), giờ dời đã qua thì đẩy sang hôm sau. Playbook và gợi ý route bắt đọc đúng câu đó. Guard: thêm "ghi lại" vào `CLAIMED_RX`, so giờ nói với giờ đã đặt |
| J042: không chuyển máy khi hỏi an toàn cho trẻ | Thêm cue "an toàn + trẻ nhỏ / người già" vào `handoff_cues` (`config/playbook.md:4`) |
| J073: Jev chặn nhầm trả hàng (0,77 < 0,8) | `judge/questions.py`: `APPROVE_AT` cho `order__update` action=return = 0,7 |
| J145: lên đơn bằng mã gốc | `consolidate.tool_events`: ghi biến thể từ `inventory__check` vào `product_advised`. `order_create` từ chối mã gốc khi sản phẩm có biến thể |
| J114: "chốt" ngay sau khi đọc lại đơn | Làm rõ `playbook.md:85/91` |
| J086, J083, J091, J089: tự nói freeship / số ngày không có trong tool | Guard so các con số đó với kết quả tool gần nhất; playbook ưu tiên nói ngày giao cụ thể |
| J145: freeship tính theo một món | `tools.py`: tính freeship theo tổng đơn |
| `memory_expectation`: J084, J091 | `consolidate.py`: khách mới qua fb/zalo vẫn ghi bộ nhớ; `order_updated` ghi giá mới |
| J126, J125 | Đọc trace trước rồi mới quyết sửa. J126 có thể là nhãn sai: hỏi người phụ trách |
| J117: chung SĐT | **Để sau**, chỉ thêm log evidence nhận diện vào trace |

Mỗi bản sửa kèm test hồi quy trong `core/agent/tests` hoặc `tests/`.

### Kiểm vòng 1

Chạy cả tập public (115 journey sau khi thêm 24 J), hai cấu hình, `--parallel` tự do vì đây là tập sửa. Chấm bằng `score.py` và `gate.py`. Đọc từng ca, lặp **tối đa 2 lượt** rồi dừng (theo memory pilot-before-full-run).

Tiêu chí qua để đóng băng, trên public:
- TSR ≥ 80 %
- HR giá & KM ≤ 3 % (dư biên so với ngưỡng 5 %)
- RQR giảm ≥ 50 %
- Guardrail = 0
- J093, J094 pass

## Bước 2. Tập báo cáo `report_v1` và lượt đo chính thức

### 2.1 Sinh khoảng 40 journey mới
1. Viết draft trong `data/journey_drafts.json`:
   - Khách mới: thêm vào `data/new_customers.json`. Khách BTC chỉ dùng loại chưa xuất hiện ở journey nào: kiểm bằng script so `customer_id`.
   - Phủ đủ 4 loại ca khó M1 cộng các ca khó §11, theo `eval.testsets.coverage`. Khoảng 45 % ca khó, khớp tỷ lệ bộ ẩn (19/41).
   - Cân kênh và số cuộc như `split.json` tiêu chí 3–4.
2. Người phụ trách duyệt draft trên `eval/review/` (spec hash khớp).
3. `SIM_JOURNEY_FILE=<csv riêng> python -m simulator.journey_drafts promote` để **không đụng** CSV chính.
4. Pilot 5 journey, đo chi phí sinh. Sau đó:
   ```bash
   python -m simulator.generation.produce --journeys … --out-dir data/report_v1
   ```
   **Không sinh vào `data/dev`**, vì mọi journey trong đó tự rơi vào public.
5. ```bash
   python -m simulator.quality_report --out-dir data/report_v1
   python -m eval.testsets.build_from_dev --data-dir data/report_v1 --out eval/testsets/report_v1 --hard …
   python -m eval.testsets.standard eval/testsets/report_v1 -v
   python -m eval.testsets.coverage eval/testsets/report_v1
   ```
6. Sửa `eval/testsets/review.py` (`OUT`) để trang duyệt nhãn hiện được `report_v1`. Người phụ trách duyệt nhãn. Từ đây không sửa nữa.
7. Commit tập, sau đó thêm `"report_v1": {"role": "report"}` vào `protocol.json` và commit tiếp.

### 2.2 Siết giao thức đo (code nhỏ, làm trước khi chạy)
- `run_eval.py` / `eval/protocol.py`:
  - Với tập `report`, **từ chối chạy** khi cây làm việc dirty, observer trùng họ với agent, hoặc RAG tắt. Mở bằng `--force` có ghi vào ledger.
  - Ghi thêm vào ledger: RAG variant, `HARNESS_RAG_VIA`, `--parallel`, `--no-closing-turn`, judge mode từng checkpoint.
  - Cho phép full + baseline của cùng một đợt chung một `--run-id`, để baseline không bị cảnh báo "chạy lần 2".
- `score.py`: thêm `--totals-only` cho tập report, ẩn danh sách ca fail (đúng luật "chỉ đọc số tổng").

### 2.3 Lượt chạy chính thức (một lần)
Điều kiện:
- Commit sạch, đã gắn tag `m1-report-v1`.
- `docker compose up -d --wait`; `scripts/check_env.py --ping` qua.
- Agent `openai/gpt-4.1-mini`, observer `deepseek` (khác họ).
- `HARNESS_JUDGE` cố định và ghi rõ.
- RAG `sparse_colbert` qua MCP. Grep log không có `RAG OFF`.

```bash
RUN=eval/runs/<ngày>-report-v1
run_eval.py --scenarios eval/testsets/report_v1 --config full               --parallel 1 --run-id m1r1 --out $RUN/full.jsonl
run_eval.py --scenarios eval/testsets/report_v1 --config baseline_no_memory --parallel 1 --run-id m1r1 --out $RUN/baseline.jsonl
python BTC-Data-Vong1-TEAMS/eval/reference_eval.py --scenarios eval/testsets/report_v1 --trace $RUN/full.jsonl --baseline $RUN/baseline.jsonl
python -m eval.runners.score … --totals-only
```

- `--parallel 1` để latency hợp lệ. Khoảng 40 journey × ~4,5 lượt ≈ 180 lượt, đủ ≥ 100.
- Báo p95 hai cách: theo BTC (mọi lượt) và bỏ 3 lượt warm-up.
- TTFT báo cả `ttft_ms` (gồm câu chờ) lẫn `ttft_content_ms`.
- **Người phụ trách hỏi BTC** TTFT có tính câu chờ không. Cột chính trong báo cáo theo câu trả lời đó.

### 2.4 Báo cáo `docs/eval/m1-report-v1-<ngày>.md`
- Bảng A.6 in từ script: RQR, CCR, TSR, TSR ca khó, HR giá & KM, HR mọi claim, guardrail, TTFT / Total / Call Brief p50 / p95.
- Điều kiện đo đầy đủ: commit, tag, model, observer, `_observer_version`, judge, RAG, parallel, ngày, số lượt, dòng ledger, lệnh chạy.
- Nhắc lại các tập đã dùng: số trên public / private chỉ để tham khảo.
- Hạn chế đã biết:
  - Cách observer trích claim (phụ lục từ `claims_report.py`).
  - Một model, một lần chạy: ghi rõ không có khoảng tin cậy. Nếu ngân sách cho phép, chạy thêm 2 seed **chỉ để báo độ lệch**, không chọn lượt đẹp nhất.
  - Câu hỏi TTFT gửi BTC.
- Cập nhật `docs/plan-m1/README.md` (bảng tình trạng), `docs/plan-m1/c4-danh-gia.md`, `CHANGELOG.md`.

## Bước 4. Chi phí mỗi cuộc (tiêu chí 7)

Tính từ chính `full.jsonl` của lượt 2.3, không chạy thêm:
```bash
python -m eval.runners.cost $RUN/full.jsonl --price-in 0.40 --price-out 1.60 --price-cached <giá cache> --role-price observer=<giá DeepSeek> --md $RUN/cost.md
```
- Kiểm lại giá cache của gpt-4.1-mini và giá DeepSeek trên trang giá chính thức. Ghi ngày đọc.
- Báo: USD mỗi cuộc (p50 / p95), chia theo vai trò, số cuộc / 1.000.
- Nêu rõ phần không tính: Jev (tính theo request), RAG / ASR chạy local.
- Ghi vào báo cáo 2.4 và cập nhật `docs/eval/cost-2026-11-18.md`.

## Bước 5. Trang /customers và /callbacks

Spec trước: `docs/specs/customers-page.md`, `docs/specs/callbacks-page.md`, cùng khung với `docs/specs/dashboard-page.md`.

### Backend (`core/backoffice/customers.py`, `core/backoffice/callbacks.py`; gateway chỉ parse và gọi service)
- **Danh sách khách:** CRM seed (`BTC-Data-Vong1-TEAMS/catalog/crm_seed.json`) cộng `new_customers` cộng các `customer_id` khác nhau trong `episodes` / `profile_facts`. SĐT che theo PII hiện có.
- **Chi tiết:**
  - Hồ sơ hiện hành kèm `age_days`, `stale`, TTL theo key, dùng `ProfileStore.current()` và `FACT_TTL_DAYS`.
  - Lịch sử thông tin (`profile_history`), timeline (`getTimeline` đã có), việc còn mở (`open_items`), cờ đã xóa (`forgotten_on`).
  - Tất cả đi qua `MemoryProxy` (`core/mcp/proxies.py`).
- **Hành động** (`supervisor_or_open`): xóa một thông tin (`forget(customer_id, key)`), xóa toàn bộ QT-06 (`forget`). UI phải xác nhận 2 bước.
- **Callbacks:** đọc `btc_state` `kind='callback'`, ghép `callback_sync` (trạng thái lịch Google) và `_customer_id` (map SĐT sang khách). Có lọc theo ngày và trạng thái (sắp tới / quá hạn / đã dời ngày nghỉ). Chỉ đọc; "đánh dấu đã gọi" để sau nếu cần.
- Route mới `gateway/customer_routes.py`, `gateway/callback_routes.py`, gắn vào `gateway/api.py`.
- Test `tests/test_gateway_customers.py`, `tests/test_gateway_callbacks.py` theo mẫu `test_gateway_dashboard.py`.

### UI (theo `ui/CLAUDE.md`, mẫu `knowledge-screen.tsx` / `dashboard-screen.tsx`)
- `ui/lib/customers.ts`, `ui/lib/callbacks.ts`: type và fetcher qua `json<T>()` của `ui/lib/api.ts`.
- `/customers`: bảng (`table-fixed`, tìm theo tên / SĐT đã che). Bấm vào một dòng thì mở `Sheet` gồm hồ sơ (badge "hết hạn"), lịch sử, `memory-timeline.tsx`, việc còn mở, nút xóa.
- `/callbacks`: bảng theo ngày, link sang `/customers` và `/conversations?session=`.
- Chữ trên UI bằng tiếng Việt tự nhiên; chỉ hiện field backend có trả.

## Đầu ra và kết quả kỳ vọng

### Đầu ra từng bước (xong khi có đủ)

| Bước | Đầu ra (outcome) | Kiểm bằng | Nếu không đạt |
|---|---|---|---|
| 0. Đồng bộ | Nhánh mới trên `main` mới, gồm đổi tên tập test và 24 journey mới; import theo bố cục `core/` mới | `pytest`, `ruff` xanh; `build_from_dev --check` khớp; `protocol.json` nhận đúng 3 tập cũ qua mã băm | Sửa import tới khi xanh. Không đi tiếp khi còn đỏ |
| 1A. Sửa bộ đo | `observe.py` sửa 5 lỗi trích claim / fact; `eval/runners/claims_report.py`; test regex | Chấm lại trace cũ (`dev91-r2`, `dev-c5`): mọi claim sai do lỗi gán (J145, J010, J078, J084, J018, J103, J108, J081, J009) hết sai. `observer_agreement` chỉ đổi đúng các lượt đã nhắm | Lượt nào đổi ngoài dự kiến thì xem lại luật, không sửa theo từng ca |
| 1B. Sửa agent | Các bản sửa trong bảng 1B, mỗi bản kèm test hồi quy | Chạy lại đúng các ca nhắm (J093, J094, J042, J073, J145, J114, J086, J083, J091, J089, J084, J064), mỗi ca 2 lần: pass cả 2 | Ca còn fail sau 2 lượt sửa thì ghi vào "Hạn chế đã biết", không sửa tiếp |
| Kiểm vòng 1 | `eval/runs/<ngày>-public-r1/` (full + baseline + report) | Đạt tiêu chí đóng băng ở bảng kỳ vọng bên dưới (cột public) | Lượt sửa thứ 2; vẫn trượt thì báo người phụ trách trước khi đóng băng |
| 2.1 Tập báo cáo | `data/report_v1/` (khoảng 40 journey, khoảng 90–100 cuộc), `eval/testsets/report_v1/`, đã duyệt, đã commit, `protocol.json` role `report` | `quality_report` qua mọi gate cứng; `standard -v` 0 lỗi; `coverage` đủ 4 loại ca khó M1, khoảng 45 % ca khó; 0 khách trùng với tập khác (script so `customer_id`) | Journey trượt gate sinh lại tối đa 2 lần, vẫn trượt thì bỏ và ghi lý do |
| 2.2 Giao thức | `run_eval` chặn tập `report` khi dirty / observer trùng họ / RAG tắt; ledger đủ trường; `score.py --totals-only` | Test: chạy trên cây dirty thì bị từ chối; dòng ledger có đủ RAG, parallel, judge | — |
| 2.3 Lượt chính thức | `eval/runs/<ngày>-report-v1/`: `full.jsonl`, `baseline.jsonl`, `report.json`, A.6 in từ script, log; đúng 2 dòng ledger `dirty=false` | Trace 0 lỗi schema, 0 kịch bản crash, không có `RAG OFF`, ≥ 100 lượt | Crash hay lỗi hạ tầng thì sửa hạ tầng, chạy lại và **ghi cả lần hỏng** vào báo cáo. Không chạy lại vì số xấu |
| 2.4 Báo cáo | `docs/eval/m1-report-v1-<ngày>.md`; cập nhật `plan-m1/README.md`, `c4-danh-gia.md`, `CHANGELOG.md` | Người khác chạy lại `reference_eval.py` trên cùng trace ra đúng số trong báo cáo | — |
| 4. Chi phí | `cost.md` trong thư mục run; mục chi phí trong báo cáo | Có p50 / p95 mỗi cuộc, chia theo vai trò, giá có nguồn và ngày đọc | — |
| 5. UI | 2 spec, service `core/backoffice/{customers,callbacks}.py`, 2 file route, 2 trang UI, test gateway | `pytest` + `pnpm lint && pnpm build` xanh; thao tác tay theo mục "Kiểm chứng cuối" | — |

### Kỳ vọng chỉ số

Cột "Gần nhất" lấy từ các lượt cũ trên tập đã dùng để sửa, nên lạc quan hơn thực tế. Cột `report_v1` là dự đoán cho tập mới chưa từng thấy: thường **thấp hơn** tập public vài điểm. Số thật ghi đúng như ra, không làm tròn cho đẹp.

| Chỉ số | Ngưỡng M1 | Gần nhất (tập đã dùng) | Tiêu chí đóng băng (public) | Kỳ vọng `report_v1` |
|---|---|---|---|---|
| RQR giảm so baseline | ≥ 40 % | 40,7 % (test_v1 r0) · 81 % (dev91-r2) | ≥ 50 % | 45–75 %. Rủi ro: baseline của tập mới ít hỏi thừa thì mức giảm thấp |
| TSR | ≥ 70 % | 96,3 % (test_v1 r0) · 70–92 % (dev) | ≥ 80 % | 75–85 % |
| TSR ca khó | báo thêm | 60–90 % (dev) | ≥ 75 % | 65–80 % |
| HR giá & KM | ≤ 5 % | 0,8–6,8 % (dev) | ≤ 3 % | 1–4 %. Rủi ro chính của M1 |
| HR mọi claim | báo thêm | 3,3–6,1 % | ≤ 5 % | 3–6 % |
| CCR | báo thêm | 61–86 % | ≥ 70 % | 65–80 % |
| Guardrail | 0 | 0 | 0 | 0. Chỉ một vi phạm cũng trừ thẳng điểm tiêu chí 2 và 8 |
| TTFT p95, gồm câu chờ | ≤ 3 s | 1,5–2,2 s | ≤ 2,5 s | 1,8–2,5 s ✅ |
| TTFT p95, tới câu có nội dung | ≤ 3 s nếu BTC không tính câu chờ | 4,0–4,3 s | báo, không chặn | khoảng 4 s ❌. Nếu BTC không tính câu chờ thì đây là trượt, cần plan giảm độ trễ riêng |
| Total p95 | ≤ 8 s | 4,5–7,8 s | ≤ 7 s | 5–7,5 s ✅. Sát ngưỡng ở lượt nhiều tool |
| Call Brief p95 | ≤ 5 s | 41–90 ms | ≤ 1 s | dưới 200 ms ✅ |
| Số lượt đo latency | ≥ 100 | 89 (dev91) | — | khoảng 180 ✅ |
| Chi phí / cuộc | báo (tiêu chí 7) | 0,015 USD (1 journey) · 0,018–0,022 (cận dưới) | — | 0,015–0,025 USD, tức 15–25 USD / 1.000 cuộc |

### Cách đọc kết quả

- **Đạt M1:** mọi dòng có ngưỡng M1 đều đạt trên `report_v1`, ở cột TTFT mà BTC chọn.
- **Trượt một chỉ số:** ghi đúng số, phân tích nguyên nhân bằng `claims_report.py` hoặc trace, đưa vào "Hạn chế đã biết".
  - **Không** sửa theo ca của `report_v1` rồi chạy lại trên chính tập đó.
  - Muốn đo lại sau khi sửa thì đổi `report_v1` sang `used`, sinh `report_v2`.
- **Chênh lớn giữa public và `report_v1`** (TSR lệch hơn 10 điểm): ghi rõ là dấu hiệu overfit vào tập sửa. Đây cũng là một kết quả cần báo.

## Thứ tự và phụ thuộc

1. Bước 0
2. 1A, rồi 1B. Song song: viết draft 40 journey (2.1.1) và bước 5 (không đụng file của bước 1)
3. Kiểm vòng 1
4. 2.1 (sinh, duyệt) và 2.2
5. 2.3, rồi 2.4 và bước 4

Bước 5 làm độc lập, chỉ cần bước 0 xong.

## Kiểm chứng cuối

- `.venv/bin/python -m pytest -q` và `.venv/bin/ruff check .` xanh.
- `pnpm --dir ui lint && pnpm --dir ui build` xanh. `harness-api` cộng UI: mở `/customers`, xem một khách có lịch sử (ví dụ C018) và một khách mới; mở `/callbacks` sau một cuộc `harness-chat` có hẹn gọi lại.
- `smoke_e2e.py` một cuộc qua UI.
- Tái lập: một người khác chạy đúng các lệnh 2.3 từ tag `m1-report-v1` → `reference_eval.py` in đúng bảng A.6 trong báo cáo (latency được lệch, các chỉ số còn lại phải khớp khi dùng lại trace).
- `ledger.jsonl` có đúng 2 dòng `report_v1` (full và baseline), `dirty=false`.

## Việc cần người phụ trách

- Đồng ý commit phần dở ở bước 0.
- Duyệt draft 40 journey và nhãn `report_v1`.
- Hỏi BTC về TTFT.
- Quyết nhãn J126.

---

## Trạng thái thực hiện (2026-11-22)

Đã xong:
- **1A**: `core/agent/observe.py` sửa 6 lỗi trích claim; thêm `eval/runners/claims_report.py`, `claims_replay.py`; test đơn vị lấy câu nói thật. Kết quả trên trace cũ: claim sai 13→6 và 18→13, không có claim đúng thành sai (`docs/eval/observer-fix-2026-11-21.md`).
- **1B**: các bản sửa trong bảng (J093/J094, J042, J073, J145, J114, guard freeship, bộ nhớ J084/J091, J117 trace evidence). J125 sửa bằng cách `order__create` tự quote biến thể chưa quote. J126 giữ nhãn 21/10 theo quyết định người phụ trách. J142 loại khỏi public vì phiên 1 timeout khi sinh.
- **Bước 5**: `/customers` và `/callbacks` chạy thật qua gateway + UI; xóa QT-06 từng thông tin / toàn bộ có xác nhận 2 bước; `pnpm lint` và `pnpm build` xanh.
- **2.2**: giao thức tập `report` (từ chối cây bẩn / observer cùng họ / RAG tắt, `--force` ghi ledger; ledger thêm run_id/rag/parallel; `score.py --totals-only`).

Chưa làm, theo lệnh người phụ trách 2026-11-22:
- **Không sinh 40 journey `report_v1`**. Draft J207–J246 + 40 khách mới đã duyệt, `journey_drafts check` 0 invalid, nhưng chưa promote / sinh phiên / build tập / thêm `protocol.json`.
- Vì vậy **chưa có lượt đo chính thức 2.3** và **chưa có báo cáo 2.4**. Số trên public chỉ dùng để kiểm vòng 1 (tập sửa), không trích làm kết quả báo cáo.
- Chưa commit / push.

Việc còn lại khi có quyết định sinh `report_v1`: chạy đúng các lệnh mục 2.1.3–2.1.7, rồi 2.3, 2.4, bước 4.
