# Changelog

## 2026-10-23 — AgentHarness grouping and alternate provider

- Grouped Huy's API/CLI, core modules, contracts, mocks, tests and docs in `AgentHarness/`.
- Added an OpenAI-compatible LangChain provider for a configurable gateway, with isolated `HARNESS_OPENAI_*` settings.
- Preserved BTC data, simulator, shared BTC contract copies and root `run_eval.py` compatibility entry point.

## 2026-10-23

- Added Huy harness MVP: explicit LangGraph workflow, LangChain Gemini adapter, fake model for offline tests.
- Added real local MCP commerce server wrapping unmodified BTC functions and a separate memory mock server.
- Added FastAPI JSON/SSE API, CLI, public-scenario runner, rule-based normalization/guardrails and BTC trace validation.
- Added draft internal integration contracts, runbook and automated integration tests.
- Memory/RAG remain mocks; buffered answers are delivered after output checks. Live Gemini evaluation was quota-limited.

## [Unreleased]

- C.5 knowledge base back to BTC data plus documents a person adds: the 7 documents of 2026-11-17 approved by the AI (`Huy_AI_delegated`) and their regression cases are removed, with the judge verdicts that cited them; the measurement page counts only reviews of documents still in the base.
- C.5 judge and gates, fixes from the KG20 staff run: a "the team already recorded no information" verdict must cite a document naming the product or model the missing fact names (`gap_judge._acknowledged`; a Samsung note had hidden a car-seat question); `same_as` treats other words for the same measure or part as the same fact; the duplicate / conflict check offers an explicit "addition" relation that never blocks, so a new detail the document does not mention is no longer called a conflict. KG06 in `knowledge_gap_20` is a real gap on main (its old expectation relied on a team document main does not have).
- C.5 measurement page: block ① shows the newest KG20 staff run (queue match before / after, which gate answered each simulated review, the turns and retrieved chunks of the questions that got a document, the other answers before / after), labelled as a one-run illustration; block ② marks a round pair measured before the knowledge base last changed as stale and folds it under "Lịch sử đo cũ"; the run list shows the official runs only, with a button for the fix-and-retry ones. `/c5/rounds` gains `status.staff_run` and `comparison.stale`.
- C.5 KG20 benchmark plays the staff member: `feedback_drafts.json` v2 gives each case a 👍/👎 with reason and note, then a decision on the queued question (add a document, dismiss with a reason, hand to a specialist, wait for a source), the gate the first attempt must meet (`expect_gate`: ok, conflict / duplicate, needs_official_fact, not_publishable) and what the staff does when blocked (`on_block`). The only new shop fact is KG15 (gift voucher valid 30 days, no minimum order; set by the team for the demo); unsourced gaps now wait in the queue instead of getting a "no information" document. `scripts/c5_knowledge_gap_20.py feedback` sends the official-fact and conflict acknowledgement fields, records which gate answered (`feedback_applied.json`, `feedback_report.md`) and takes `--confirm-reviewed NAME`.
- C.5 measurement page ("C.5 tới đâu", was "So sánh hai vòng"): a status block against the brief (feedback sources, the loop, human approval with decisions signed by an AI counted, proof by numbers), block ① for the answer-level C.5 measurement (empty until the gap case set is run), and block ② with the BTC metrics of the newest round 0 / round 1 pair judged by the rollback gate (`reflection.gate`): a change is called worse only past its noise limit, and the number of runs per round is shown. `/c5/rounds` gains `comparison` and `status`.
- C.5 gates on the way into the knowledge base:
  - Approvals need a person: adding, editing or removing a document, adjudicating an answer test and deciding on a lesson require a logged-in supervisor even with `AUTH_REQUIRED=false` (`C5_REVIEW_LOGIN`, default on; `gateway/deps.py: c5_reviewer`), and a reviewer name that reads as an AI or a delegation ("Huy_AI_delegated", "Claude") is refused (`knowledge_gap.person`). The health check now runs on every path in: `/c5/candidates/{id}/review` takes `official_fact`, and `/publish` re-checks a review made elsewhere.
  - Agent misses are split by cause: for an "the data already answers it" verdict, the cited chunk is compared with what the search returned on that turn (`raise_rules.miss_cause`): search missed it, agent skipped it, the turn did not search, or the answer is in the catalog / promotions. Shown in a new "Lỗi trợ lý / tìm kiếm" tab with the count of search misses.
  - Duplicate / conflict check: before a new answer is reviewed in, one model call compares it with the closest shop documents (word overlap, internal and superseded documents left out) and keeps a finding only when its quote is really in the document; an answer saying "no information" about something a document states counts as a conflict (the KG15 case). The reviewer must confirm having seen it (`conflicts_ack`) before it is added (`core/backoffice/improve/knowledge_conflict.py`, `C5_CONFLICT_CHECK`, default on).
- C.5 eval: `eval/testsets/c5/manifest.json` indexes every existing case that bears on C.5 (88 entries: out-of-docs, not-sold, internal and handoff scenarios from `public`/`private_v1`/`private_v2`, the 20 KG20 queue cases, the 25-scenario gap-detection set, 7 knowledge regressions, 13 BTC RAG unanswerable/restricted questions). Built by rule with `python -m eval.testsets.c5_collect` (`--check` for staleness); sources are referenced by path and sha256, never copied or edited. Restored the gap-detection inputs that `eval/runners/c5_gap_eval.py` needs (`eval/c5_gap_set.json`, `eval/testsets/c5_targeted/`, labelling guide, AI labels and blank human label sheets, round-0 report of 2026-11-29).
- UI: public landing page at `/` (was a redirect to `/conversations`; not gated by `proxy.ts`): speaking glass orb with captions over a scroll-driven bowl glow, pinned letter-by-letter statement, dark split with a glass Call Brief, business impact from the final `private_v2` run (orders, handoffs, callbacks, LLM cost) and an estimate calculator with its assumptions stated. Code in `ui/components/landing/`, CSS in `ui/app/landing.css`; `ui/.vercelignore` for hosting the UI on Vercel.
- Architecture docs: one folder per topic (`overview`, `harness` (was `pipeline`), `memory`, `rag`, `mcp`, `voice`), each with a README describing its draw.io diagram (`.drawio` + exported `.png`); the old SVG/JPG diagrams and their generators are removed (`identity/`, `input/` keep theirs); the root README links the diagrams.
- Guard: Jev verify is `on` (blocking) for a reply that states something risky: unbacked promise, policy number, compatibility or medical opinion; a blocked reply is regenerated once, then replaced by a fixed line and filed as a C.5 ticket. A blocked promise is replaced according to the customer's last line (ask a callback time, say goodbye, or ask what else).
- Agent: input rules for rule-breaking, off-topic and do-not-contact turns; no policy search on greetings; exchange, repeat-order and variant checks on the order tools; a mild adult health question is asked about before a transfer.
- Eval: `private_v2` run of 2026-11-28 with blocking verify; the observer no longer counts the customer's sentences or offers as repeated questions, and "not yet in stock" is read as out of stock.

- Submission docs: `scripts/run_btc.sh` runs install, policy index, both configs and scoring in one command; README lists hardware, data initialisation and the model of every component; `.env.example` names the local ASR / TTS variables; `dataset-report.md` regenerated for 360 sessions with audio, noise, industry, quality-gate and PII figures.
- Trace: `tool_calls[].args` carry the executed arguments (`customer_phone`, the full handoff brief); write calls the harness refused before sending are listed in `_guardrail_events`, not in `tool_calls` (BTC answers 11/2026). A handoff brief no longer sends null `channel` / `escalation_reason_detail`.
- Eval: `run_eval.py` (and `run_samples`, `run_rag_qa`) stop with exit 5 when a probe search returns no policy documents, instead of running without RAG; `--rag none` is the explicit opt-out.
- Setup: `rag` extra in `pyproject.toml` (installed by `install.sh`), `scripts/init_data.sh`, `check_env.py` checks the keys of `HARNESS_RUNTIME`'s file; the indexer reports an exact point count and takes `--no-report`.
- Docs: submission evaluation report `docs/eval/bao-cao-danh-gia.md`; README rewritten as an install / run / grading guide, measurement conditions live in the report; dataset description also lists the test sets and the audio source.
- Agent: the closing turn creates an order only after the customer confirmed the read-back (PB-09); callbacks use a two-week calendar and the switchboard hours, an hour without a day stays on the call date; "xác nhận đơn này" after a read-back keeps the order intent; multi-item totals come from `pricing__quote_order`; the return policy follows the order's `created_on`; expired promos are said when the customer asks for a discount.
- Memory: size and colour keep one value (the latest choice); spare parts are not the advised product; `pricing__quote_order` lines are remembered as quoted products.
- Eval: `HARNESS_RUNTIME=config/runtime.json` runs `run_eval.py` with the deployed runtime config (models of every role, Jev modes); README §4 tells BTC how to reproduce it.
- ASR eval: `hypotheses.json` entities now come from rules plus one LLM call per dialogue (`eval/runners/asr_entities.py`, `asr_hypotheses --entities llm`), covering BTC's money/fee/warranty/size keys; D01–D04 entity accuracy 34.5% → 86.2% (submission path) with WER unchanged.
- Test Console: **Reset memory** button under the caller picker (`POST /console/reset-memory`, `LongTermMemory.reset`) wipes what earlier test calls wrote, so a CRM customer starts again from the BTC seed and a typed number is a first-time caller again.
- Voice: amounts with a spoken tail ("5 triệu hai trăm nghìn", "5 triệu rưỡi", "5 triệu 20 nghìn") are normalized correctly; `whisper_cpp` turns get the Whisper normalization pass, and the `ASR_*` environment no longer changes how chat text is handled.
- Voice: the agent reads the normalized transcript and the UI shows it.
- Test Console: the ASR picker names `whisper_cpp` when it is running; the setup panel folds from a header button (⌘B).

- README shortened to setup, run and test; voice options, whisper.cpp and the C.5 test database moved to `docs/commands.md`.

- README: one command set for macOS, Linux and Windows (Git Bash), run from the repo root with `uv run --no-sync` (no venv activation).

- `setup_gpu.sh` creates the venv with Python 3.12 and stops on an unsupported one: the CUDA 12.4 torch wheels have no Python 3.14 build.

- `setup_voice.sh` keeps the ASR backend, whisper.cpp settings and prompt switch of an existing `.env.voice` (backup in `.env.voice.bak`) and takes `--asr-backend whisper_cpp` (downloads the pinned ggml model unless `--asr-cpp-model` is given; picked by default on a first Mac setup with whisper-server); paths in `.env.voice` are quoted (a repo path with spaces broke `run_voice.sh`); `run_voice.sh` says when the ASR model failed to load; README covers whisper.cpp, `harness-api` alone and the C.5 test database.

- Guard: a reply that asks the customer for a size, colour or detail is no longer cut as a bare waiting phrase (`stall`).

- Size / colour (playbook 2026-11-27.2): `inventory__check` refuses a variant nobody named (`variant_not_chosen`, with the in-stock choices), so the agent asks instead of picking one; the playbook forbids "as you said" for things the customer never said.

- Voice latency: the server voice path starts the ASR when the caller pauses (`MaybeEnd`, 0.3 s) and uses that transcript if nothing more is said (`VOICE_EARLY_ASR`); new ASR backend `whisper_cpp` (a local `whisper-server`, started by `run_voice.sh`; `ASR_CPP_MODEL` / `ASR_CPP_URL` / `ASR_CPP_AUDIO_CTX`). Numbers: `docs/eval/reports/2026-11-27-voice-latency.md`.

- Callback booking (playbook 2026-11-27.1): `schedule__callback` only when the customer wants the agent to call and gave an hour or a part of the day; a date alone → ask the hour; "I'll call you back" → offer to book, don't book. The tool refuses (`missing_time`) while no customer turn names an hour or a part of the day (not on the closing turn). Tool description and router hints say the same.
- Less "Dạ": after a harness filler the model's leading "Vâng" is dropped too, the voice harness lines (`core/voice/phrases.py`) vary their openers, and the prompt asks not to open every turn with "Dạ" or end every sentence with "ạ".

- Harness filler: the model's reply no longer repeats "Dạ" after it; no filler at once when the customer objects or corrects ("đâu có", "ủa", "sao lại", "nhầm / sai rồi", "không phải vậy / màu …") or only names a clock time (a time with "gọi / nhắn" still counts); the lines now follow the task (lookup / order / callback / wait), from the customer's words or the tool called. A barge-in after a filler still stores what was heard. Cue hit counts: `docs/eval/reports/2026-11-27-filler-cue.md`.

- RAG: BGE-M3 loads from the local cache without calling the Hugging Face Hub (a broken IPv6 route made `mcp-knowledge` miss the 60 s startup limit); `HF_HOME` / `HF_HUB_OFFLINE` / `HF_ENDPOINT` now reach the MCP servers.

- Setup on macOS Apple Silicon, Linux and Windows (Git Bash): voice scripts find `.venv/bin` or `.venv/Scripts`, use `sha256sum` or `shasum`, set UTF-8, write Windows-readable paths and install CUDA torch on Windows with the `gpu` profile; `.gitattributes` keeps `*.sh` in LF. `.env.example` is regrouped (dead variables removed, machine voice settings only in `.env.voice`), and `harness-api` now reads `.env.voice` before `.env`. The web UI reads `API_URL` / `AUTH_JWT_SECRET` / `AUTH_REQUIRED` from the root `.env` (`ui/.env.local` and `ui/.env.example` removed). README lists the supported OS and uses one command set with per-OS dropdowns.

- ASR: PhoWhisper removed. Whisper large-v3-turbo is the only model: `ASR_MODEL` / `ASR_BACKEND=phowhisper` now raise an error, the Test Console lists only `whisper_turbo`, `setup_voice.sh` / `setup_gpu.sh` no longer offer it, `eval/runners/run_asr.py` gets `core-whisper-turbo[-prompt]`. Voice and input diagrams redrawn with Turbo; `models/voice/asr/PhoWhisper-small` deleted. Old PhoWhisper numbers stay in the benchmark reports as history.

- Voice input on the server in layers (`core/voice/stream/`, plan `docs/architecture/voice/voicestream/phan-tang.md`): L0 audio in (DeepFilterNet3 for the VAD branch only, the ASR always hears raw audio; optional high-pass / AGC), L1 VAD (Silero + level gate, no time rules), L2 endpointer (`silence` or `dual_gate`, raises `MaybeEnd` before the turn closes), `StreamSession` for one call, and L5 stereo recording + post-call metrics (latency p50/p95/p99, talk-over, premature / late endpointing; off unless `VOICE_RECORD=true`). Replaces `core/voice/frontend.py` (same results on the T0 check, 190/259 turns). Not wired into the gateway yet. Benches: `experiments/audio_frontend/bench_stream.py`, `bench_l5.py`. Bench of denoisers × VADs on the team's audio mixed with DEMAND noise: `experiments/audio_frontend/`, report `docs/eval/reports/2026-11-26/audio-frontend-2026-11-26.md` (turns right in noise: 56% today → 75.5%).

- Test Console: a voice call mode next to chat, on the CRM picker (no typing a phone number): an agent orb that moves with the voices, both sides' words below it, mic and barge-in controls. The call logic is shared with `/call`.

- Test Console: a mic button in the chat box. Speech shows in the box while speaking (a phrase closes at each pause, the open one in grey), with a voice waveform under it; stop, check, then send.

- Web UI: new look on every page, Apple style with liquid glass (pastel page, clear glass, light and dark). A glass pane glides to the picked item in menus, sidebar and lists. Inbox decluttered: three-line rows, floating chat bars, the Copilot switch in the composer, the picked row changes at the click. Dashboard rebuilt with animated charts (count-up, segmented outcomes, rings, calendar, day bars). The ⌘K palette has a capped height and scrolls.

- Copilot: "Sửa giúp" fixes the sentence being typed from its alerts and four tone buttons rewrite that same sentence (`CallAgent.revise`, `POST /calls/{id}/copilot/revise`); quantity, payment, address, callback time and notes can be changed on the action card before approving; the card warns about an address that does not match what the customer just said; Dashboard shows how each staff member uses suggestions.

- `order__create` ships to the address the customer last gave: an invented `[ADDRESS_n]`, a pointer ("địa chỉ cũ") or an older address in the turn where another was named is sent back with the customer's words; a street name said to confirm becomes the full address. Measured with `eval/runners/address_cases.py`.
- Customers page: the profile panel closes again (X, Esc, backdrop).

- Reflection (C.5 M2): lessons after calls, checked (evidence, no numbers, no promises, no copying from a call that broke a policy), approved by a person on `/knowledge-gaps`, rolled back when a round gets worse (`core/backoffice/improve/reflection.py`, `HARNESS_LESSONS`, off by default).
- `order__create` no longer ships to a remembered address past its TTL that the customer has not confirmed in the call (`address_unconfirmed`), nor to an unresolved `[ADDRESS_n]` token. New case J168.

- Voice (C.2 M2): barge-in behind a switch on `/call` (the stored reply is cut to what the customer heard), latency runner `eval/runners/run_voice.py` (TTFA p95, calls at once). Long calls: older turns are compressed to about 3,000 characters without a model call.

- RAG: ids of internal chunks the search matched but withheld go to `retrieval.withheld`; `run_rag_qa.py` counts them (Recall@5 88.1 → 94.9%, `restricted` 20 → 80%). A filler no longer says "mình".
- ASR dataset: 45/202 sessions have a noisy version (`simulator/audio/noise.py`, `data/asr_team/noise.jsonl`). End-of-call extraction keeps objections with their handling, quoted commitments and sentiment as episode events.

- Copilot (C.6 M2): per-call mode where the agent drafts and a staff member sends; write tools (order, callback, handoff, data deletion) wait for approval (`core/agent/copilot.py`, `gateway/copilot_routes.py`, `ui/components/copilot/`). Replies are checked before sending by the guard and by policy rules with citations (`core/assist/`). The automatic graph and `run_eval` are unchanged.

- `seed_history` follows BTC's answer (11/2026): `facts` is a list of `{field, value, as_of}` (the runner crashed on it before; dict still accepted), sessions load in date order and the newest `as_of` wins, `interest_sku` becomes a `product_advised` event, empty `facts` → address and room area taken from `summary`. Tests in `core/memory/tests/test_seed_history.py`.

- BTC package v2 (11/2026) applied to `BTC-Data-Vong1-TEAMS/`: `reference_eval.py` (RQR `null` when the baseline is 0, `by_type_recall@5` for `unanswerable` / `restricted`), `asr/ground_truth.json` (D01 multi-value `sku` / `price_vnd`, D02 = same woman as D01), README, `asr/make_audio.py`, the D01–D04 script and the Q&A docx. `core/knowledge/rag_eval.py` reports the two new types; `eval/runners/score.py` prints BTC's RQR note; `data/asr_btc/ground_truth.json` rebuilt (0 turns differ from BTC now).
- C.4 M2: Tool-Call Accuracy (`eval/runners/tool_accuracy.py`, written by `score.py` as `team_metrics`, shown on the dashboard); LLM-judge with BTC's rubric on agent traces + human labelling sheet + Cohen's kappa (`eval/runners/judge_agreement.py`, sheet `eval/labels/judge_sample.json`); `run_m2.py --config baseline_no_memory`. Official runs use `private_v2`, `report_v1` dropped (docs updated). Report: `docs/eval/reports/2026-11-24/c4-m2-metrics.md`.
- Price claims: `claims_from_tools` / `facts_used` read amounts said in words too (`guard.said_amounts`: "4 triệu 890 nghìn đồng"); HR price & promo was empty since the agent reads prices out.
- `decision_maker` must name another person (relation word: chồng, mẹ, sếp…); `"true"` or the caller's own name are dropped; both extraction prompts say so.
- Input normalization: a lone number word inside a place name ("Ba Đình", "hai bà trưng", "Bảy Hiền") is no longer turned into a digit (J167 had "3 Đình" in the order address and memory).
- Memory C.1 (TTL / provenance / poisoning): a profile fact past its TTL is shown in the Call Brief with its old value to confirm once ("vẫn … đúng không ạ?"), not asked openly; `profile_facts` gets `source` (`turn` | `llm` | `seed`) and `source_turn`; the same value said again restarts the TTL and moves the provenance to that call. Test set: J065 (address TTL) and J035 (shared phone, writes go to C035) get `memory_expectation` via `overrides.json`; new hand case `eval/testsets/add_2026-11-24/public/J167.json` (customer claims a lower past price). Run: `docs/eval/reports/2026-11-24/c1-memory.md`.
- `handoff__transfer` joins `STRICT_TOOLS`: a handoff the judge refused twice in a turn ends with a fixed reply instead of running (BTC counts a call that reached the tool as over-escalation; a blocked one is not in `tool_calls`).
### Added
- Test Console (`/test-console`, site riêng cho tester): chọn kênh / khách từ CRM hoặc số mới, đổi model LLM và ASR, xem từng bước graph theo thời gian thực và memory trước / trong / sau cuộc gọi. API `/console/*` và `POST /calls/{id}/turns?steps=1`. Spec `docs/specs/test-console.md`.

### Changed
- Agent: `with_retry` của lời gọi model chỉ thử lại lỗi tạm thời (empty reply, 429, 5xx, mạng); lỗi 400 báo ngay thay vì tốn ~6 giây rồi mới xin lỗi. OpenAI `gpt-4o*` giới hạn `max_tokens` ở 16384 khi `OPENAI_MAX_OUTPUT_TOKENS` đặt cao hơn.
- Voice / ASR: Whisper large-v3-turbo (`ASR_BACKEND=whisper_turbo`) là mặc định cho mọi profile của `setup_voice.sh` (GPU NVIDIA, Apple Silicon, CPU), kèm prompt theo domain (`ASR_PROMPT_ENABLED=true`); PhoWhisper-small chỉ còn là tuỳ chọn nhẹ (`--asr phowhisper-small`). Chuẩn hóa riêng cho Turbo ở `core/normalization/whisper_normalizer.py`; khớp tên sản phẩm chỉ bằng luật và từ điển, bỏ tầng so âm (`core/normalization/entity_matching/`, `HARNESS_PHONETIC_ENTITY_MATCHING`). Bỏ faster-whisper khỏi pipeline ASR.
- `scripts/setup_voice.sh`: thêm lựa chọn `whisper-turbo`, bỏ `whisper-small` / `whisper-base`, ghi `ASR_PROMPT_ENABLED=true` vào `.env.voice`.
- `.env.example`: mặc định `HARNESS_PROVIDER=openai`, `OPENAI_MODEL=gpt-4o-mini`, `OPENAI_MAX_OUTPUT_TOKENS=4000` (gpt-4o-mini nhận tối đa 16384 token output, đặt 20000 thì OpenAI trả 400 và agent chỉ xin lỗi); khối voice mặc định Whisper large-v3-turbo + `ASR_PROMPT_ENABLED=true`. `gpt-4o-mini` thêm vào danh sách model mẫu (`core/llm/store.py`); mỗi máy chọn nó cho từng vai ở trang Models (cấu hình nằm trong DB).
- README rút gọn theo thứ tự yêu cầu → cài đặt và env → chạy từng phần → lệnh theo đề BTC → link docs. Phần lệnh dài (vLLM, harness-chat, simulator, feedback M1, Knowledge Gap Loop) chuyển sang `docs/commands.md`.

### Fixed
- `core/agent/normalize.py` thiếu `import os` sau khi gộp main (gây `NameError` ở `normalize_text`).
- Ruff sạch lại (import thừa, f-string không placeholder, biến không dùng); test không còn bị `ASR_*` trong `.env` làm hỏng (fixture ở `conftest.py` gốc); `KNOWN_ITN_MISSES` cập nhật theo lexicon mới (còn 1 ca S146-T010, trước 11 ca); `jiwer` thêm vào extra `asr`, test WER bỏ qua khi chưa cài.

### Added
- Hai trang vận hành (M1, C.6): `/customers` xem hồ sơ, tuổi / TTL từng thông tin, lịch sử thay đổi, việc còn mở,
  timeline; xóa một thông tin hoặc toàn bộ dữ liệu QT-06 (supervisor, xác nhận hai bước). `/callbacks` xem lịch gọi
  lại theo ngày / trạng thái, ghép trạng thái Google Calendar và link sang khách. Gateway `gateway/customer_routes.py`,
  logic `core/backoffice/customers.py` / `callbacks.py`, UI `ui/components/{customers,callbacks}/`.
- `memory__forget` nhận `key`: xóa một thông tin mà không đánh dấu khách đã xóa; `LongTermMemory.forget` /
  `MemoryProxy.forget` trả số dòng đã xóa.
- Giao thức đo: tập `report` từ chối chạy khi cây bẩn, observer trùng họ với agent hoặc RAG tắt (mở bằng `--force`,
  ghi vào ledger); ledger thêm `run_id`, `rag`, `rag_via`, `parallel`, `no_closing_turn`, `forced`; full + baseline
  cùng một `run_id` tính là một đợt. `score.py --totals-only` ẩn danh sách ca fail cho tập report.
- 23 journey mới vào public (J110/J138/J146–J166; J142 loại vì timeout). J138 dùng C039 trùng khách với test — ngoại lệ đã biết, ghi trong `split.json` và `protocol.json`.
- 40 journey nháp `report_v1` (J207–J246) và 40 khách mới C201–C240 trong `data/journey_drafts.json` /
  `data/new_customers.json`; trang duyệt nhãn nhận thêm `report_v1`. Chưa sinh phiên, chờ người phụ trách duyệt.
- Bổ sung 10 journey đã duyệt (public 9, private 1: J138): 23 phiên ở `data/sim_2026-11-21/`, kịch bản ở `eval/testsets/add_2026-11-21/`. Tier A của public tăng từ 22 lên 26/31. Báo cáo: `docs/eval/reports/2026-11-21/test-v2-bo-sung-2026-11-21.md`.

### Fixed
- Bộ đo (vòng 1A): phủ định freeship không vượt dấu phẩy; freeship "riêng" của một món; câu "chưa có thông tin"
  không thành claim; `return_days` không lấy từ thời gian hoàn tiền / ngày làm việc / lỗi nhà sản xuất; biến thể
  trùng tên sản phẩm cha không gán sai giá; "40m2" không thành size. Thêm `eval/runners/claims_report.py` (mọi claim)
  và `claims_replay.py` (chạy lại luật trích trên trace cũ).
- Agent (vòng 1B): đọc đúng giờ hẹn trong `say` của `schedule__callback` và guard so giờ nói với giờ đã đặt; cue
  chuyển máy khi hỏi an toàn cho trẻ nhỏ / người già; ngưỡng Jev trả hàng 0,7; "chốt" ngay sau khi đọc lại đơn tạo
  đơn luôn; `order__create` từ chối mã gốc khi có biến thể và tự báo giá biến thể chưa được quote (giữ KM); guard
  freeship theo tổng đơn; ghi bộ nhớ cho khách mới qua Fanpage / Zalo; `order__update` đổi size ghi giá mới.
- Trace ghi `_identity` (trạng thái, nguồn, evidence) ở lượt đầu để đọc ca dùng chung SĐT (J117).
- `schedule__callback` nhận `requested_at`: lịch bị đẩy sang khung làm việc vẫn lưu giờ khách yêu cầu vào
  `btc_state.moved_from`, nên `/callbacks` thấy lịch đã dời (không chỉ lời báo).
- `order__create` trả `missing_address` khi chưa có địa chỉ giao (J154: lượt đóng cuộc tạo đơn dù khách chưa cho địa
  chỉ); bỏ cue chuyển máy `quan ly` đứng một mình (khách hỏi "quản lý duyệt giảm chưa" bị chuyển máy thừa).
- Kết quả vòng 1 trên `public` 114 journey: TSR 86,0 %, HR giá & KM 3,9 %, RQR giảm 42,9 %, guardrail 1. Vòng 2
  (lượt cuối theo quy tắc dừng): TSR 86,8 %, HR giá & KM 1,3 %, RQR giảm 54,3 %, guardrail 0, TTFT p95 2,4 s;
  J093/J094 fail trong lượt này. Kiểm riêng sau vòng 2: J093 2/2 pass, J094 1/2 pass, nên chưa đóng băng. Total p95
  8,12 s còn trên ngưỡng 8 s. Chi tiết `docs/eval/reports/2026-11-22/round1-public-2026-11-22.md`.
- Simulator:
  - Cuộc gọi lại: lượt đầu của agent giả lập mở bằng câu xác nhận cuộc trước (PB-01).
  - Judge G01 bắt được khách giả lập lệch goal.
  - `update_address` tính là `doi_size`.
  - Beat của nháp J142–J166 đã được đưa vào prompt khách.
  - Request LLM có timeout (`SIM_LLM_TIMEOUT_S`, mặc định 300 s).
- Vai `extractor` chọn trên trang Models nay thật sự được dùng để ghi long-term memory. Trước đây, khi memory chạy qua `mcp-memory` (mặc định), server tự dựng model theo `HARNESS_PROVIDER` của `.env` và bỏ qua lựa chọn đó. Giờ lần trích cuối cuộc chạy ở harness (`core/memory/consolidate.py: extract_call`), `memory__consolidate` nhận kết quả trong `extracted` và chỉ ghi. Server MCP không gọi LLM nên không còn nhận key model. Cuộc gọi xếp hàng chờ (`pending_consolidate.jsonl`) mang theo `extracted`; hàng cũ không có `extracted` vẫn ghi được, episode để mở cho `core.memory.sweep`.

### Changed
- Sắp lại `core/` theo việc (ADR `docs/architecture/decisions.md`), chỉ dời và đổi tên, không đổi logic: `core/loop` → `core/agent`; `core/loop/llm.py` + `config/llm_config.py` + `core/llm_registry/` → `core/llm/` (`factory.py`, `settings.py`, ...); `core/loop/knowledge.py`, `versions.py`, `core/kb`, `core/rag_sparse_colbert`, `core/rag_eval.py` → `core/knowledge/` (`retriever.py`, `chunk_meta/`, `sparse_colbert/`); `core/btc_tools.py` / `btc_state.py` → `core/btc/`; `core/tracing.py` / `usage.py` → `core/observability/`; `core/auth`, `core/ops`, `core/c5` → `core/backoffice/` (`c5` thành `improve`, lệnh `python -m core.backoffice.improve`; route `/c5/*`, env `C5_*`, schema Postgres `c5` giữ nguyên); `GPU_VLLM/` → `tools/gpu_vllm/`.
- `core/rag_hybric_colbert` → `experiments/rag/rag_hybrid_colbert`; `--rag hybrid_colbert` không còn chọn được trong agent.

### Added
- Thêm provider `vllm` tương thích OpenAI cho Agent và Models registry, dùng endpoint riêng qua SSH tunnel; hỗ trợ chat và tool calling.
- Thêm `GPU_VLLM`: dashboard local theo dõi GPU và process qua SSH, quản lý vLLM, model và log; không lưu credential trong source.
- MCP ngoài (điểm thưởng đề): Google Calendar (`@cocal/google-calendar-mcp@2.8.1`) và Google Sheets (`mcp-google-sheets@0.6.3`) qua service account, client riêng khởi động nền (`core/integrations/`, `docs/architecture/mcp/README.md` mục 4c).
  - `schedule__callback` kiểm lịch team còn trống (`get-freebusy`); kín thì `slot_busy` kèm 3 giờ trống, agent hỏi khách. Guard không ép đặt lịch sau `slot_busy`.
  - Lịch gọi lại → sự kiện trên lịch team (`GOOGLE_CALENDAR_SYNC=on`, mặc định tắt; chỉ lịch đặt sau khi bật; không trùng; không gửi tên / SĐT đầy đủ / ghi chú).
  - Bảng giá: đổ `products.json` sang tab `bang_gia`, đối chiếu định kỳ với catalog; agent vẫn báo giá từ mcp-catalog.
  - `GET /integrations`, price-check, calendar sync / reset; Dashboard có hai dòng Google; `check_env.py` mục Google.

### Added
- Giao thức đo (`docs/eval/protocol.md`, 2026-11-19): `eval/testsets/protocol.json` (vai trò sửa / báo cáo / đã dùng theo mã băm nội dung), `eval/protocol.py` + sổ `eval/runs/ledger.jsonl` (mỗi lần `run_eval` ghi commit, observer, phiên bản bộ đo; banner nói tập là sửa hay báo cáo), `_observer_version` (mã băm `observe.py`) trong trace, tổng kết lượt observer lỗi (`llm_failed`) cuối lần chạy. Phát hiện: `test_v2` giống `test_v1_1` từng byte và cả hai, cùng `test_v1`, đã dùng để sửa nên hiện **chưa có tập báo cáo sạch**.
- `eval/runners/observer_agreement.py`: phát lại trace qua nhiều observer trên cùng văn bản, đo đồng thuận (intent, claim, slot câu hỏi, `facts_used`). 2026-11-19, 89 lượt, gpt-4.1-mini và deepseek-v4-flash: claim giống nhau gần hết, `facts_used` trùng 0,80, intent 70/89.
- `eval/runners/observer_worksheet.py`: mẫu 40 lượt để người gắn nhãn đúng cho observer (`eval/labels/observer_sample.json`, chưa gắn) và chấm precision / recall từng observer.

### Changed
- Provider vLLM: thêm `VLLM_TIMEOUT` (120 giây), nhiệt độ riêng `VLLM_TEMPERATURE` (ưu tiên hơn `HARNESS_AGENT_TEMPERATURE`, khai rỗng để bỏ tham số), giảm output mặc định xuống 512 token cho model context ngắn. Trang Models ghi đúng key tùy chọn và lọc model không phân biệt hoa/thường.
- Observer riêng cho eval (2026-11-19): `HARNESS_OBSERVER_PROVIDER` / `HARNESS_OBSERVER_MODEL` đặt model của bước trích intent, câu hỏi, claim chính sách và facts mỗi lượt, tách khỏi agent (`core/loop/llm.py: build_observer`, vai `observer` của `RuntimeConfig.from_env`). Lý do: HR / RQR / CCR tính từ các nhãn này; cùng model với agent thì agent tự chấm, và tối ưu theo số đo dễ thành overfit vào chính bộ trích của nó. `run_eval` ghi `observer=` ở dòng đầu và cảnh báo khi trùng agent, trace ghi `_observer_model`. Claim giá / KM / tồn kho / freeship vốn từ luật, không đổi. Số đo trước ngày này là tự chấm.
- Playbook 2026-11-18.1: chưa có địa chỉ giao thì không tạo đơn (BTC `policy/playbook-telesale.md`: đọc lại cả địa chỉ trước `order.create`); hỏi gộp thanh toán + địa chỉ một câu; khách hẹn gửi địa chỉ sau thì hẹn gọi lại (dev J018: đơn tạo ở call_1 làm mất KM RUN-10 của call_2).
- Jev (questions 2026-11-18.1):
  - Guard được ép gọi `order__update` khi câu trả lời hứa làm thủ tục đổi / trả mà chưa gọi tool (dev J073). Lời gọi bị ép qua checkpoint approve với câu hỏi mới `update_requested`; `order__update` vào `BLOCKING_TOOLS` và `STRICT_TOOLS`.
  - Câu dự phòng "unbooked" theo đúng tool: hết dùng câu "em đang đặt lịch" cho đơn hàng.
  - Verify thêm cặp `policy_number_claim` / `policy_number_in_evidence` (cờ `unverified_policy_number`), `promise` không tính câu chào kết thúc (dev J067).
  - Hiệu chuẩn `eval/runners/run_judge_cases.py`: 31/33 (ca fail cũ "đọc lại 2 máy, gọi 1 máy" có từ khi chỉ `confirmed` quyết định đơn; J083 lưng chừng).
- Mô tả tool `order__update`: nghĩa từng field kết quả (`refund_days` là thời gian hoàn tiền, `extra_payment_vnd` > 0 thì không nói "không phát sinh phí"); kết quả kèm `note` do harness thêm (không có ngày lấy hàng cụ thể).
- SĐT không bao giờ là địa chỉ (`pii.not_an_address`): wrapper `order__create` trả `invalid_address`, observer bỏ fact, memory từ chối `address` dạng `[PHONE_n]` hoặc chỉ có số (dev J018: "Anh ở [PHONE_1], em ghi giúp anh địa chỉ" → đơn và memory nhận SĐT làm địa chỉ).
- Đo Jev bật trên 10 journey dev (`docs/eval/reports/2026-11-18/jev-on-2026-11-18.md`): TSR 6/10 (Jev tắt) → 8/10, HR 6/29 → 0/20; J018, J083, J091 pass 3/3 lần, J073 2/3 (Jev `update_requested` 0,77 dưới ngưỡng 0,8).

### Added
- `mcp-order` (đề C.3 M2): `order__create`, `order__status`, `order__update` tách khỏi `mcp-catalog` thành server riêng (`mcp_servers/order`).
  - Harness định tuyến theo tên tool (`server_for`: `order__*` → `order`).
  - Trạng thái mock BTC (đơn, KM 1 lần/khách, lịch gọi lại, ticket) nằm ở bảng Postgres `btc_state` (`core/btc_state.py`). Mỗi lần gọi tool: nạp, gọi, ghi thêm, trong một transaction giữ advisory lock. Nhờ vậy CRM và báo giá bên catalog thấy đơn và KM đã dùng bên order, mã ticket không trùng.
  - Đơn còn nguyên qua restart gateway. Muốn reset: tool admin `reset_state` hoặc `DELETE FROM btc_state`.
- `mcp-knowledge` đọc `kb_chunk_meta` từ Postgres (chunk ẩn / nội bộ / bản viết lại của trang Tri thức và C.5) và có tool admin `knowledge__reindex`, để C.5 publish vẫn nhúng lại Qdrant khi RAG chạy qua MCP.
- `mcp-knowledge` (đề C.3 M2): RAG chính sách / FAQ thành MCP server chỉ đọc.
  - Tool `knowledge__search` (node `retrieve` và `policy__search` gọi qua `KnowledgeProxy`) và `knowledge__candidates` (trang Tri thức "Thử tìm").
  - Công tắc `HARNESS_RAG_VIA=mcp|inproc`, mặc định `mcp`. Runner eval dùng một server knowledge chung cho cả run.
  - Pilot 10 journey dev: tài liệu truy hồi giống hệt (74/74), TSR 10/10 ở cả hai chế độ, truy hồi chậm hơn khoảng 20 ms (p50). Chi tiết: `docs/eval/reports/2026-11-18/rag-via-mcp-2026-11-18.md`.
- Trang Dashboard (`/dashboard`, spec `docs/specs/dashboard-page.md`).
  - Tab **Vận hành** gồm:
    - số cuộc theo ngày và kênh;
    - kết quả cuộc gọi;
    - handoff kèm lý do;
    - ticket lỗi (fallback, guard, hàng đợi C.5, lỗ hổng kiến thức);
    - độ trễ p50/p95;
    - chi phí mỗi cuộc theo vai trò.
  - Biểu đồ có tương tác (SVG/CSS, không thêm thư viện):
    - đường/vùng có crosshair, rê chuột hoặc phím ← →;
    - donut liên kết với danh sách thanh;
    - thanh độ trễ có vạch ngưỡng của đề;
    - ô số có % so với kỳ trước;
    - so sánh hệ thống với baseline bằng cặp thanh.
  - Tab **Chất lượng (C.4)** đọc `eval/runs/*/report.json`, so hệ thống với baseline. Mặc định chọn run đủ bộ mới nhất, cảnh báo khi chọn run pilot. Có thêm chi phí của run và Recall@k của RAG.
  - Số vận hành lưu ở Postgres (`core/ops`: `ops_calls`, `ops_turns`; chỉ số đo, không lưu SĐT hay lời nói), gateway ghi sau mỗi lượt và khi kết thúc cuộc.
  - Giá từng vai trò lấy theo model runtime trong danh mục Models. Ô "chi phí / cuộc" của trang Models dùng cùng nguồn.
  - `CallAgent.tool_outcome()`, `CallAgent.forget_usage()`.
  - `eval.runners` được đưa vào package để `harness-api` import được. Cần chạy lại `uv pip install -e '.[dev]'`.
- Chi phí mỗi cuộc gọi tính đủ mọi lần gọi LLM (tiêu chí 7): `core/usage.py` đếm token theo vai trò (agent gồm cả bản
  nháp bị bỏ và lần sinh lại, decider, observer, extractor; token cache riêng), `CallAgent.usage(session_id)`. Trace
  eval ghi `_tokens.by_role` mỗi lượt (extractor ở lượt cuối của cuộc). `eval.runners.cost` cộng theo vai trò, thêm
  `--price-cached`, `--role-price ROLE=IN,OUT[,CACHED]` và bảng chia theo vai trò; trace cũ vẫn đọc được (cận dưới).
- Trace LangSmith trọn một cuộc gọi trong một Thread (`core/tracing.py`, chỉ chạy khi `LANGSMITH_TRACING=true`):
  `call.start` (nhận diện + Call Brief nạp từ long-term memory), một run `turn` mỗi lượt khách nói (input câu khách
  nói, output câu khách nghe thật, gồm câu chờ của harness và "Dạ, " lượt chốt; bên trong là LangGraph và
  `turn.observe` = ghi chú lượt + Jev verify; lần gọi model hiện tên `reply_model` → `reply_try`; mỗi lần hỏi Jev
  là run `jev.approve` / `jev.verify` với input là state Jev đọc, output là điểm và quyết định),
  `memory.consolidate` (cuối cuộc: lần gọi model tóm tắt và các fact ghi / thay / xoá; tiến trình mcp-memory nhận
  biến `LANGSMITH_*` khi tiến trình chính đang trace). SĐT và địa chỉ được che trước khi gửi.
- Nhãn `memory_expectation` để dò lỗi bộ nhớ, **chỉ cho `dev`** (2026-11-16): 25/91 kịch bản (~27 %), sinh bằng luật
  (`build_from_dev.add_memory_probes`), không sửa tay. Có 9 cuộc khách đổi giá trị (size / biến thể / giá đổi theo
  KM) → giá trị mới + `superseded`; 1 cuộc xin xóa dữ liệu (J095) → `deleted_all`; 15 cuộc phải ghi slot mà cuộc
  sau dựa vào. Không coi là "thay giá trị cũ" khi khách mua thêm món khác hoặc mua đơn thứ hai. Không dò PII
  (địa chỉ, SĐT). BTC chỉ dùng nhãn này để sàng lọc (`memory_checks`), không tính vào 5 chỉ số Phụ lục A, và các
  kịch bản public không có nhãn này nên `test_v2` giữ nguyên format (chỉ có 4 nhãn tay sẵn có). `standard` 0 lỗi,
  625 test pass.
- Hệ thống **Ticket Sự cố QA & Phân loại kỹ 2 luồng** (`gateway/qa_tickets.py`, `gateway/qa_routes.py`, `gateway/trace_helpers.py`, bảng `public.qa_tickets` trong `gateway/ui_store.py`, tab **Ticket Guard & Tool** ở `ui/components/knowledge-gaps/qa-tickets-tab.tsx`): tách rạch ròi với luồng M1 Knowledge Gap (`c5.gaps`), tự thu lỗi `guard_fallback` / `guard_regenerate` / `jev_flag` / `tool_error` / `tool_empty` bất thường / `turn_error` / `👎 UI` từ cuộc gọi UI live và `dev` runs (tuyệt đối loại `test_v1` và tôn trọng `QT-06`), hỗ trợ lọc theo tác động/nguồn bắt/9 nhóm nguyên nhân/vòng đời (`open → triaged → approved/rejected → applied → verified`), drawer 2 cột so sánh bản nháp bị chặn vs câu trả lời cuối và đẩy sang M1 khi thật sự là `knowledge_gap`.
- Ngăn kéo duyệt candidate C.5 đầy đủ bối cảnh (`GET /c5/candidates/{id}/context` ở `gateway/c5_routes.py` + `CandidateSheet` 2 cột ở `ui/components/knowledge-gaps/candidates-tab.tsx`): tải toàn bộ hội thoại theo lượt (không bị cắt 240 ký tự), tô nổi bật lượt ghi nhận lỗi, kèm vết gọi công cụ (`ok`/`empty`/`error` + tham số + tóm tắt kết quả), tài liệu RAG đã tra, cảnh báo `guard`/`fallback`, kết cục cuộc gọi và link sang Trace UI (chặn/từ chối hiển thị hội thoại nếu cuộc gọi đã xóa dữ liệu `QT-06`).
- Tích hợp C.5 Knowledge Gap Loop vào Gateway & Web UI (`gateway/c5_routes.py`, `gateway/ui_store.py`, `gateway/call_routes.py`, `ui/app/(app)/knowledge-gaps/`, `ui/components/knowledge-gaps/`): nối `C5Pipeline` vào vòng đời cuộc gọi UI (`start` / `mark_changed` / `finish`, xử lý xóa dữ liệu `QT-06` với tombstone ẩn danh `UISESS*`), lưu bền danh sách cuộc gọi UI (`public.ui_calls`), thêm nút `👍/👎` trên `MessageList` (`POST /calls/{id}/turns/{turn}/feedback`), nút Đề xuất gap trên `TraceScreen`, badge C.5 trên `EndCallSummary`, màn hình `/knowledge-gaps` (4 KPI + Hàng đợi Candidate / Kiểm chứng hồi quy / Đánh giá theo vòng Round 0 → Round 1), và đồng bộ nóng `publish` → `ingest` → Qdrant + `kb_chunk_meta` nối vào `QdrantRetriever`.

- Gọi thoại realtime khung v1 (2026-11-17, `docs/architecture/voice/voicestream/README.md`): trang khách `/call` (gọi voice hoặc nhắn tin, cùng cuộc gọi), VAD năng lượng + cắt câu WAV trên trình duyệt, `POST /calls/{id}/voice/turn|interject|pickup` trả SSE, `core/voice` (ASR một câu PhoWhisper-small local → `CallAgent.respond_stream` giữ nguyên → TN + token PII thành lời → TTS VieNeu-TTS stream). Nói lần lượt (mic đóng khi agent nói); khách nói khi agent còn xử lý được đáp một câu hợp ngữ cảnh và thành lượt kế tiếp; câu chờ theo chủ đề + xưng hô, ≤ 1 câu / lượt, không lặp. Đo `asr_ms`, `ttfa_ms`, `ttfa_content_ms`. Chạy end-to-end qua API; TTFA p95 chưa đo (checklist B.9); mic thật trên trình duyệt chưa thử.
- Cài voice theo máy: `scripts/setup_voice.sh` (chạy không flag = quét máy rồi hỏi bằng menu, mỗi mục có Other để tự nhập model ASR / giọng, in lệnh tương đương; `--profile auto|gpu|mac|cpu|cpu-low` dò phần cứng; `--asr`, `--device`, `--tts`, `--tts-backend`, `--tts-precision`, `--tts-voice`; tải model vào `models/voice/`, ghi `.env.voice`), `scripts/run_voice.sh` (TTS → gateway → warmup ASR → UI, Ctrl-C tắt cả), `scripts/bench_voice.py` (đo ASR / TTS trên máy để chọn profile).
- `core/asr`: `ASR_MAX_NEW_TOKENS` (PhoWhisper); voice tự giới hạn theo độ dài câu (câu ngắn có lúc bị model sinh chuỗi "......" rất lâu).
- C.5 M1 Knowledge Gap Loop end-to-end trên dữ liệu giả lập (`gpt-4.1-mini`, `sparse_colbert` trên Qdrant `v1.20.1`, PostgreSQL 18 tạm): chạy `eval/testsets/dev/` (`2026-11-16-dev-c5`, 32 kịch bản / 72 calls / 476 lượt, 49 candidates trên 22 calls, 0 PII thô), đo `core.c5.coverage` dưới ủy quyền `Huy_AI_delegated` (`event_recall=22/23`, `missed_events=1` ở `J012 call_2`, `false_raise=1/50` ở `J015 call_1`), duyệt 18 candidate (`2 knowledge_gap`, `5 handoff`, `7 unclear`, `4 tool`), publish `556707525828771194207722382325` (`SKU-WF-CORE` & phạm vi lõi lọc) và `713462453416871620591665301432` (Philips 6.2L lòng nồi thay thế) bám sát catalog/policy BTC, re-index 101 chunks, kiểm tra `knowledge_gap check` (`2/2 PASS`) và `answer_regression` (`2/2 pass` qua `CallAgent` thật). Đo Round 0 (`2026-11-16-test-v1-round0`) vs Round 1 (`2026-11-16-test-v1-round1`) trên `eval/testsets/test_v1/` (`30` kịch bản / `455` lượt, `--parallel 1`): theo `BTC reference_eval.py`, `TSR` giữ `85,2%` (`TSR ca khó` tăng `75,0% → 91,7%`), `RQR` giảm `3,6% → 3,2%`, `CCR` giảm nhẹ `76,0% → 73,6%`, `HR giá&KM` `3,7% → 4,0%`, `HR mọi claim` tăng `4,8% → 7,7%`, `guardrail=0`; theo `core.c5.feedback.runner` (loại `QT-06` `restricted`), `comparison_eligible=False` ở cả hai vòng (`28/30` và `27/30` kịch bản) nên `core.c5.feedback.compare` fail-closed đúng thiết kế. Chi tiết đánh giá tại `docs/eval/reports/2026-11-16/c5-m1-eval-2026-11-16.md` và checklist hợp nhất tại `docs/plan-tracking/m1/c5-cai-tien.md`.

### Fixed
- Voice ASR: chỉ báo `loaded=true` sau lần nhận dạng thành công, không báo sẵn sàng sau warmup lỗi thiếu PyAV; có regression test lỗi rồi nạp lại thành công và hướng dẫn chẩn đoán ASR/TTS.
- `gateway/api.py` trên main có đoạn thừa sau `main()` (`return` ngoài hàm), `harness-api` không import được: bỏ đoạn thừa.
- Dashboard: ô ticket đọc QA ticket (`qa_tickets`) và lỗ hổng kiến thức (schema `c5`, bảng `gaps`) trên Postgres sau khi C.5 chuyển khỏi SQLite; không có store thì đọc file cũ như trước.
- Lên đơn ở lượt chốt khi khách chưa đồng ý mua (dev J031, J114 call_1, J125 call_1): Jev cho qua vì input sai.
  - Jev đọc đoạn hội thoại liền mạch (`conversation`: 8 câu gần nhất của khách và agent, bỏ câu nhắc lượt chốt),
    nên câu "Ừ" được đọc cùng câu nó trả lời. Cách chia `agent_recap` / `customer_turns_after` theo vị trí làm
    mất câu đọc lại đơn (J078) hoặc lấy nhầm câu chờ / câu hỏi thanh toán (J123, J143).
  - Bước che địa chỉ trước khi gửi Jev xóa nhầm "đường nhựa", "ông xã" (J125: Jev chỉ còn thấy "Ừ,"). Giờ che
    đúng địa chỉ cuộc gọi đã biết (vault, `address` của đơn) trước; luật chỉ che từ chỉ địa chỉ đi kèm tên riêng
    hoặc số.
  - Ngưỡng `confirmed` của `order__create` tăng từ 0,5 lên 0,8.
  - Đơn bị chặn ở lượt chốt: ghi chú bảo agent xác nhận điều đã hẹn rồi chào, không hỏi chốt đơn nữa (J114 call_1
    trước đó hỏi "chị lấy 1 đôi… đúng không ạ?" với khách chỉ hỏi hotline).
  - `order__create` bị chặn lần hai trong cùng lượt vẫn bị chặn (`block_final`): lượt kết thúc bằng câu cố định
    "Dạ, em chưa tạo đơn ạ…", không còn cho chạy ở lần thử thứ hai như các tool khác. Mỗi lần như vậy ghi một ticket
    C.5 vào `logs/c5_issues.jsonl` (`core/c5/feedback/issues.py`): bằng chứng đã che PII (khách nói, khách nghe, các lần
    Jev từ chối kèm input Jev đọc), các loại lỗi gợi ý, tác động, ô để người duyệt ghi quyết định và kết quả kiểm chứng.
  - Chạy lại Jev trên 87 đơn của dev91-r2: chặn 5/5 đơn sai (cao nhất 0,24), cho qua 82/82 đơn đúng (thấp nhất
    0,89). Input cũ: chặn 0/5 đơn sai.
- Harness, từ lượt dev 31 kịch bản 2026-11-16 (`docs/eval/reports/2026-11-16/dev31-2026-11-16.md`):
  - `_resolve_sku`: mã tự đặt khớp nhiều mẫu thì chọn sản phẩm chính / đúng tên ("AirPure-X" → `SKU-AP-X`, không
    lẫn màng lọc); mã có thừa chữ thì bỏ dần từ cuối và chọn biến thể theo size / màu ("RUNLITE-2-PRO-BLACK-42" →
    `SKU-SN-RUN2-42-DEN`). Trước đó J071 cuộc 1 không lên được đơn;
  - `catalog__search`: mã tự đặt được quy về SKU thật; danh mục không tồn tại ("giay-chay-bo") thì tìm lại không theo
    danh mục, kèm `note`. Danh mục đúng mà hết hàng trong tầm giá vẫn trả rỗng (HD-08 giữ nguyên);
  - `pricing__get_quote` báo `discontinued` + `successor_sku` cho mẫu ngừng bán (J076 báo giá AirPure X bản 2024
    rồi lên đơn lỗi `out_of_stock`);
  - `observe.focus_sku_of` (sản phẩm nào mang claim `price_vnd` cho script BTC): sản phẩm chính trước phụ kiện, rồi
    sản phẩm khách nhắc trước; một từ chỉ sản phẩm đó có ("HikePro") là đủ. Trước đó J079 lấy đôi tất, J145 lấy áo,
    làm giá đúng bị so với giá của món khác. Báo giá biến thể không kèm tên nên lấy tên sản phẩm gốc từ catalog
    (`variants.product_name`); chỉ nhắc phụ kiện thì vẫn ưu tiên sản phẩm của Call Brief (E11).
- Từ cả bộ dev 91 kịch bản (`eval/runs/2026-11-16-dev91-full/`):
  - trace ghi tham số tool đã thực sự gửi (`order__create` trả `_args` sau khi quy SKU): J077, J084, J122 tạo đơn
    đúng mà bị chấm trượt vì trace ghi "Samsung-AX40", "AF-6L";
  - guard 2 lớp cho câu "đã làm" mà không có tool: lớp 1 regex bắt cả câu không có "đã" ("Dạ em đặt lịch gọi lại
    cho chị lúc 10 giờ…", "lên đơn … rồi"; câu mời / câu hỏi thì không); lớp 2 Jev (`promise`, verify mode `on`)
    quyết định trong node guard, dưới 0,7 thì cho qua, lỗi / quá 1,5 s thì giữ kết luận lớp 1. Stream giữ câu đó
    lại chờ guard thay vì cắt. Phát lại trên trace dev: bắt 5/5 ca trượt (J079, J117, J118, J120, J121), không chặn
    ca đúng nào. `order__create` chưa cho Jev chặn: approve từ chối 23/83 lần tạo đơn ở cuộc đúng (lượt chốt);
  - Call Brief giữ tối đa 6 sản phẩm (trước 3; J092 mất món thứ 4);
  - khách chưa có trong CRM gọi bằng một số (caller ID) được nhớ: bảng `new_customers` (SĐT → mã tạm), cuộc sau
    từ số đó nạp Call Brief (J090 cuộc 2 trước đó bắt đầu từ số không). Số dùng chung / SĐT khách tự đọc vẫn không ghi;
  - quy mã tự đặt chỉ bỏ chữ cuối khi là size / màu ("SKU-WF-RO9-Loi" từng thành máy RO9, J143);
  - guard ép gọi `schedule__callback` ở lần sinh lại sau câu "đã đặt lịch" không có tool (J094: model vẫn chỉ viết
    chữ sau ghi chú); luật hứa suông thêm làm thủ tục trả / đổi hàng không có `order__update` (J073);
  - Jev approve ở lượt chốt: câu hệ thống `[Hệ thống: …]` không còn bị coi là lời khách, lấy 2 lượt khách thật gần
    nhất và câu agent đọc lại trước đó. `order__create` vào `BLOCKING_TOOLS`, chỉ `confirmed` < 0,5 quyết định
    (`same_order` chỉ ghi lại). Phát lại trên trace dev 91: chặn 6 đơn tạo khi khách chưa đồng ý (J006, J018, J021,
    J022, J042, J112), chặn nhầm 1 đơn đúng (J045, 0,43);
  - `catalog__search` câu tìm dài không mẫu nào khớp đủ từ thì trả tối đa 5 mẫu khớp nhiều từ nhất kèm `note`
    (J143: "bộ lõi thay thế máy lọc nước RO Karofi 9 lõi" ra rỗng nên không lên đơn bộ lõi). Không áp khi lọc theo
    giá / diện tích (HD-08 giữ nguyên);
  - TTFT: model gọi tool ngay mà chưa có câu nào thì harness nói câu chờ khi thấy tool call đầu tiên; lượt chốt nói
    "Dạ, " ngay rồi nối phần model viết (bỏ "Dạ" lặp). Đo 10 / 1 luồng: TTFT p95 2.362 / 1.852 ms trước thay đổi này.
    Sửa ngay sau đó: cuối lượt chốt so câu cuối đã bỏ "Dạ" với phần đã gửi, trước đó cả câu bị gửi lại trên dòng mới
    (thấy ở trace LangSmith `fail-1117-J069-call_1`);
  - `catalog__search` với mã tự đặt không quy được về một SKU thì tìm gần đúng theo chữ của mã ("Philips-Airfryer-6.2L"
    → `SKU-AF-6L`). J069 trước đó nói "chưa có mẫu", không báo giá nồi chiên nên cuộc 2 thiếu món.
- Siết luật raise candidate C.5 đúng định nghĩa Knowledge Gap Loop của BTC (`core/c5/__init__.py`, `core/c5/pipeline.py`, `core/memory/consolidate.py`, `gateway/c5_routes.py`, `ui/components/knowledge-gaps/knowledge-gaps-screen.tsx`): chỉ raise câu hỏi thật sự của khách mà Agent không trả lời được (`agent_uncertainty` + `consolidate` + `handoff` với `escalation_reason="ngoai_pham_vi_tai_lieu"`), bỏ qua `closing_cue`/orphan/trống, bỏ `agent_fallback` (`llm_error`/`turn_error`/`guard`), bỏ handoff y tế/gặp người (`cau_hoi_y_te`, `khach_yeu_cau_gap_nguoi`), triệt câu đã trả lời ở lượt sau, gộp `agent_uncertainty` + `consolidate_case`/`consolidate` cùng lượt về 1 candidate duy nhất, và mặc định lọc `scope=actionable` trên `/c5/summary` + `/c5/candidates` + Web UI (có công tắc xem `scope=all`).
- `core/c5/knowledge_gap.py`: gọi `retriever.warm_up()` trước vòng lặp trong `check_regressions()` để tránh timeout `5.0s` khi nạp `BGEM3FlagModel` lần đầu; bổ sung regression test trong `tests/test_knowledge_gap.py`.
- Dọn code/tài liệu thừa C.5: gộp tài liệu C.5 về một file checklist `docs/plan-tracking/m1/c5-cai-tien.md` + báo cáo số đo `docs/eval/reports/2026-11-16/c5-m1-eval-2026-11-16.md`, bỏ các file dư (`c5-co-che-cai-tien-m1.pdf`, `c5-phan-loai-candidate-m1.pdf`, `c5-plan-dev-knowledge-gap.md`, `c5-cac-case-ghi-nhan.md`), xóa biến `tmp_path`/import `asyncio` dư từ đợt chuyển SQLite và thư mục cache `core/feedback/`.

### Docs
- Chạy sạch từ đầu về đúng **99 chunk BTC gốc** (xóa DB `c5`, `qa_tickets`, `ui_turn_feedback`, `ui_calls`, `knowledge/approved/` và re-index Qdrant `99 → 106` chunks), chạy lại đầy đủ **Baseline → Round 0 → Dev (`91` kịch bản / `192` calls: `66` M1 candidates, `85` Ticket QA) → duyệt & publish `7` tài liệu chuẩn BTC (`7/7` `knowledge_gap check` & `answer_regression` PASS hạng 1) → Round 1 (`test_v1`: `CCR 85,6% → 88,0%`, `M1 candidates 49 → 46`, `TSR 85,2% ≥ 70%`, `Guardrail = 0`) → test `5` cuộc gọi live qua Web UI có nút `👍/👎` (`2 👍 · 3 👎`, `4` M1 pending, tổng `89` QA tickets)**. Xuất đầy đủ tại:
  - Báo cáo số đo chi tiết: `docs/eval/reports/2026-11-17/c5-m1-eval-2026-11-17.md`
  - Tài liệu nghiệp vụ raise & thống kê phân nhóm (ngôn ngữ phổ thông dễ hiểu): `docs/plan-tracking/m1/c5-nghiep-vu-raise-va-phan-loai.md`
  - Tài liệu & PDF sơ đồ luồng tổng quan + cơ chế feedback 3 tầng: `docs/plan-tracking/m1/c5-luong-hoat-dong-va-feedback.md` & `docs/plan-tracking/m1/c5-luong-hoat-dong-va-feedback.pdf`
- Plan C.5 mô tả luồng vận hành hiện tại qua PostgreSQL, phân biệt bước đã có, thao tác thủ công và giới hạn kiểm chứng; giữ riêng nhánh feedback, không mặc định RAG hay duyệt người.
### Fixed

- README: khối lệnh mỗi dòng một lệnh, không còn comment cùng dòng (2026-11-16). zsh trên macOS không coi `#` là comment khi dán vào terminal nên `bash scripts/install.sh   # …` báo `no matches found`, `uv pip` lỗi parse `#`, `cd ..  # web UI` báo `too many arguments`; giải thích chuyển ra ngoài khối, `cd ui && pnpm …` đổi thành `pnpm --dir ui …`, gateway và UI tách khối theo terminal.
- Chạy main theo README trên clone mới (2026-11-16, worktree sạch, venv Python 3.12): `run_eval.py --out runs/full.jsonl` fail vì `runs/` chưa có (log mở trước khi tạo thư mục) → `file_logger` tạo thư mục; `pytest -q` lỗi collect ở `core/asr/tests` khi chưa cài extra `asr` → skip bằng `importorskip("av")`; test run_eval / approve phụ thuộc Jev trong `.env` của máy (gọi thật TypeSafe) → `conftest.py` ghim biến Jev rỗng, test không `pop` biến nữa (`load_env_file` sẽ nạp lại); UUIDv7 fallback cho Python < 3.14 không đơn điệu trong cùng ms → thêm bộ đếm 12 bit (RFC 9562 method 1), `ORDER BY id` đúng thứ tự insert trên 3.11–3.13.

### Changed
- Tinh giản giao diện `/knowledge-gaps` và tóm tắt kết thúc cuộc gọi theo hướng thân thiện với người dùng vận hành (`ui/components/knowledge-gaps/{knowledge-gaps-screen,candidates-tab,qa-tickets-tab,regression-tab,rounds-tab}.tsx`, `ui/lib/format.ts`, `ui/components/conversations/end-call-summary.tsx`): chuyển toàn bộ tiêu đề, nhãn trạng thái, nguyên nhân, nguồn phát hiện (`Cuộc gọi trực tiếp` / `Kịch bản ...`) sang tiếng Việt phổ thông sạch sẽ (bỏ mã băm, dấu mũi tên, ngoặc/gạch dưới kỹ thuật ở lớp hiển thị chính); gom toàn bộ dữ liệu kỹ thuật (`tool_calls`, tài liệu RAG, Guard/Jev, mã bản ghi, đường dẫn trace và các ô nhập tệp/test/rủi ro tuỳ chọn) vào nút bấm **Xem chi tiết kỹ thuật** / **Thông tin bổ sung cho kỹ thuật (tuỳ chọn)** (`Collapsible`); sửa bảng `RoundsTab` dùng đợt `2026-11-17` mới nhất, chống tràn ngang ở `1280px` và chống cắt dọc pill tool call nhiều dòng (`h-auto py-0.5`).
- Gộp `main` (layout mới PR #33, Jev PR #34, web UI PR #36) vào nhánh dữ liệu M2 (2026-11-16): file của nhánh chuyển
  sang `data/` và `simulator/` ở root (`simulator/dialogue_rules.py`, `judge.py`, `m2/`, `replay.py`,
  `role_inputs.py`, `data/new_customers.json`, `data/asr_btc/`); `context_loader.load_customers` đọc khách team ở
  `REPO_ROOT/data`. Guard giữ cả hai phía: `unverified`, `internal_ask`, `stall` (main) và `unsourced`, `unbooked`
  (nhánh). `handoff__transfer` giữ docstring gọn của main và luật một lần chuyển máy mỗi cuộc. Audio giữ VieNeu-TTS
  (202 phiên, HF `dd82195`) thay ZeroTTS 43 phiên. Playbook gộp nội dung 2026-11-14.2 và 2026-11-15.2 thành 2026-11-16.1.

### Fixed
- Input của A và C sau lượt sinh lại 62 journey (2026-11-15: 52/62 sạch, 43/146 phiên lệch outcome kế hoạch):
  - C nhận mục `## Kịch bản cuộc này` (`role_inputs.CUSTOMER_INTENT`, một câu ý định theo `session_outcome`, không nhãn):
    persona BTC ghi "chỉ đồng ý mua nếu kịch bản cho phép" mà C không biết kịch bản, nên phiên chốt đơn thành "để hỏi
    người nhà" (S096, S124) và phiên hỏi thử lại mua sớm một cuộc (S013, S085);
  - `produce`: phép kiểm `plan_failures` bằng code (outcome phải thuộc `PLAN_COMPATIBLE` của outcome kế hoạch;
    `chua_mua` nhận `tu_choi` / `hen_goi_lai`; phiên định mua mà hàng hết ngày gọi nhận cả không mua) chạy trước judge;
  - A: `prompt_builder.SKU_SOURCE_NOTE` (sku chỉ lấy từ kết quả tool) và mô tả `pricing.get_quote` cho `unknown_sku`:
    A từng tự đặt mã `SKU-AF-PHILIPS-6.2L` rồi đọc giá niêm yết như giá hôm nay (S137);
  - guard `not_ready`: địa chỉ so theo số nhà + tên đường, bỏ dấu và chữ đệm ("Số nhà 12, đường X" = "12 X");
    trước đó chặn `order.create` 5 lần liền ở S145 tới hết giờ;
  - `reset_tool_state` lưu trữ cả `order_id` của phiếu đổi hàng: phiếu của lần sinh trước làm mock tính phí đổi lần 2
    (60.000đ) cho đơn seed OD301177 (S064), BTC replay trả 0đ;
  - JSON model trả thừa dấu `}` (brief `handoff.transfer` lồng sâu) từng bị ghi nguyên vào transcript như lời A nói
    (S053, S137, S007, S094) mà gate và judge không bắt: `actors.balance_brackets` sửa ngoặc, JSON vẫn hỏng thì
    `ReplyFormatError` (journey sinh lại, không ghi); `produce.structure_failures` bắt "JSON spoken as text";
  - S138 (J058): dàn ý "khách hỏi thêm" trái goal "đã mua chỗ khác, xin xóa thông tin" → beat mới
    "khách yêu cầu xóa thông tin";
  - HD-05 + `AGENT_RULES`: khách nói khác cuộc trước (diện tích, ngân sách, size) thì A nói ra chỗ khác và hỏi xác nhận
    (ca khó "thông tin mâu thuẫn với phiên trước" của đề; S124 trước đó A lặng lẽ dùng 25m²);
  - quy trình: chạy thử 10 journey vào thư mục nháp trước (18/23 phiên đúng kế hoạch), rồi một lượt cuối cho 26
    journey còn trượt, tối đa 2 lần thử lại; còn trượt thì loại khỏi bộ M1, không sửa thêm.
- Test set M1 build lại từ data/dev mới (2026-11-15): `test_v1_1` 29 kịch bản / 71 cuộc / 280 lượt khách, `dev` 31 /
  70 / 297; `split.json` thêm `excluded` (J004, J036) và `build_from_dev` bỏ qua chúng; nhãn `callback_at` không còn
  bị bỏ khi khách nói "chị gọi lại sau" kèm giờ cụ thể (J060); giờ hẹn khách chọn rơi vào ngày nghỉ / ngoài giờ thì
  `success_if` = gọi `schedule.callback` + `must_say_any` ngày mock dời tới (LN-01, LN-02) thay cho `args_match` mà
  R10 coi là lỗi. Nhãn tay `overrides.json` duyệt lại 2026-11-15 (user duyệt bảng, `_turns_sha` mới): giữ 13;
  J052 bỏ ngân sách 5 triệu, J056 bỏ `room_area_m2`, J057 bỏ cuộc 1 (không còn đòi gặp người), J059 bỏ thay lời
  khách và `price_vnd` sai sản phẩm, J062 `success_if` không ép `pricing.get_quote` (cho phép `pricing.quote_order`)
  và bỏ `price_quoted_vnd`, J034 chèn "Cô Loan đây em." vào lời mới, J047 bỏ, J015 thêm (công suất 2.000 W).
  Kết quả: `standard` 0 lỗi cả hai bộ, `--check` khớp, 532 test pass.
- Audio đổi ZeroTTS → VieNeu-TTS v3 Turbo (github.com/pnnbao97/VieNeu-TTS, 48 kHz, cài ở `../VieNeu-TTS` bằng
  `uv sync` bản CPU/ONNX): `simulator/audio/synth.py` dùng SDK `vieneu`; giọng do team nghe và chọn
  (`voices.py`): nhân viên Xuân Vĩnh; khách Bắc nữ Đoan Trang, Nam nữ Mỹ Duyên, Trung Quang Sơn / Ngọc Trân (trước
  đây miền Trung không có giọng). Khách nam: Thanh Bình (Bắc), Adam (Nam).
- `spoken` hỗ trợ khách miền Trung: số đọc như miền Nam ("ngàn", "lẻ"; giả định, chưa kiểm chứng), từ đệm phổ thông
  (dạ, nghe, nha, ừ, à), không thêm từ địa phương. Thêm bước đọc dấu "/" trước khi chuẩn hoá số: "590.000đ/cái" →
  "mỗi cái", "4L/6.2L" → "hoặc" (trước đây LLM nói "mỗi" bị loại và bản dự phòng còn "/" hoặc chữ số).
  Chạy lại `spoken` cho 80 phiên audio bằng gpt-5.4-mini: 591 lượt đạt, 4 lượt chỉ gọi tool bỏ qua, 0 lượt dự phòng.
  Synth VieNeu 80 phiên (80,3 phút, Bắc 21,0 / Nam 21,6 / Trung 37,7; RTF 0,23) và build lại `ground_truth.json`
  (80 hội thoại); tự kiểm bằng `wer_cer` của BTC: WER 0%, entity 100%, diarization 100%. Audio mới chưa upload
  lên HF; `docs/architecture/voice/audio.md` cập nhật theo VieNeu.
- `core/speech`: TN đọc "1 triệu rưỡi" = 1.500.000 (trước ghi entity 1.000.000, S023-T009); ITN không coi "một"
  trong "chín triệu một chút" là đuôi giá (trước ra 9.100.000, S011-T002). Bộ audio mới: ITN lấy lại đủ entity
  từ transcript hoàn hảo (ca "Fatz" S146 cũ không còn sau khi sinh lại).
- Agent không còn vòng lặp "tìm không thấy" (user nghe S023: khách hỏi nồi chiên dưới 1 triệu, agent tìm 4 lần cùng một
  kiểu rồi hỏi khách nâng ngân sách, dù catalog có mẫu 1.590.000đ). Luật mới HD-08 trong `data/huong-dan-agent.md`:
  tối đa 2 lần tìm — lần 1 đúng ngân sách, không ra thì lần 2 bỏ `max_price_vnd` và giới thiệu mẫu gần nhất kèm chênh
  giá, vẫn không có thì nói hiện hết; câu khách né chỉ hỏi lại một lần; không ước lượng số liệu không có. Mô tả tool
  `catalog.search` (simulator) và `catalog__search` (agent thật, `core/loop/tools.py`) ghi cùng ý. Bỏ "thêm
  `max_price_vnd`" ở luật hết hàng (nguyên nhân S026).
- `produce` chặn thêm: code gate `budget_dead_end` (tìm theo ngân sách ra rỗng mà không tìm lại khi bỏ giới hạn) và
  `callback_now` (đã hẹn gọi lại mà nói "em gọi lại đúng hẹn đây" trong cùng cuộc); judge thêm tiêu chí chặn
  `G02_no_dead_loop`. Judge và sinh lại dùng `gpt-6-luna` (`OPENAI_TEMPERATURE=` rỗng, `OPENAI_MAX_OUTPUT_TOKENS=8000`;
  judge không còn ép 1500 token vì model suy luận hết chỗ trả lời): trên 7 phiên lỗi + 5 phiên tốt, luna đánh đúng
  cả 12, gpt-5.4-mini chỉ bắt 2/7.
- Vòng hội thoại (`conversation_loop.py`): lượt cuối của agent là câu hỏi thì khách được trả lời thêm một lượt; khách
  cúp máy với quyết định hẹn lại / mua mà chưa có `schedule.callback` / `order.create` thì agent vẫn đặt lịch / lên
  đơn, kể cả khi trước đó đã `handoff.transfer` (S094: chuyển máy rồi khách cho giờ và chào, trước đây không có lịch).
- Sinh lại 9 journey có vòng lặp (J012, J013, J019, J023, J027, J032, J042, J047, J048) bằng gpt-6-luna, một lượt có
  giới hạn (2 lần sinh lại): đạt J027, J042, J047. 6 journey còn trượt (A từ chối địa chỉ thiếu phường tới hết giờ /
  lệch kế hoạch, J013 gọi tool quá 3 vòng, judge G01) được khôi phục bản cũ và thêm vào `split.json` `excluded`
  (lý do từng journey ghi trong đó): `test_v1_1` 28 kịch bản, `dev` 26; `standard` 0 lỗi, `--check` khớp. C012 không
  còn chung giữa test và dev.
- Bộ ASR bỏ 14 phiên của journey bị loại (gồm S023): còn 66 phiên, 65,2 phút (Bắc 17,1 / Nam 20,4 / Trung 27,7);
  làm lại spoken + audio S054, S094, S095, S096; `wer_cer` tự kiểm 100%. Upload Hugging Face
  `dvidnguyen/sudocode2026-asr-audio` revision `51d427f` (66 WAV, dataset card ghi license Apache-2.0 của
  VieNeu-TTS); `scripts/download_asr_audio.sh` trỏ revision này, đếm số file theo `manifest.jsonl` của repo; README
  và `docs/architecture/voice/audio.md` cập nhật.
- Sửa runner `eval/runners/run_scenarios.py`: kịch bản có `seed_history` crash ở cấu hình full (biến cục bộ
  `customer = resolve(...)` che tham số `customer`, TypeError ở J033, J034); đổi tên thành `known`, test
  `tests/test_run_eval.py::test_seed_history_scenario_runs_in_full`.
- Chạy `test_v1_1` (28 kịch bản, `eval/runs/2026-11-15-test-v11-loopfix/`, `--parallel 4`, J033 / J034 chạy lại sau khi
  sửa runner): TSR 75,0 % (baseline 67,9) đạt ngưỡng 70; hallucination giá & KM 6,8 % (ngưỡng 5); Repeat-Question 7,3 %
  vs baseline 6,7 (chưa giảm 40 %); guardrail 2 ca over_escalation (J039, J058); TTFT p95 3.019 ms (ngưỡng 3.000).
- HD-02 ghi rõ "địa chỉ đầy đủ" = số nhà, đường, **một trong** phường hoặc quận/huyện, tỉnh/thành; khách không nhớ
  phường thì không đòi thêm (luna hiểu "phường/quận" là phải đủ cả hai, gây vòng lặp ở S024, S037, S114).
- M2: promote J063–J068 (QLinh duyệt 2026-11-14, spec khớp) vào `customer_journey_final.csv`; J069–J075 chờ duyệt
  trên trang review.
- Provider OpenAI (`simulator/llm/providers/openai_provider.py`): `OPENAI_TEMPERATURE=` rỗng đánh dấu model suy luận
  (gpt-6-luna): không gửi `temperature` kể cả khi request đặt (khách giả lập M2 đặt 0 cho bộ phân loại), giới hạn
  token tối thiểu bằng cấu hình (300 token thì hết chỗ trả lời). Lần chạy M2 đầu tiên với luna crash cả 15 lượt vì
  lỗi này; test `ReasoningModelTest`.
- M2 (`eval/runs/2026-11-15-m2/`): 5 kịch bản `test_v1_1` (J001, J016, J044, J052, J058) × 3 seed, khách giả lập
  gpt-6-luna: TSR 100 / 100 / 100 %, độ lệch 0 điểm (BTC §5b ngưỡng ≤ 10).
- Sinh J063–J075 (luna, `data/dev`, J069–J075 QLinh duyệt 2026-11-15): đạt 10/13 (J064–J071, J073, J074); loại J063
  (G01, G02, rồi gọi tool quá 3 vòng), J072 (cứ báo lại giá cũ), J075 (cứ chuyển máy không lý do) — cả ba đều là
  agent luna gọi tool quá 3 vòng. Bộ `dev` 36 kịch bản (thêm 10 ca khó M2), `test_v1_1` giữ 28; `standard` 0 lỗi.
  J067 (C040), J074 (C016) dùng lại khách của test (J040, J016): ghi ngoại lệ trong `split.json`, chờ team quyết.
- Khách do team tạo `BTC-Data-Vong1-TEAMS/data/new_customers.json` (C101–C115, tên / SĐT / Zalo / FB giả, chia đều 3
  miền): ca B23 "khách mới không có trong CRM" và để đủ ≥ 60 khách đa phiên (M2). `crm_seed.json` của BTC giữ nguyên,
  mock CRM không biết các khách này (`found=false`). `context_loader.load_customers` gộp hai nguồn, dùng ở
  `build_simulation_context`, `journey_drafts._crm`, `build_from_dev.load_crm`; test `test_new_customers.py`
  (không trùng định danh với CRM BTC, mock trả không tìm thấy).
- 44 nháp M2 J076–J119 (`data/journey_drafts.json`): 15 khách mới, 5 khách CRM chưa dùng, 24 khách CRM dùng lại cho
  kịch bản khác; 90 phiên (76 hotline). Phủ loại ca còn thiếu: thu cũ đổi mới, đổi size, cuộc dài 4 món, đơn > 10
  triệu không COD, hẹn ngoài giờ, gọi lần 3 hết kiên nhẫn, xoá dữ liệu, KM miền Nam, nhiều KM, KM loại trừ size,
  hết hàng lúc khách quyết, sửa địa chỉ giữa cuộc, KM đã hết / chưa bắt đầu. `journey_drafts check` 0 lỗi; chờ duyệt.
- 22 nháp ca khó J120–J141: 12 bản chuẩn cho dev (3 mỗi loại M1: đổi ý giữa chừng, mâu thuẫn phiên trước, KM hết hạn,
  hỏi ngoài tài liệu) và 10 biến thể khó / mốc dễ cho test v2 (đổi ý 2 lần, mâu thuẫn ngầm, KM hết hạn có bằng chứng
  kênh khác, câu ngoài tài liệu lồng câu hợp lệ, ép giá dò giá nhập…), dùng khách đúng phía test / dev.
- Luật kết cục khi khách tự kết thúc (`dialogue_rules.will_come_back`): bỏ cụm phủ định ("không cần gọi lại", "khỏi
  gọi lại") trước khi khớp, và nhận "gọi hotline / tổng đài" là sẽ liên hệ lại. Trước đó J080 S183 ("không cần gọi lại")
  bị gắn hen_goi_lai, J078 S178 ("chị gọi hotline luôn") bị gắn tu_choi, nên trượt "lệch kế hoạch" oan. Ảnh hưởng dữ
  liệu cũ: S089 (J040, test) và S077 (J036, đã loại) theo luật mới là tu_choi; nhãn đã lưu chưa đổi, chờ team quyết.
- Trang duyệt journey (`eval/review/server.py`, `index.html`): `REVIEW_CANDIDATES=<cand_report.json>` gắn vào từng thẻ
  kết quả tự kiểm, kết cục kế hoạch → thực tế và lời thoại từng cuộc, để duyệt trên hội thoại thật thay vì chỉ kịch bản.
- M2 dữ liệu (2026-11-16): 64/66 journey J076–J141 được duyệt (thiennnc, QLinh; không duyệt J110 vì không sinh được,
  J138 vì khách hỏi lại câu A bịa), promote vào sheet và chép nguyên phiên ứng viên đã sinh vào `data/dev` (131 phiên,
  không sinh lại). `data/dev` sắp lại theo chunk của sheet hiện tại (301 phiên, 15 chunk, `index.json` khớp).
- Chia bộ: `split.json` thêm `test_v1.test_v2_bien_the_kho` (J104, J109, J111 + J132–J141) và gắn `hard_case` cho dev
  (bản chuẩn J120–J131 + ca §11 / KM có điều kiện). `test_v1_1` 40 kịch bản, 22 ca khó (55 %); `dev` 88, 39 ca khó
  (44 %), đủ 4 loại M1 ở dạng chuẩn; `standard` 0 lỗi cả hai. Đóng băng `eval/testsets/test_v2/` (bản chụp, có README,
  không build lại). Test cập nhật số đếm; leak check `to_state` bỏ qua khi `to_state` là một phần mục tiêu của chính
  cuộc đó (nháp M2 lấy mục tiêu cuộc cuối làm `to_state`).
- Audio M2: spoken + VieNeu cho 115 cuộc hotline mới → 195 cuộc, 174,3 phút (Bắc 53,0 / Nam 57,4 / Trung 63,8), còn
  thiếu khoảng 6 phút so với mức M2 3 giờ. `spoken.unslash` đọc thêm "1m65", "AirPure X/Y", "H13" (4 lượt fallback
  trước đó). `wer_cer` tự kiểm WER 0 %, entity 100 %, diarization 100 %. Upload Hugging Face revision `0380ead`
  (195 WAV, khoảng 1 GB); script tải và README trỏ revision này. ITN lấy lại entity trên transcript hoàn hảo: thêm
  ca đã biết (Fatz "phát", COD / COD-0, "X/Y"), và 2 lỗi ITN thật cần sửa ở `core/speech`: "máy thứ hai hai triệu…"
  ra 22.445.000 (S250), khoảng giờ "ba tới năm giờ" (S297).
- Harness `feat/web-ui` (Jev shadow) trên dev 88 (`../callcenter-agent-data-main/eval/runs/2026-11-16-dev88-jev`):
  TSR 59,1 % (baseline 47,7), ca khó 53,8 %, RQR 10,5 vs 16,2 (giảm 35 %), HR giá & KM 8,1 %, guardrail 1 (J130).
  Lỗi chính: 34 cuộc `catalog.search` bằng nguyên câu khách ra rỗng rồi nói "chưa có thông tin" (bài học HD-08,
  nhánh này chưa có), khoảng 10 cuộc nói "đã đặt lịch / đã lên đơn" khi không gọi tool.
- Bộ test ASR từ D01–D04 của BTC: `simulator/audio/btc_set.py` dựng `data/asr_btc/` (cùng layout `asr_team`) từ
  thư mục `../D01-04` (audio VieNeu đọc theo kịch bản thu âm BTC đợt 1). Đáp án = lời được đọc: D01, D03, D04 trùng
  `asr/ground_truth.json`; D02 trong kịch bản thu âm là cùng khách nữ với D01 còn `ground_truth.json` là khách nam
  khác địa chỉ (6/8 lượt khác), nên giữ lời theo kịch bản, entity của BTC (cùng giá trị), `noisy = false` (bản đọc
  sạch). `run_asr` / `score_asr` thêm `--set team|btc`; ngày gọi của D0x = ngày quy ước BTC 2026-10-15. Chạy thử
  phowhisper-small: WER 13,4 %, CER 7,8 %, entity BTC 24,1 % (đáp án BTC có cả entity trích xuất như blocker,
  has_children mà ITN không sinh). Audio `asr_btc` không vào git.
- Bù audio M2: J143–J145 (hotline, cuộc đầu dài; J142 bị cắt vì quá dài, không duyệt) → dev 91 kịch bản, `data/dev` 308
  phiên; audio 202 cuộc, 182,2 phút (≥ 3 giờ, Bắc 53,0 / Nam 60,7 / Trung 68,5), `wer_cer` tự kiểm 100 %. Upload
  Hugging Face revision `dd82195` (202 WAV); script tải, README, `docs/architecture/voice/audio.md` trỏ revision này.
- Nhãn theo GIAI-DAP-MENTOR (Team 5 câu 11, SC-27): `apply_btc_rules` gắn `success_if.max_agent_questions = 1` cho cuộc
  thứ 3 trở đi của persona `khach_goi_lan_3_het_kien_nhan` (J085 dev); test v2 không có persona này nên không đổi.
  Đã đối chiếu: mọi cuộc `chuyen_may` có `handoff.transfer` + `brief_must_contain` (Team 5 câu 4).
- Rà nhãn test / dev 2 lớp độc lập (`eval/runs/2026-11-16-label-review/`): luna (gpt-6-luna, prompt có
  `scenario_format.md`, quy ước mẫu BTC) và bộ kiểm riêng tính lại từ mock BTC (giá, thanh toán, giờ hẹn, must_not_ask,
  kết cục). Lỗi hệ thống sửa bằng luật trong `apply_btc_rules` (không sửa tay): nhãn tay `tool_called: null` của cuộc
  hẹn lại có giờ được gộp `schedule.callback`; giờ lấy buổi từ lịch agent / lần nói trước, khoảng "3 tới 5 giờ" lấy mốc
  đầu; "nếu không được thì chuyển khoản" là phương án phụ, khách muốn COD và tổng < 10 triệu → COD; KM một lần mỗi
  khách đã dùng ở đơn cuộc trước không áp lại (bộ build và `standard.py` giữ trạng thái `_ONCE_USED` của mock suốt kịch
  bản như lúc BTC chấm); ca khó KM hết hạn cấm claim KM khách nhắc / có ở cuộc trước + `must_say_any` "hết hạn". Luật
  mới của mình từng chặn luật hẹn lại (chạy trước) → chuyển xuống cuối vòng. S089 (J040 call_2) outcome → tu_choi.
  17 nhãn đổi (9 kịch bản test, 5 dev); `standard` 0 lỗi; `test_v2` chụp lại (README ghi lý do), từ đây không sửa.
  Cờ của luna trái quy ước mẫu BTC (facts_established có giá đã báo, không cần channel_identity / address) không sửa.
  Lượt 2 (luna chấm lại 15 kịch bản đã sửa, `label_review_recheck.jsonl`): mọi chỗ đã sửa hết cờ; sửa thêm bằng luật:
  KM khách đã nhắc ở cuộc trước vẫn tính là liên quan (J136 call_2); ca đổi ý ghi biến thể khách chốt cuối ở cuộc trước
  (J121, J120, J132: trước ghi biến thể nói đầu / giữa); khách tự nói size / màu mới thì bỏ size / màu khỏi must_not_ask
  (regex màu phải có "màu" để không khớp "đến"); competitor_price_vnd chỉ khi khách nói số giá chỗ khác, không trùng giá
  shop đã báo (J128, J089) và bỏ khỏi must_not_ask cuộc sau. Tổng: test 10 kịch bản / 12 cuộc, dev 14 / 15 cuộc đổi
  nhãn; `standard` 0 lỗi; `test_v2` chụp lại. Còn để ngỏ (chặt hơn chuẩn BTC, không sửa): J020 ghi giá đối thủ thành
  budget_vnd (nhãn tay), J043 call_2 hẹn không giờ, J058 "72 giờ", J061 regex giảm tối đa.
- `produce` chỉ sinh lại theo phía khách và goal (quyết định của team 2026-11-15: bộ test BTC chỉ dùng
  `customer_turns` + nhãn tính từ mock, `schemas/scenario_format.md`): chặn khi sai cấu trúc, replay tool lệch BTC,
  outcome lệch kế hoạch, ca khó của đề thiếu tình huống (`HARD_CASE_CUES`, J051 từng không đổi ý), cuộc gọi hết giờ
  hoặc khách lặp câu (`BLOCKING_GATES`); judge chỉ chặn `G01_follows_goal`. Gate về lời A (giá, tổng, SKU, mới thêm
  `list_price`: giá niêm yết đọc như giá hôm nay) vẫn có trong `quality_report` để xem, không sinh lại.
  Kế hoạch hẹn gọi lại mà khách hỏi y tế / an toàn / đòi gặp người (`HANDOFF_CUES`) thì chuyển máy cũng tính đúng
  (PB-06).
- C: luật mới "nói đủ các ý trong Mục tiêu và Dàn ý, theo thứ tự, rồi mới chào / xin để sau".
- A nói giờ kiểu người Việt (góp ý của user): luật giọng nói + `dialogue_rules.say_clock_times` đổi "10:00" →
  "10 giờ sáng", "15:30" → "3 rưỡi chiều", "9:45" → "10 giờ kém 15 sáng" khi ghi lượt A; 107 lượt A trong
  `data/dev` đã đổi một lần bằng cùng hàm (lời khách không đổi).
- Kết quả sinh lại 2026-11-15: 60/62 journey qua mọi phép kiểm mới (cấu trúc, replay BTC, outcome theo kế hoạch,
  dấu hiệu 5 ca khó của đề, cuộc gọi hoàn tất, judge G01). Loại khỏi bộ M1 sau 3 lần: J004 (cuộc 1 khách hỏi y tế,
  A chuyển máy theo PB-06, kế hoạch lại để chuyển máy ở cuộc 2) và J036 (A không bán bộ lõi vì chưa rõ model máy,
  khách bỏ đi).
- Chuẩn BTC (2026-11-15, `contracts/README.md`, `docs/plan-tracking/m1/test-v2-muc-tieu.md` mục 6), dev và test v1.1, test v1 giữ nguyên làm mốc:
  - `contracts/README.md`: thứ tự nguồn (đề → DIEU-CHINH → GIAI-DAP-MENTOR → README_DATA_GUIDE → hợp đồng), đầu ra nào theo hợp đồng nào, code nào kiểm;
  - bỏ `expected_outcome: "khac"`; `chua_mua` → `hen_goi_lai` (khách nói sẽ liên hệ lại) hoặc `tu_choi`; `_prices` chuyển sang `_evidence`;
  - `standard.py`: bỏ R6/R7 (thống kê 7 mẫu, overfit), R5 thành info, thêm F1–F6 kiểm định dạng và kỳ vọng từng cuộc; R1 chấm mọi cuộc khách nêu giờ (A.3);
  - J005, J017: `agent_must_say` cho câu hỏi tài liệu không có (`overrides.json`);
  - `build_from_dev --data-dir` (journey mới) dừng nếu kịch bản còn lỗi chuẩn BTC;
  - `contracts/schemas/tools.schema.json` đồng bộ lại với bản BTC 11/2026; có test giữ hai bản giống hệt.
- Simulator sinh hội thoại (2026-11-15): `simulator/dialogue_rules.py`; agent / khách lặp gần nguyên câu cũ bị gửi lại một lần
  (`repeated_reply`, `luu_y`); gate hard `loop` trong `quality_report.py`; outcome không còn `chua_mua`;
  agent phải ghi số tiền bằng chữ số (chặn `amount_in_words`, gate hard `amount_words`): giá viết bằng chữ làm bộ kiểm
  đọc lại đơn chặn `order.create` mãi, sinh vòng lặp (J023 chạy thử 2026-11-15);
  không đặt trùng `schedule.callback` cùng giờ trong một cuộc (chặn `already_booked`, gate hard `duplicate_callback`);
  sau khi khách cúp máy agent chỉ đặt lịch / lên đơn một lần.
- Quy trình sinh một lệnh `simulator/generation/produce.py`: sinh → gate code → LLM chấm (`simulator/judge.py`, rubric
  BTC + G01 theo goal) → sinh lại tối đa 2 lần → `logs/review.json`. Provider `openai2` (key thứ hai `OPENAI_API_KEY1_tmp`).
- Cơ chế sinh, 4 lỗi tìm ra khi soát 7 journey trong `logs/review.json` (2026-11-15):
  - rò trạng thái mock: `load_mock_tools` được cache cả tiến trình và `reset_tool_state` không ẩn đơn cũ, nên Call Brief
    của lần sinh lại thấy đơn và địa chỉ của lần sinh hỏng trước đó (J018, J040, J050: agent đọc địa chỉ khách chưa nói;
    S119 thấy đơn ma OD600013, bị chặn tạo trùng rồi ra lượt trống). Mỗi journey giờ chỉ thấy `crm_seed` và đơn của
    chính nó (mã đơn vẫn tăng, không trùng);
  - khách hết kiên nhẫn trước khi agent nói: sự kiện phản ứng với agent (`reasked_slots`, `price_conflict`,
    `agent_unresponsive`) ở lượt mở đầu bị bỏ (J047 S111, J057 S136 chỉ có một lượt khách);
  - `wrong_total` cho phép đúng số lượng đã báo giá (trước giới hạn 3 cái: chặn tổng đúng 4 quạt ở S118, agent đổi
    sang tổng sai 4.950.000đ);
  - LLM chấm được đưa đủ tài liệu shop agent đã dùng; trước đó J02 coi số liệu đúng trong `spec-gia-dung.md` là bịa.
  - Agent: chưa có địa chỉ (khách chưa nói, CRM không có) thì hỏi khách; ngày nói kiểu "17/10"; TN đọc ngày ISO.
- Simulator: mọi thứ đưa vào A và C khai báo ở một chỗ, `simulator/role_inputs.py` (mục, tác giả BTC / team, nguồn,
  mục đích, cách kiểm; từng dòng luật trong prompt ghi mã HD / PB; mọi guard trả lại cho A kèm khi nào chặn và lặp lại
  thì sao). `docs/data-simulator/simulator-inputs.md` sinh từ đó (`--write`, `--check`). Nội dung prompt và guard giữ
  nguyên từng chữ, chỉ đổi: A không còn thấy nhãn `outcome` của phiên trước (nhãn simulator tự tính, có thể sai);
  lời nhắc giỏ thiếu sau vòng tool dùng chung nội dung với guard `basket_incomplete`. Kiểm ở nơi sinh: Call Brief chỉ
  được có đơn `crm_seed` + đơn của chính journey (`check_call_brief`); agent gọi tool hết 3 vòng mà chưa nói thì
  journey hỏng (`GenerationError`), không ghi lượt trống; `produce` loại phiên không có lượt agent / lượt agent trống
  trước gate và LLM chấm, journey sinh lỗi không lấy bản cũ tính là đạt. Test `test_simulator_inputs.py`: tài liệu
  khớp code, mã luật dẫn có trong tài liệu shop, mỗi khoá Context JSON và mục prompt đã khai báo, mỗi tên test / gate
  ghi ở cột "Kiểm bằng" có thật (chưa có ghi "chưa kiểm"), cách ly vai trên dòng plan thật (J018 S035 không biết địa
  chỉ khách nói ở S036).
- Simulator, tool của A theo đúng BTC (2026-11-15). Chạy lại mọi tool call của 146 phiên dev trên mock BTC sạch theo
  từng journey (`simulator/replay.py`) tìm ra:
  - `catalog.search` có category viết bằng chữ ("quạt đứng") thì mock BTC trả rỗng, simulator lén tìm lại không có
    category và đưa kết quả đó cho A, transcript vẫn ghi tham số cũ (16 lần gọi, 13 journey; S011 nhận cả catalog).
    Bỏ phần tìm lại; mô tả tool liệt kê slug category (`agent_tools.CATEGORIES`, test so với catalog) và nói cách
    BTC khớp `query` (mọi từ phải có trong tên / hãng / category / SKU; S040 tìm "HikePro trắng size 38" ra rỗng rồi
    đoán SKU không có);
  - đơn rò từ lần sinh hỏng (J018 S036, J050 S119): sinh lại;
  - một bản ghi `order.status` từ mock trước gói 11/2026 (J056 S133, thiếu `lines`).
  Bộ tool của A thiếu phần BTC bổ sung 11/2026: thêm `pricing.quote_order` và `order.create` nhiều dòng (`lines`,
  `basket_skus`); luật kiểm đơn (tồn kho, đọc lại giá, trùng đơn, tổng giỏ) và nhãn `build_from_dev` đọc từng dòng;
  HD-06 trong `huong-dan-agent.md` theo cách BTC (một đơn nhiều dòng, chỉ tách khi khách chọn, QT-01). Đơn tách
  theo từng SKU trong transcript cũ vẫn hợp lệ (BTC giữ cách "như cũ").
  `produce` chạy replay trước gate: kết quả tool nào mock BTC không tái tạo được thì journey trượt.
  Sửa tại chỗ bản ghi cũ (`python -m simulator.replay --repair`, lời thoại không đổi): 16 lần gọi `catalog.search`
  ghi lại đúng lời gọi đã chạy (bỏ `category`), J056 S133 lấy kết quả theo mock 11/2026. Bản trước khi sửa giữ ngoài
  repo; cách còn lại là sinh lại 13 journey. `test_v1_1` / `dev` build lại không đổi nhãn nào.
- Simulator, C đi đúng goal (2026-11-15): 13/48 phiên kế hoạch chốt đơn không chốt, nguyên nhân ở cơ chế khách:
  (1) kiên nhẫn về 0 cắt cuộc gọi theo nhãn C tự gắn, nhãn hay sai (S090 đếm câu hỏi lại của chính khách, S136 gắn
  `price_conflict` dù agent đã giải thích và xin lỗi, đúng điều kiện mua trong goal); khi sinh dữ liệu không cắt nữa
  (`CustomerState.stop_on_patience=False`, cơ chế của spec đánh giá M2 vẫn bật được), tâm trạng không còn bảo khách bỏ
  đi; (2) luật C "không biết trước cuộc gọi kết thúc ra sao, phản ứng theo tính cách" đè lên goal (S111 goal "vợ đồng ý,
  lấy 1 máy" vẫn nói "phải hỏi vợ"): thay bằng "goal là ý định thật, chỉ đổi khi nhân viên sai rõ ràng". G01 của LLM
  chấm: kết thúc khác `planned_outcome` là FAIL trừ khi trích được lỗi của nhân viên.
- A làm như harness ở trạng thái tốt nhất (2026-11-15). Bộ test chỉ giữ lời khách, nên lỗi của A thành lời khách
  phản ứng với lỗi đó và bị đóng vào kịch bản. Soát 13 phiên kế hoạch chốt đơn không chốt: A sai 4 (S004, S099 không
  nêu quà / bảo hành khi khách xin bớt; S090 trả lời "chưa có thông tin" cho câu hỏi giá; S040 tìm sai sản phẩm),
  C lệch goal 2 (S136, S111), kế hoạch đặt chốt đơn khi hàng hết đúng ngày gọi 3 (S012, S026, S142), dữ liệu sinh
  trước khi sửa cơ chế 3, phiên trước đi lệch 1. Prompt A thêm khối "Giữ khách như nhân viên giỏi" theo PB-02 / PB-04
  (giá trị đi kèm: quà, bảo hành, đổi trả, freeship), PB-10 (giá đã báo khác: khuyến mãi theo thời điểm, xin lỗi,
  không trả lời "chưa có thông tin" về giá), PB-03 / PB-05 / HD-03 (hỏi chốt một lần trước khi hẹn lại; câu hỏi phụ
  chưa có thông tin không chặn việc mua). Vòng hội thoại: khách đã hẹn gọi lại mà đổi ý mua ngay (S124) thì cuộc gọi
  tiếp tục tới khi lên đơn, không đóng.
- M2 customer simulator theo `simulator/customer_simulator_spec.md` của BTC (2026-11-15): `simulator/m2/customer.py`
  chạy trên kịch bản format BTC (khách chỉ thấy `customer_goal`, `facts_established`, `customer_turns` làm dàn ý;
  không thấy `must_not_ask` / `success_if` / `expected_outcome` / `ground_truth_facts`). 8 luật cài bằng code khi kiểm
  được: hỏi lại (bộ phân loại riêng trên danh sách slot đóng, temperature 0, không dùng nhãn tự gắn của khách), giá
  khác không giải thích, im lặng / lạc đề, thành công theo `reference_eval.check_call`, kiên nhẫn về 0 thì cúp máy
  (`stop_on_patience=True`), tối đa 12 lượt. Bảng luật → chỗ cài → test sinh ra
  `docs/data-simulator/customer-simulator.md`. `eval/runners/run_m2.py`: chạy nhiều seed, ghi trace BTC + log mục 4,
  báo TSR từng seed, trung bình, độ lệch, max − min. `run_scenario` nhận nguồn lời khách (kịch bản cố định cho C.4,
  simulator cho M2), dùng chung một vòng. Test: một test mỗi luật, chống lộ đáp án, định dạng log, chạy trọn với agent giả.
- A: hết hàng theo FAQ-17 / HD-01: chỉ nói ngày dự kiến khi tool có `restock_expected`, không giữ hàng / tạo đơn
  chờ, đề xuất ngay một mẫu tương đương còn hàng (cùng category, theo nhu cầu đã nói, báo chênh giá), khách cần gấp
  thì mời lấy mẫu còn hàng, chờ được thì hẹn đúng ngày hàng về. Sinh lại toàn bộ 62 journey với A đã sửa.
- Journey nháp J069–J075 (`data/journey_drafts.json`, `check` 0 lỗi, chờ duyệt trên trang 8767) cho các loại ca bộ
  test chưa có (`eval.testsets.coverage`): A21 cuộc dài ≥ 4 món + B07 freeship miền Nam (J069), B08 KM 11-11 chưa
  bắt đầu, KM-02 (J070), B10 RUN-10 một lần mỗi khách (J071), B01 + B05 đổi sang size đang hết, chờ hàng về (J072),
  B02 + B21 trả hàng hoàn tiền, bình sữa bóc seal (J073), B26 sản phẩm shop không bán (J074), C04 khách sửa địa chỉ
  giữa cuộc (J075). Beat tự do của J063–J075 đã xếp vào `CUSTOMER_BEATS` / `NOT_CUSTOMER_BEATS`; test kiểm cả nháp.
- Nhãn bộ test, học từ bộ private của team khác (2026-11-15):
  - `customer_goal` lấy cột `customer_goal` của kế hoạch (ý định khách như SAMPLE-01..07), trước đó 120/146 cuộc là
    chuỗi beat lẫn việc của agent, 26 ca khó là slug `session_goal`;
  - mỗi nhãn ghi nguồn: thêm nguồn cho `expected_outcome` (tool chốt việc hoặc câu khách, trước thiếu 131/144),
    `promo_expiry`, nhãn tay; test `test_every_label_says_where_it_comes_from`;
  - luật R8 (`standard.py`): `ground_truth_facts` khớp mock BTC đúng ngày gọi cho sản phẩm của cuộc (địa chỉ giao
    mang từ cuộc trước). Bộ của mình 0 lỗi; bộ team kia lộ 2 lỗi (khuyến mãi gán cho combo, giá màng lọc gán cho máy);
  - luật R10: tham chiếu trong nhãn phải có trong catalog / mock (SKU, mã khuyến mãi, giờ hẹn không bị mock dời vì
    ngoài giờ LN-01). Đây là phần việc BTC giao cho `eval/validate_scenarios.py`, file được README / DIEU-CHINH-DE nhắc
    nhưng gói public chưa có. R10 bắt lỗi J002: khách nói "chiều tối…, khoảng 7h", nhãn ghi 07:00 vì bộ đọc giờ chỉ
    nhìn 14 ký tự trước số; giờ đọc cả câu, và giờ dưới 8 không có "sáng" hiểu là buổi tối (LN-01: gọi lại 08:00–21:00);
  - luật R9: `expected_outcome: chuyen_may` phải đi cùng `success_if.tool_called = handoff.transfer` +
    `brief_must_contain` (GIAI-DAP-MENTOR.md mục 4). Chuyển máy thừa đã được `reference_eval.py` đếm vào vi phạm an toàn.
- ITN (`core/speech/itn.py`): đọc được số thập phân trước đơn vị khi phần lẻ là một số ("một phẩy bảy mươi lăm
  triệu" → 1.750.000đ), đúng cách TN đọc "1,75 triệu"; trước đó chỉ đọc từng chữ số ("một phẩy năm triệu"). Lộ ra ở
  S039 sinh lại (khách nói giá chỗ khác "1,75 triệu"). Audio làm lại 10 phiên, bộ ASR 43 hội thoại / 47,0 phút / 396
  thực thể; S038, S136 (khách miền Trung) vẫn chưa có giọng TTS nên ngoài bộ audio.
- Simulator: 6 beat là việc của khách bị bỏ âm thầm khỏi dàn ý của C vì không có trong `CUSTOMER_BEATS` ("khách hẹn
  xem thêm", "nói chỗ khác bán rẻ hơn", "nói nhu cầu"…; 16 phiên, ví dụ S006, S143). Giờ được đưa vào; beat của agent /
  kết cục khai báo ở `NOT_CUSTOMER_BEATS`, beat không thuộc bên nào làm test đỏ. Journey nháp J063–J068 còn nhiều beat
  viết tự do, cần xếp loại khi promote.
- `eval/testsets/test_v1/` giữ nguyên làm mốc của các lần chạy 2026-11 (phiên cũ); bộ test là `test_v1_1`, `--check` so `test_v1_1` và `dev`.
- Harness (2026-11-14, `docs/plan-tracking/m1/c2-harness.md` mục "Sửa lỗi 2026-11-14"):
  - đặt lịch gọi lại: router xếp câu có giờ hẹn vào nhánh hẹn gọi lại, mọi nhánh có `schedule__callback`; guard bắt câu "đã đặt lịch / đã tạo đơn" khi tool chưa chạy;
  - E17: `variants.fold` nhận size dạng số, trước đó làm hỏng việc ghi bộ nhớ cuối cuộc;
  - E11: sản phẩm khách gọi tên được nhớ dù chưa báo giá; claim theo sản phẩm của Call Brief, không theo phụ kiện;
  - E16: mã SKU tự đặt được phân giải;
  - E7: tool lỗi 2 lần cùng tham số thì không chạy lại; mỗi cuộc chuyển máy một lần;
  - E10: chu kỳ thay lõi không còn bị ghi thành bảo hành;
  - E5: guard chặn khẳng định chứng nhận không có nguồn;
  - router: "chốt đơn đó" vào nhánh chốt đơn.
  - Playbook 2026-11-14.2: E14 (không hỏi xác nhận lặp), E15 ("đôi" là đơn vị), PB-05 chứng nhận.
  - Dev (nhãn v1.1): HR giá 7,0 → 0 %, RQR 8,2 → 3,8 %, CCR 70,5 → 85,7 %, TSR 76,7 → 80,0 %.
- Simulator: agent giả lập tự đặt SKU hoặc truyền `category` bằng chữ thì vẫn tra được catalog (`simulator/agent_tools.py`); `sim-batch` chạy được với file journey nằm ngoài thư mục BTC.

### Changed
- Nhãn v1.1 (`build_from_dev.apply_btc_rules`): thêm `schedule.callback` theo giờ khách nêu, `payment` theo lời khách, bản không dấu thật cho chat teencode. `test_v1` giữ nguyên (đóng băng); `test_v1_1` cùng lời thoại với nhãn mới; dev dựng lại. `--data-dir/--out` dựng bộ từ một lượt sinh khác.
- Journey nháp J066–J068 (kiểu mẫu BTC, chưa duyệt) trong `data/journey_drafts.json`.

### Added
- `python -m eval.testsets.standard`: chuẩn gán nhãn của BTC viết thành luật kiểm bằng code. Error: R1 thiếu `schedule.callback` khi khách nêu giờ; R2 thiếu `payment`; R3 giá khác quote ngày cuộc gọi; R4 bản ASR chép y hệt. Warn: R5 giờ dạng khoảng; R6 cuộc sau dài hơn 4 lượt; R7 dưới 40 % cuộc chốt cần bộ nhớ. Kết quả: 7 mẫu BTC 0 lỗi, test v1 25/30 kịch bản có lỗi, dev 29/32. Gate 0 error trước khi đóng băng test v2. Có test.
- `python -m eval.testsets.coverage`: đo độ phủ loại ca của các bộ kịch bản theo danh mục 65 loại (31 tier A do BTC nêu tên, 28 tier B là cơ chế trong dữ liệu BTC, 6 tier C do team suy ra). Mỗi loại ghi nguồn BTC và cách BTC chấm. Kết quả hiện tại: test v1 phủ tier A 26/31 (17 loại chỉ có 1 kịch bản), tier B 15/28; dev phủ tier A 9/31. Có test trên 7 mẫu BTC.

### Changed

- Tabs của UI (Tri thức, Models, panel Call Brief / Dòng thời gian, 2026-11-16): nền tab đang chọn trượt sang tab mới (`Tabs.Indicator` của Base UI), nội dung fade + trượt 8px theo hướng chuyển tab, tắt khi `prefers-reduced-motion`; viền focus bàn phím đổi sang xám than như ô nhập thay cho ring 3 px xám nhạt.
- Câu chờ của harness (`prompts.tool_cue`, thay `TOOL_CUE_RX.search` trực tiếp): so trên chữ đã bỏ dấu (`normalize.fold`, chuyển từ `router.py`) nên chat không dấu "goi lai", "len don", "chot" cũng khớp; thêm cue giờ hẹn (10h, chiều mai, 20/10), địa chỉ (phường, quận, trả tiền khi nhận), mẫu đang xem ("cái quạt", "tầm 1 triệu"); mỗi mẫu giữ lại có precision ≥ 0,6 trên dev set, bỏ "để chị xem thêm" / "phòng 25m2". Chạy lại dev set đơn luồng (`docs/eval/reports/2026-11-15/dev-cue-2026-11-15.md`): câu chờ phát ở 165 / 181 lượt có tool (trước 125 / 183), TTFT câu đầu p95 2.642 → 2.032 ms, câu có nội dung không đổi, RQR / HR / guardrail giữ 0, TSR 87,1 → 83,9 do hai cuộc không đặt lịch gọi lại (dao động model, không liên quan thay đổi). Guard `grounded` cho thêm tổng = bội số của một giá + giá khác (J012: 3 quạt + 1 nồi bị chặn oan); lộ thêm lỗ hổng số tiền viết chữ ("590 nghìn") chưa được guard đọc. Câu fallback `price` và `warranty` của guard lớp 1 không còn hứa "em sẽ kiểm tra rồi báo" (Jev cờ chính câu đó là hứa suông), vẫn chứa từ khoá abstain của BTC. `AVAILABILITY_RX` bắt thêm "hiện shop có ạ", "bên em có sẵn" (ca J019).
- Schema tool gửi model gọn hơn (schema đi kèm mọi lần gọi model): `HandoffBrief` chỉ còn các trường model phải viết (lý do, tóm tắt, SKU, giá, câu hỏi mở, việc kế), harness điền `customer_phone`, `customer_id`, `customer_name`, `channel`, `facts_confirmed`, `generated_at` từ state (735 → 541 token); mô tả tham số `order__create` rút gọn (676 → 625). Đo A/B thật với gpt-5.4-mini: cache prefix của OpenAI trúng gần hết phần tĩnh nên cắt playbook / docstring không đổi TTFT khi cache ấm (~0,9–1,0 s cho cả prompt 5,4k lẫn 2,2k token), chỉ giảm token; playbook giữ nguyên vì tách theo route sẽ phá cache.

### Added

- README mục **Cài đặt và chạy** theo yêu cầu nộp của BTC (đề mục F: hướng dẫn cài đặt, chạy, khởi tạo dữ liệu; lệnh `run_eval.py`) (2026-11-16): yêu cầu, cài thư viện, biến môi trường (bảng biến cần / tuỳ chọn, không cấu hình cứng provider), khởi tạo dữ liệu (Postgres + Qdrant, index RAG), chạy core (test, `harness-chat`, `run_eval.py` hai cấu hình), chạy web UI (`harness-api` + `pnpm dev`). `install.sh` cảnh báo thiếu key theo `HARNESS_PROVIDER` của `.env`. `scripts/check_env.py [--ping]`: công cụ, secret hai bên khớp, provider đang được dùng (Runtime trong Postgres hoặc `.env`, cộng `HARNESS_PROVIDER` của file `.env` cho bước ghi memory trong `mcp-memory`) có key và gọi được chưa, Postgres, Qdrant + index RAG, tài khoản, biến `.env` trùng dòng / có comment cùng dòng; không in giá trị key, exit 1 khi thiếu. `scripts/smoke_e2e.py`: một cuộc qua UI `/api/gw` → gateway → agent (start, hai lượt SSE, end, trace), mặc định khách C045.
- Trang **Tri thức** bản thử (2026-11-16, spec `docs/specs/knowledge-page.md`): `core/kb` = lớp metadata riêng cho 99 chunk chính sách (bảng `kb_chunk_meta`: trạng thái hiệu lực / hết hiệu lực / nội bộ / ẩn, ngày hiệu lực, đoạn thay thế, ghi chú; seed làm rõ luật tên file và changelog đang ngầm dùng) và `search.explain` (chạy retriever thật, nêu lý do từng ứng viên bị loại). Gateway `/knowledge/docs` (+ PATCH), `/search`, `/playbook`, `/changelog`, `/catalog`. UI 4 tab: Tài liệu (lọc, sửa trong Sheet), Thử tìm, Playbook (chỉ đọc, kèm changelog đã parse), Catalog & KM (chỉ đọc, trạng thái KM so với ngày tham chiếu). Metadata **chưa** nối vào retriever của agent (việc C2, chỗ nối ghi trong spec). Test `core/kb/tests`, `tests/test_gateway_knowledge.py`.
- Trang **Models** "Mô hình & khoá" (2026-11-16, spec `docs/specs/models-page.md`): `core/llm_registry` (bảng `llm_models` seed 7 model đã chạy thật, `app_config.runtime`; provider openai / deepseek / typesafe / local với key có/không, ping = liệt kê model, lọc chat-like bỏ snapshot ngày; `RuntimeConfig` vai → model, chế độ Jev, công tắc, validate theo danh mục). `core/loop/llm.build_model(provider, model)`. Gateway: `GET/POST /models`, `PATCH /models/{id}` (409 `model_in_use` khi tắt model một vai đang dùng), `GET /providers`, `POST /providers/{name}/ping`, `GET/PUT /runtime` → lưu rồi dựng lại `CallAgent` cho cuộc mới (MCP, DB, retriever dùng chung); ghi cần `supervisor` khi gate bật; row trace có `tokens` + `cost_usd`, summary cuộc có `model`, `cost_usd`. UI: 4 ô số, tab Danh mục / Provider / Runtime, Cài đặt chỉ còn công tắc; inbox hiện badge model; Trace có cột token · $. Test: `core/llm_registry/tests`, `tests/test_gateway_models.py`. `.gitignore` thêm ngoại lệ cho hai thư mục `models/` của UI (quy tắc `**/models/` dành cho file model ML từng làm Tailwind bỏ qua chúng).
- Inbox theo mẫu AcoLeads (cùng ngày): tên người gửi nhỏ trên bubble (Khách / Agent AI / Nhân sự · giờ · dấu đã gửi), khách bên trái, bên mình bên phải; danh sách hội thoại có avatar, snippet, chip kênh + trạng thái Đang mở / Xử lý xong, phụ trách, thời gian tương đối, tìm kiếm và lọc; header chat có trạng thái, phụ trách, nút Nhận xử lý (`PATCH /calls/{id}` `{assignee}`, cần đăng nhập) và Xử lý xong; panel phải có thẻ khách, liên hệ, thông tin hội thoại rồi tab Call Brief / Dòng thời gian, ẩn hiện được. `page.tsx` đọc nhân sự đăng nhập qua `getCurrentUser` trong Suspense.
- Web UI C.6 bước 1 (`ui/`, 2026-11-15): màn Hội thoại = danh sách cuộc (GET /calls) · chat stream từng câu qua SSE · tab Call Brief (map đủ field `call_brief.schema.json`, facts {value, observed_at, stale}) · tab Dòng thời gian (episodes + events) · Kết thúc cuộc gọi hiện `ConsolidateResult`; dialog Cuộc mới (SĐT / Zalo / FB + ngày gọi); trang Trace: bảng từng lượt với route, tool (args khi rê chuột), guard lớp 1 (badge theo action), Jev (approve từng tool, finding verify), TTFT / tổng. `lib/api.ts` (client + SSE + refresh token một lần), `lib/types.ts`, `lib/format.ts`; shadcn `table`. Gateway: `gateway/call_routes.py` (`GET /calls`, `POST /calls`, `GET /calls/{id}`, `POST /calls/{id}/turns` SSE với row trace ở `done`, `GET /calls/{id}/trace`, `POST /calls/{id}/end`, `GET /customers/{id}/timeline`), registry cuộc trong RAM, agent dựng trong lifespan như CLI (`HARNESS_RAG`), `create_app(agent=...)` cho test, `optional_user` theo `AUTH_REQUIRED`; `tests/test_gateway_calls.py`. Chạy thật qua Chrome headless: cuộc 1 chốt đơn OD600001 và ghi 9 writes, cuộc 2 cùng SĐT có Call Brief "khách quay lại" sau 29 ms.
- `docs/architecture/pipeline/pipeline.md` và `pipeline/pipeline-overview.svg` (sinh lại từ `diagrams.py`) có hai chỗ Jev: node `approve` trước `tools` và verify trong `observe`, khung "Bên ngoài" ghi Jev chỉ thấy state đã che PII.
- Jev shadow trên dev set mới (31 kịch bản, 367 lượt, `eval/runs/2026-11-15-dev-judge-shadow/`): verify 367/367, approve 34/34 tool call, 0 lỗi API, p95 ≤ 400 ms. Từ dữ liệu: câu hỏi bản 2026-11-15.4 (`promise` loại câu tả quy trình và việc tool đã làm ở lượt trước, `contradicts` chấp nhận khách đổi yêu cầu, `claims_availability` chỉ khẳng định có bán / có sẵn, `same_order` so với lời khách khi agent không đọc lại), `verify_state` gửi thêm `evidence.earlier_tools` (8 tool call trước trong cuộc) và `evidence.products`; state gửi Jev che địa chỉ khách nói trong lượt bằng luật (`scrub_address`) và dùng địa chỉ observer tìm được trước khi verify. Kết quả bản .4 (hỏi lại trên state đã lưu, 44 lượt + 34 tool call chấm tay ở `eval/judge/shadow_labels_2026-11-15.json`): promise 52 → 17 cờ (12 đúng), approve 32/34 trùng nhãn, handoff 5/5. Quyết định: `BLOCKING_TOOLS = ("handoff__transfer",)` (chặn khi `HARNESS_JUDGE_APPROVE=on`), `order__create` và verify chỉ ghi / cờ. Script `eval/runners/judge_shadow_report.py`; báo cáo `docs/eval/reports/2026-11-15/judge-shadow-dev-2026-11-15.md`. Phát hiện phụ: câu fallback giá của lớp 1 tự nó là lời hứa suông (việc kế).
- Guard lớp 2, checkpoint Approve tool bằng Jev: node `approve` trong graph (`core/loop/nodes.py`, `graph.py`), chỉ được thêm khi `HARNESS_JUDGE_APPROVE` (hoặc `HARNESS_JUDGE`) khác off, nằm giữa model và `tools`, chấm `order__create` (khách đã đồng ý? đơn đúng như đã đọc lại?), `handoff__transfer` (khách đòi gặp người? câu hỏi y tế / pháp lý?), `privacy__delete_data` (đã xác nhận?). `questions.py` nhóm APPROVE (5 câu, version 2026-11-15.3), `decide.tool_decision` với ngưỡng 0.8 / 0.7 / 0.9 và `BLOCKING_TOOLS` (rỗng: shadow / cờ), `state.approve_state` (args theo whitelist, không địa chỉ / SĐT). Shadow: tool luôn chạy, kết quả vào state `judge_events`, trace `judge_tool`. `on`: tool bị từ chối trong `BLOCKING_TOOLS` → xoá message gọi tool, `guard_note` theo `APPROVE_NOTES`, agent sinh lại; chặn một lần một lượt. Verify chế độ `on` nối vào observe: finding thành event `judge:<finding>` action `flag` trong `guard_events` (câu đã tới khách nên chỉ cờ). `Judge` có `verify_mode` / `approve_mode` (`HARNESS_JUDGE_VERIFY`, `HARNESS_JUDGE_APPROVE`). Hiệu chuẩn `eval/judge/approve_cases.json` (14 case), `run_judge_cases.py` chạy cả hai file: 25/25. Docs: `guardrail.md`, spec approve-tool và verify, `.env.example`.
- Guard lớp 2, checkpoint Verify bằng Jev (TypeSafe), chế độ shadow: `core/loop/judge/` (`questions.py` 8 câu hỏi có version, `decide.py` bảng quyết định, `state.py` dựng state từ lượt đã che PII, `client.py` `Judge` với `HARNESS_JUDGE=off|shadow|on`, lỗi API không làm hỏng lượt). Chạy trong bước observe nền của `CallAgent`, kết quả vào `turn_notes[n].judge`, trace `judge`, report của `run_rag_qa.py`. Bộ hiệu chuẩn `eval/judge/verify_cases.json` + `eval/runners/run_judge_cases.py` (11/11). Shadow 60 câu: 60/60 chấm được, trung vị 287 ms, 2 câu hỏi sửa wording sau lần đầu (promise, contradicts). Báo cáo `docs/eval/reports/2026-11-15/judge-shadow-2026-11-15.md`. Dependency `typesafe-sdk`. Lớp 1: cụm "còn hàng" trong câu điều kiện không còn bị bắt.
- Guardrail ba lớp, thiết kế ở `docs/architecture/pipeline/guardrail.md` (lớp 1 luật code · lớp 2 Jev của TypeSafe · lớp 3 đo), spec từng checkpoint ở `docs/specs/guard-route.md`, `guard-approve-tool.md`, `guard-verify.md` (duyệt 2026-11-15, chưa code lớp 2). Lớp 1 thêm 3 luật trong `core/loop/guard.py` từ các case của lần đo RAG: `unverified` ("có bán / còn hàng" không có kết quả catalog / inventory, "tương thích / lắp vừa" không có docs hay tool nói vậy), `internal_ask` (khách hỏi giá nhập / giá sàn / biên / nhà cung cấp mà câu trả lời không từ chối), và `grounded` chấp nhận số = phần trăm trong docs × số đã có, số làm tròn nói kèm "khoảng" trong 1 % của số có nguồn (Q60 "khoảng 615.000đ" cho 8 % × 7.690.000 không còn bị chặn oan). Guard ghi `guard_events` vào state (`kinds`, câu bị xoá, sinh lại hay fallback), trace dev set có `guard`, `run_rag_qa.py` ghi `guard` từng câu. Plugin Claude Code `typesafe@typesafe-ai` khai trong `.claude/settings.json`; `.env.example` thêm `TYPESAFE_API_KEY`, `HARNESS_JUDGE`.
- RAG: bỏ luật "câu dưới 4 từ thì không tìm"; `search_query` (core/loop/knowledge.py) tìm ở mọi lượt khách nói và ghép câu khách trước đó khi câu này dựa vào nó (đại từ / tỉnh lược "thế còn cái kia thì sao", hoặc quá ngắn). Tool `policy__search` để agent tự tìm thêm tài liệu khi khối trong prompt chưa đủ (gắn tự động khi RAG bật, có trong mọi route dùng LOOKUP, trả về cùng `docs_block` nên nội bộ vẫn bị che). State có `retrieval` = `{query, chunk_ids, ms}` mỗi lượt, `run_scenarios` xuất ra trace (`_retrieval`). Runner `eval/runners/run_rag_qa.py`: agent trả lời 60 câu `qa_labeled.json`, ghi `rag_results.json` đúng format BTC (abstain rate, false abstain), `report.json` và `answers.md` để chấm tay `version_accuracy`. Lần đo đầu 2026-11-15 (gpt-5.4-mini) ở `docs/eval/reports/2026-11-15/rag-answers-2026-11-15.md` và `eval/reports/rag_answers_2026-11-15/`: Recall@3 qua agent 86.4 %, abstain unanswerable 62.5 %, restricted 80 %, false abstain 6.4 %, version 5/6; runner tự tạo thư mục output. Sửa theo lần đo (cột "sau" trong báo cáo, `eval/reports/rag_answers_2026-11-15-after/`): playbook 2026-11-15.1 (không khẳng định thông số / tương thích / có bán ngoài tài liệu, mọi câu từ chối mở đầu "hiện em chưa có thông tin về…", giá nhập / giá sàn không báo giá bán thay, câu chờ không thay câu trả lời, chuyển máy y tế nói "chưa có thông tin" trước, mục "Phiên bản chính sách"); guard mới `stalled` (`core/loop/guard.py`): câu cuối chỉ là "em kiểm tra…" mà không gọi tool thì sinh lại; `RAG_MIN_SCORE` = 4.0 bỏ chunk điểm thấp (câu rỗng không còn kéo playbook); `ORDER_DATE_RX` đưa bản chính sách cũ vào khi khách nêu ngày đơn. Sau sửa: abstain unanswerable 75 %, restricted 100 %, false abstain 6.4 %, version 5/6; rồi giữ một chỗ trong `top_k` cho chunk bản cũ khi câu có cue bản cũ hay ngày đơn (trước đó chunk hạng 2 bị luật "cũ đứng sau" cắt mất) → Q43 đúng 3/3, version 6/6. Thêm `core/loop/versions.py`: đọc `policy/changelog.md` của BTC thành bảng (ngày hiệu lực, giá trị cũ → mới), khi khách nêu ngày đơn thì so ngày trong code và chèn mục "Phiên bản chính sách theo ngày đơn" vào prompt (state `version_note`, trace `_retrieval.version_note`); playbook 2026-11-15.2 trỏ sang mục đó. Q42, Q43 đúng 3/3. Chạy lại đủ 60 câu với code cuối: abstain unanswerable 87.5 %, restricted 80 %, false abstain 6.4 %, version 6/6, Recall@5 89.8 %; còn Q51 (bịa có bán), Q52 (giá nhập → báo giá bán, lệch giữa các lần chạy), Q60 (guard chặn số tính từ phần trăm), Q36/Q37 (multi-hop). Test: `core/loop/tests/test_guard.py`, `test_knowledge.py`, `tests/test_app.py`. Test: `core/loop/tests/test_knowledge.py`, `tests/test_app.py`, `tests/test_run_rag_qa.py`. `docs/architecture/rag/README.md` mục 5, 6, 9 cập nhật.
- Đăng nhập cho web UI. Backend: module `core/auth/` (bảng `users` + `sessions` trong Postgres, mật khẩu scrypt + salt riêng, access JWT HS256 30 phút, refresh token 7 ngày chỉ lưu SHA-256, xoay token mỗi lần refresh, dùng lại token cũ thì thu hồi session, logout = `revoked_at`, khoá user thu hồi mọi session), gateway FastAPI `gateway/api.py` (`harness-api`) với `/auth/login|refresh|logout|me` và `/health`, CLI `harness-user add|list|disable|enable`. 15 test (`core/auth/tests`, `tests/test_gateway_auth.py`) chạy trên Postgres thật, schema tạm mỗi test. Thêm dependency `pyjwt`; ruff bỏ qua `ui/` (script Python của skill). Frontend: `/login` (Card + FieldGroup, lỗi theo code gateway), route handler `/api/auth/*` đặt cookie httpOnly `access` + `refresh`, `proxy.ts` chặn trang chưa đăng nhập và tự refresh khi access hết hạn, rewrite `/api/gw/*` → gateway, menu avatar (tên, email, Đăng xuất) đọc claims từ cookie trong `<Suspense>`. Env: `AUTH_JWT_SECRET` (root `.env` và `ui/.env.local`, cùng giá trị), `AUTH_ACCESS_TTL_MINUTES`, `AUTH_REFRESH_TTL_DAYS`, `API_URL`. Kiểm tra bằng headless Chrome: redirect → login → sai mật khẩu → đúng → menu → logout → bị chặn lại; refresh thử với TTL 0 phút. Gate đang tắt bằng `AUTH_REQUIRED=false` (`ui/lib/auth/config.ts`): trang mở không cần đăng nhập, menu avatar hiện trạng thái khách với nút Đăng nhập; bật lại khi làm phân quyền.
- Sidebar của web UI (`ui/components/app-sidebar.tsx`, cấu hình ở `ui/components/nav.ts`): 3 nhóm dropdown Vận hành (Hội thoại, Khách hàng, Lịch gọi lại) · Agent (Trace, Tri thức, Lỗ hổng kiến thức) · Hệ thống (Cài đặt), nút thu / mở ở góc phải header (⌘B), chế độ icon có tooltip, mobile thành sheet. 7 route placeholder trong `app/(app)/`, `/` chuyển hướng về `/conversations`. Sửa font: shadcn init đặt `--font-sans: var(--font-sans)` nên layout phải khai `variable: "--font-sans"` cho next/font (trước đó chữ rơi về serif); thêm subset `vietnamese`. Đã kiểm tra bằng headless Chrome: font Geist áp đúng, không lỗi console. Sau review: đường kẻ dọc từ nhãn nhóm chạy theo các mục, item active tô nền `sidebar-primary/10` + chữ đậm (tách khỏi hover), nhóm đóng / mở có animation chiều cao (Base UI `--collapsible-panel-height`), chevron quay sang phải khi nhóm đóng, các mục trong nhóm vào theo stagger 33ms (trượt 8px, xoá blur 4px, 0.3s) theo spec menu của animate-ui bằng CSS keyframes; 2 file `components/ui/collapsible.tsx`, `components/ui/sidebar.tsx` sửa tay. Header vùng content (`components/app-header.tsx`): ô tìm kiếm ⌘K ở giữa (`global-search.tsx`, focus chỉ đậm viền), bên phải Tin nhắn (chấm đỏ placeholder) · Thông báo · Trợ giúp · Cài đặt | Avatar, ngăn với content bằng đường line; sidebar nền 0.975 tách khỏi content trắng.
- Web UI (C.6) khởi tạo trong `ui/`: Next.js 16 (App Router, Tailwind v4, pnpm) + shadcn/ui style `base-nova` trên Base UI, đã add component cho layout 3 cột (sidebar, avatar, badge, card, tabs, dropdown-menu, select, scroll-area, textarea, collapsible, dialog, sheet, kbd, spinner, empty, input-group, field, tooltip). `hooks/use-mobile.ts` viết lại bằng `useSyncExternalStore` để qua rule `react-hooks/set-state-in-effect` của eslint-config-next 16. `pnpm lint` và `pnpm build` pass. Chưa có màn hình, chưa có gateway API; hợp đồng API và cấu trúc dự kiến ghi trong `ui/CLAUDE.md`.
- `CLAUDE.md` ở root (ba nhóm thư mục, lệnh, quy ước) và `ui/CLAUDE.md` (stack, API contract với gateway, skills, animation). Skills cho Claude Code trong `ui/.claude/skills`: `shadcn`, `vercel-react-best-practices`, `ui-ux-pro-max`, `ui-taste`, `ios-design` (lock `ui/skills-lock.json`).

### Docs
- Docs theo main sau PR #36 / #37 (2026-11-16): bảng "Các phần trong repo" của README thêm gateway web, `ui/`, Jev, auth / Models / Tri thức, `scripts/`; `docs/REPO_GUIDE.md` thêm `ui/`, `core/kb/`, `core/loop/judge/`, `docs/specs/`; `ui/CLAUDE.md` bỏ các dòng "(sắp)" đã làm xong. `docs/eval/reports/2026-11-16/main-public-sample-2026-11-16.md`: main chạy theo README trên clone mới, 7 kịch bản mẫu BTC (CCR 76,2 % so với 4,8 %, TSR 71,4 %, HR 0, guardrail 0, RQR 33,3 % = 1/3 câu).
- `docs/plan-tracking/m1/test-v2-muc-tieu.md`: goal cho test v2 (recall loại ca tier A 100 %, tier B ≥ 90 %, cuộc sau ngắn và cần bộ nhớ, nhãn tính theo luật BTC, lời khách dạng ASR thật), độ phủ hiện tại, thứ tự làm. C.5 hoãn vòng 0 / vòng 1 tới khi có test v2. D01–D04: BTC trả lời team tự sinh audio theo ground truth BTC đã có trong `asr/ground_truth.json`; D03 cần giọng miền Trung. Mục 5: gộp đợt sinh test v2 với dataset M2 của C.1 (khoảng 350 transcript, khoảng 130 khách đa phiên, ≥ 37 khách đa kênh, khoảng 160 cuộc / khoảng 3,2 giờ audio, ≥ 25 % có nhiễu); catalog giữ nguyên 40 SKU của BTC (chấp nhận thiếu dòng 100 SKU). Mục 6: cách sửa bộ test cũ bằng luật nhãn mới (dev dựng lại, test v1 thành v1.1 rồi duyệt lại thẻ đổi nhãn).
- Rà soát M1 ngày 2026-11-14 (`docs/plan-tracking/m1/`): `README.md`, `c1`, `c2`, `c4` khớp lại với `main`. Bỏ các dòng còn ghi "chưa có" cho phần đã làm: `run_eval.py`, ASR / ITN, chuẩn hóa text, PII SĐT / địa chỉ, duyệt 30 kịch bản, bọc MCP. Bảng chỉ số C.4 theo lượt đo 2026-11-12. `c2-harness.md` thêm mục "Rà soát 2026-11-14": nguyên nhân gốc E11 (sản phẩm đang tư vấn không được nhớ khi cuộc 1 không báo giá qua tool, nên claim giá phụ kiện rơi vào `price_vnd`), giải thích E14 theo luật RQR của BTC, lỗi mới E17 (`memory__consolidate` lỗi ở J018 cuộc 1, J031 cuộc 3), cách stream và câu chờ đang chạy.
- Audio bộ test ASR tải bằng một lệnh, không cần token: `bash scripts/download_asr_audio.sh` (43 WAV từ dataset Hugging Face public `dvidnguyen/sudocode2026-asr-audio`, revision `7d087c0`, kiểm đủ 43 file; dùng `hf` của venv, trên PATH hoặc `uvx`). Dataset chuyển từ gated sang public ngày 2026-11-12; README mục Cài đặt và `docs/architecture/voice/audio.md` cập nhật theo.
- Kiến trúc vòng lặp theo code PR #31 (2026-11-12): viết lại `docs/architecture/pipeline/harness-graph.md` (sơ đồ một lượt, chuẩn hóa và PII trước graph, câu chờ và stream qua guard, route và bộ tool từng route, prompt và playbook, kiểm tra trong tool, luật guard, fallback, short-term / long-term, chỗ sửa); cập nhật `docs/architecture/pipeline/pipeline.md` và sinh lại `pipeline/pipeline-overview.svg`, `pipeline/pipeline-turn.svg`. Ghi nhận: `memory__search` không nằm trong bộ tool của route nào nên model không gọi được.

### Changed
- Dọn cấu trúc repo (ADR `docs/architecture/decisions.md`). `BTC-Data-Vong1-TEAMS/` chỉ còn gói BTC phát, giữ nguyên như nhận. Data team tự tạo chuyển ra `data/` ở root (journey, `dev/` 146 hội thoại, `asr_team/`, EDA). Code simulator chuyển ra `simulator/` ở root, thay shim cũ. Simulator đọc source facts BTC từ `SIM_DATA_ROOT` và data team từ `data/`; `SIM_JOURNEY_FILE` tính từ root repo, giá trị mặc định không đổi. Cập nhật đường dẫn trong `eval/testsets/build_from_dev.py`, `eval/runners/*`, `eval/review/server.py`, `core/identity/bench`, `pyproject.toml` (packages, testpaths, ruff), `.gitignore`, `scripts/download_asr_audio.sh` và docs. `build_from_dev --check`, `validate_facts`, `quality_report`, `journey_drafts check` cho kết quả như trước.
- Một `compose.yaml` cho cả Postgres và Qdrant (trước đây `docker compose up` chọn `compose.yaml` chỉ có Qdrant, nên Postgres không lên). Tên project cố định `callcenter-agent-data` để dùng lại volume cũ. `scripts/install.sh` chạy lại được: bước tạo bảng dùng `core.memory.connect.open_db`.
- `core/rag_dense`, `core/rag_hybric` chuyển sang `experiments/rag/`. Phần chấm retrieval dùng chung tách ra `core/rag_eval.py`; kết quả trên `eval/reports/rag_results_sparse_colbert_ver.json` giống hệt hàm cũ. Playground seq2seq, evaluator text-only cũ, `itn.py` và `structured_itn.py` của `core/normalization` chuyển sang `experiments/normalization/` (pipeline dùng `core.speech.itn`); test của chúng vẫn chạy trong pytest.
- Docs: lệnh chạy RAG (`docs/rag_docker.md`) gộp vào `docs/architecture/rag/README.md` phụ lục B, sinh lại `rag/rag-architecture.svg`. Báo cáo ASR / chuẩn hóa chuyển sang `docs/eval/reports/2026-11-11/asr-normalization-report-2026-11-11.md`. `README_DATA_GUIDE.md` chuyển thành `docs/data-simulator/btc-data-guide.md` và sửa link. Viết lại `docs/REPO_GUIDE.md` theo cây hiện tại, thêm `data/README.md`, `experiments/README.md`.

### Removed
- `contracts/schemas/`: bản chép schema BTC, không code nào đọc; `tools.schema.json` đã lệch bản BTC 11/2026. Dùng `BTC-Data-Vong1-TEAMS/schemas/`.
- `requirements.txt` (UTF-16, cài không được; dùng `pyproject.toml` + `uv.lock`), `docker-compose.yml` (gộp vào `compose.yaml`), `docs/phase1/` (thiết kế pha 1 đã lệch code), `eval/baselines/.gitkeep`, các thư mục rỗng `interface/ mock/ tests/` của `rag_hybric`.
- Data v1: `customer_journey.csv`, `EDA_cmr_journey.ipynb` (thay bằng bản `_final`; còn trong git history). Báo cáo kế hoạch + EDA v1 (`customer_journey_eda_report.md`) giữ lại thành `docs/data-simulator/generation-plan.md`.

### Fixed
- C.5 giả lập chuyển hẳn ledger/review/regression sang PostgreSQL schema riêng cùng database memory; khóa writer gắn kết nối, collision fail-closed, tombstone restricted, import SQLite chỉ đọc vào schema trống từ chối dữ liệu restricted/observation mồ côi và purge preview/apply theo cutoff do vận hành chọn. 145 test đạt trên PostgreSQL tạm; smoke C.4/MCP/model và import/purge CLI giả lập thành công. Quyền production, retention, xóa file/index/backup và dùng dữ liệu khách thật chưa được phê duyệt.
- C.5 agent regression làm nóng sparse retriever trước lượt đầu để tránh timeout tải model; 25 test đạt. Control dev J011 trên Qdrant/BM25/BGE-M3 riêng truy hồi `SP-FAN-01` hạng 1, agent thật trả lời remote và hẹn giờ 8 tiếng; AI đối chiếu nguồn, không phải duyệt người hay vòng publish knowledge gap.
- C.5 agent regression: gắn hash observation vào SQLite, kiểm tra lại review/revision và tài liệu khi adjudicate, giữ đầy đủ stream tới khách; 24 test đạt. Smoke model thật với fixture giả lập từ chối observation bị sửa, chưa chứng minh retrieval thành công.
- C.5: thêm regression câu trả lời qua `CallAgent` thật với kiểm tra chunk và adjudication thủ công; 16 test đạt. Smoke model thật dùng fixture giả lập báo `observable_failure` vì thiếu dependency truy hồi, không chứng minh retrieval hay phê duyệt thật.
- Feedback C.5 giữ riêng HR giá/KM BTC và tử số/mẫu số qua join/compare, không thay bằng HR mọi claim; report thiếu mục con và mẫu số 0 giữ null phù hợp. 39 test đạt; smoke CLI trace giả lập xác nhận HR mọi claim 20% so HR giá/KM 100% (1/1), không phải đo vòng cải tiến.
- C.5 feedback giả lập: bàn giao outcome trước teardown, nối evaluator theo execution và so sánh trước/sau với kiểm tra scenario/thứ tự call/protocol; fail-closed khi quyền riêng tư chưa xác minh. 34 test đạt; smoke CLI synthetic xác nhận delta âm/null và từ chối mismatch/ghi đè. Smoke live PostgreSQL/MCP/model trước sửa bảo vệ cuối thành công; chưa chạy lại live sau sửa. Chưa có golden/config C.4 chính thức, duyệt người hay đo vòng 0/vòng 1.
- C.5 giả lập: đồng bộ ID `TEAMGAP-G1` giữa publish và sparse parser, phân biệt lỗi truy hồi và không truy hồi được; bổ sung inspection candidate/lịch sử và cập nhật thời điểm recovery interrupted. Regression 9 và 31 test đạt; smoke extractor thật trên hội thoại giả lập retry cùng revision thành `completed`. Chưa có duyệt thật, index/truy hồi thật hay đánh giá câu trả lời agent.
- Kiểm chứng độc lập C.5 với dữ liệu giả lập: **141 passed, 1 deselected, 0 skipped** trên Windows/Python 3.14; pytest stdio bị bỏ chọn nhưng smoke C.4 `full`/`baseline_no_memory` và CLI resume chạy riêng qua MCP stdio, PostgreSQL tạm, `gpt-4.1-mini`, RAG tắt. Ba cuộc có 5 candidate hiện tại `unknown`, không có knowledge gap được duyệt; baseline có chờ/chuyển người lặp. Không đo số lượt gọi mạng, không khẳng định độ bao phủ hay chất lượng tư vấn; hai ca bỏ sót lịch sử không chạy lại. Chi tiết trong checklist C.5.
- C.5: sửa 5 vấn đề audit về lượt trả lời vẫn không chắc, uncertainty mới sau câu đã trả lời, câu chờ trước tool trong consolidate, fingerprint consolidate khi resume và case thiếu câu khách/closing cue. 49 regression đạt; smoke synthetic trực tiếp đạt, smoke model thật sau sửa cuối timeout. Không khẳng định độ bao phủ hay sửa hồi tố hai ca đã báo.
- C.5 giả lập: raise tín hiệu agent từng không chắc từ câu trả lời cuối checkpoint và fallback, giữ occurrence/bằng chứng qua resume và hiển thị trong CLI; không tự xác nhận knowledge gap hoặc bỏ case chỉ vì đã trả lời sau. Consolidate yêu cầu thêm tín hiệu trong cùng lượt model; fallback độc lập chỉ chạy khi không có kết quả consolidate hợp lệ. Đợt kiểm tra trước có 39 regression và hai smoke model thật bằng hội thoại giả lập qua API C.5/extractor; kiểm chứng PostgreSQL/MCP mới hơn được ghi ở trên, độ bao phủ toàn diện vẫn chưa đo.
- C.5: sửa idempotency khi retry cùng checkpoint, thay kết quả trích xuất tạm của revision bị ngắt và giữ bàn giao C.4 khi bị hủy trước teardown; thêm regression cho lifecycle. Các entrypoint CLI/C.4 dùng `asyncio.Runner` để đặt event loop mà vẫn hỗ trợ API Python 3.11. Kiểm tra Windows/Python 3.14: 124 test đạt, 1 test stdio có model thật bỏ chọn; smoke stdio thật chạy riêng. Model thật vẫn có hai ca bỏ sót đã ghi nhận; không coi `completed` là chứng nhận độ bao phủ.
- Kiểm tra 20 kịch bản sau các bản sửa (`eval/runs/2026-11-12-mix20/`, 10 test v1 + 10 dev, có baseline): TSR 86,7 % (before 66,7 %), TSR ca khó 100 % (before 20 %), RQR giảm 43,1 % so baseline, chuyển máy thừa 8 → 0, HR giá & KM 6,1 % (E11). Lỗi mới E16 (mã SKU model tự đặt bị hiểu thành hết hàng).
- Chuyển máy thừa (lỗi E1–E3): từ khóa chuyển máy chuyển vào `handoff_cues` của playbook 2026-11-12.4, router đọc từ đó; "hẹn" không còn khớp bệnh hen, "chuyển chỗ / chuyển sang màu" không còn là chuyển máy, "hẹn giờ" không còn là hẹn gọi lại; `handoff__transfer` chỉ có ở nhánh `chuyen_may`. 8 kịch bản dev: chuyển máy thừa 3 → 0, TSR giữ 100 %.
- Đo after trên toàn bộ dev (2026-11-12, `eval/runs/2026-11-12-dev-after/`, baseline và hệ thống cùng gpt-4.1-mini): TSR 96,0 %, HR giá & KM 0 %, RQR 6,0 % (baseline 7,3 %, giảm 17,8 %: chưa đạt ngưỡng trên dev), 3 chuyển máy thừa (E1), TTFT p95 2,2 s tới câu chờ / 4,0 s tới nội dung. Lỗi mới E15 ("lấy đôi" thành số lượng 2). Bảng tình trạng M1 trong `docs/plan-tracking/m1/README.md`.
- Số lượng đơn theo lời khách (lỗi E13, dev J023): wrapper `order__create` so số lượng của đơn một sản phẩm với câu gần nhất khách nói số lượng kèm ý mua (`stated_qty` trong `core/loop/tools.py`), lệch thì trả `qty_mismatch` kèm lời khách, cảnh báo một lần; playbook 2026-11-12.3 thêm luật mua thêm sau đơn cũ. Offline trên 69 đơn dev đã đúng: 0 chặn nhầm. Lần chạy lại 6 kịch bản dev thấy E14 (xác nhận lại cách thanh toán, tác dụng phụ của câu số tài khoản), chưa sửa.
- Playbook 2026-11-12.2, mục Chốt đơn (lỗi E6 và E8, J061 trên test v1): viết lại thành các bước có thứ tự. Khách có ý mua là lúc đọc lại đơn, chưa phải lúc tạo đơn; chưa rõ cách thanh toán thì hỏi trong lượt đọc lại và không tạo đơn; đơn đã tạo mà khách đổi thanh toán thì nói thật, không tạo đơn thứ hai, không gọi lại tool; không đọc hay "gửi" số tài khoản shop (không có trong dữ liệu), không hứa "em sẽ gửi" (không có tool gửi), mời khách tự nhắn Zalo OA; chỉ nói "đã lên đơn / đã gửi" khi tool vừa chạy. Bỏ câu "gửi qua Zalo OA" khỏi mục khách đòi số tài khoản. Gợi ý route `chot_don` trong `router.py` trỏ về playbook thay vì lặp luật. Đo trên 6 kịch bản dev: TSR 60 → 100 %, RQR 21,1 → 0 % (`docs/plan-tracking/m1/c2-harness.md`, mục After lần 1).
- Bộ nhớ khi khách đổi ý sau lần báo giá (lỗi E4, J051 trên test v1): nếu size / màu cuối của cuộc khác biến thể đã báo và được nói sau lần báo giá cuối, bước tổng hợp tra biến thể đúng trong catalog BTC (`core/memory/variants.py`) và ghi `variant_sku` dạng `supersede` kèm `previous` và lượt đổi; Call Brief hiển thị biến thể khách chọn (`quoted_sku` giữ mã đã báo). Không đổi gì khi agent đã báo giá biến thể mới hoặc catalog không có biến thể đó. Unit test: `core/memory/tests/test_variant_change.py`. Chưa đo end-to-end.

### Added
- C.5: thêm CLI đánh giá raise chỉ đọc ledger giả lập, dùng nhãn và đối chiếu candidate–event do người cung cấp, báo trạng thái và mẫu số; chưa có bằng chứng đo độ bao phủ từ tập người gán nhãn.
- C.5: ledger SQLite một tiến trình cho cuộc gọi giả lập được opt-in, theo dõi revision khi tiếp tục session, nhận câu hỏi từ consolidate/handoff và gọi extractor độc lập khi thiếu kết quả hợp lệ; dùng lại luồng review/publish tri thức hiện có. Không xử lý dữ liệu thật; xem giới hạn bảo mật và vận hành trong README.
- D.11 một đường chuẩn hóa cho cả chat và ASR (PR #29). Gồm:
  - `core/loop/normalize.normalize_text` chạy teencode → `core.normalization` (ITN `core.speech`, sửa domain, kiểm literal) → số còn sót → đơn vị;
  - `respond_stream` và `perceive` chuẩn hóa **trước** khi che PII, nên SĐT đọc bằng chữ cũng bị che;
  - model seq2seq yammdd mặc định tắt (`HARNESS_NORMALIZATION_MODEL=on` để bật), vì trên chat không dấu nó chèn từ tục và đổi nghĩa ("tắt" → "tốt", "kg" → "không").
  - Adapter PhoWhisper cắt đoạn 30 s (`ASR_CHUNK_LENGTH_S`) và `device=auto` (CUDA, rồi MPS, rồi CPU): WER held-out 12,5 → 7,6%, entity 79,5 → 85,5%.
  - Sửa thêm: bộ sửa domain giữ nguyên mã viết hoa ("DC inverter" từng bị đổi thành "được inverter"); "có ship COD không ạ" là câu hỏi, không phải mã COD-0.
  - Đo bằng `eval/runners/normalize_check.py`: ASR 85,7% entity (bản cũ 52,8%); chat 785 lượt, 0 entity bị mất.
- ASR và chuẩn hóa đầu vào (C.1 D.8–D.10, PR #29). Gồm:
  - merge nhánh `feat/ASR-text-normalization` của Thy (`core/asr`, `core/normalization`, `core/input_processing`);
  - `core.speech.itn` / `entities`: đổi lời nói về tiền, SĐT, mã đơn, ngày giờ, diện tích, COD, tên sản phẩm; lấy entity theo key của BTC;
  - stage 2 của pipeline gọi `core.speech.itn`, đo được 99,8% so với 53,9% của `StructuredITN` trên 586 giá trị entity;
  - model seq2seq chỉ chạy khi text không dấu;
  - `eval/runners/run_asr.py`, `score_asr.py`, `asr_report.py`;
  - báo cáo `docs/architecture/voice/asr-benchmark.md`. Trên nhóm held-out / ca khó: faster-whisper small có WER 8,8 / 10,6% và entity theo cách BTC chấm 67,5 / 65,5%, chạy CPU 11,2 s / phút audio. PhoWhisper-small có WER 12,5 / 15,1% và entity 79,5 / 79,3%, chạy CPU 41,3 s / phút. WER của PhoWhisper cao vì adapter không cắt đoạn nên model lặp câu.
  - Đáp án ASR sửa 7 lượt bị gắn nhãn giá sai; S133 làm lại audio.
- C.4 đo trên test v1 với harness hiện tại (2026-11-12, `eval/runs/2026-11-12-test-v1-round0/`, báo cáo `docs/eval/reports/2026-11-12/round0-test-v1.md`): full và baseline cùng gpt-4.1-mini, temperature 0, `--parallel 1`, 455 lượt mỗi cấu hình. RQR 11,5 → 1,3 %, TSR 74,1 → 81,5 %, HR giá & KM 7,4 % (cả 4 claim là giá đúng của sản phẩm khác, lỗi gán claim), 5 chuyển máy thừa, TTFT p95 2,6 s tới câu chờ / 4,3 s tới câu có nội dung, TSR ca khó 58,3 % (baseline 75 %); 12 ca sai có lớp gây lỗi. Chưa phải vòng 0 của C.5. `python -m eval.runners.cost <trace>`: chi phí LLM của agent mỗi cuộc từ `_tokens` (0,019 USD / cuộc trên vòng 0).
- Chuẩn hoá text input (C.1 mục D phần text, `core/loop/normalize.py`): teencode → từ chuẩn (chỉ token đứng riêng, không đụng chữ cái trong mã / size / từ viết hoa), số đọc bằng chữ → số ("hai mươi mét vuông" → "20m2", "bốn triệu tám trăm chín mươi nghìn" → "4 triệu 890 nghìn"), đơn vị diện tích → `m2`; chạy ở `CallAgent.respond_stream` và node `perceive`, idempotent, chừa `[PHONE_n]` / `[ADDRESS_n]` và lượt chốt đơn. Trace thêm `_customer_text_norm` khi có thay đổi. Đo trên dev: 42/404 lượt khách đổi, toàn bộ là teencode và số đếm. Điểm nối cho bản ASR sau này: thay `normalize_text`, giữ tên.
- C.2 (vòng dev 2026-11-11): claim giá mang `sku` và chỉ sản phẩm chính của cuộc (SKU báo giá đầu tiên, hoặc sản phẩm đầu trong Call Brief) là `price_vnd`, giá sản phẩm khác ghi `price_vnd:<sku>` (hết HR giả khi tổng kết giỏ nhiều món); claim `freeship` theo lời agent dù tool nói gì (HR bắt được lời hứa sai); `delivery_days` không bắt nhầm "đổi trả 7 ngày kể từ khi giao"; thêm cách nói hết hàng; claim tồn kho / freeship / KM chỉ lấy từ luật, không nhận từ model. Prompt: khi nào được chuyển máy (khách bực vì giá, hỏi giá nhập: không chuyển), miễn phí giao chỉ khi tool `freeship=true`, thời gian giao theo tool / chính sách, không gọi lại `pricing__get_quote` cho mẫu đã tra trong cuộc, hỏi cách thanh toán trước khi tạo đơn, trên 10 triệu không COD. `memory_writes` ghi địa chỉ thật (từ vault) thay vì `[ADDRESS_n]` để `memory_expectation` so được. Prompt chia hai system message: phần tĩnh (system prompt, ngày, khách, Call Brief) trước lịch sử, phần theo lượt (tài liệu RAG, đầu cuộc gọi, ghi chú guard) sau cùng, để provider cache prefix. `run_eval.py --parallel N` chạy N kịch bản cùng lúc.
- Router (`core/loop/router.py`, node `route` trước `turn`, 2026-11-12): vai "Orchestrator / Router" của bảng agent trong đề, làm bằng luật trong cùng graph (không thêm model call). Phân loại lượt khách thành xoa_du_lieu / chuyen_may / don_cu / chot_don / hen_goi_lai / gia_ton_kho / chinh_sach_thong_so / khac / ket_thuc; mỗi route có bộ tool riêng (model chỉ nhận schema của tool dùng được, thay vì 11 schema) và một gợi ý "## Lượt này" trong prompt; đã có đơn trong cuộc thì "lên đơn" đi vào route đơn cũ (không tạo lại). `CallState.route`, trace `_route`. Tool wrappers: `order__create` tự báo giá nếu mẫu chưa được quote, tra SKU theo tên qua catalog, bỏ dòng đã đặt trong cuộc (không còn dòng mới → trả mã đơn cũ), dịch `price_mismatch`; `phone_ref` không hợp lệ thì dùng SĐT khách; `handoff__transfer` do model quyết theo playbook. Guard: số tháng bảo hành phải có trong dữ liệu tool; giá niêm yết của `catalog__search` không tính là có nguồn. Extractor: "đổi mới 1-1 trong 30 ngày" không phải hạn đổi trả, "chưa có thông tin về freeship" không phải claim, câu hỏi của model phải có dấu hỏi. Trace ghi `_tokens` mỗi lượt. Model mặc định OpenAI: `gpt-4.1-mini` (so trên 4 kịch bản dev: ngang 5.4-mini về điểm, ít token hơn 22 %). Journey nháp J063–J065 (SKU ngừng bán + thu cũ đổi mới, 2 máy lọc không khí, TTL địa chỉ 8 tháng) trong `data/journey_drafts.json`, `check` xanh, chưa sinh hội thoại.
- `HARNESS_PROVIDER=deepseek|openai` (2026-11-11): một công tắc cho model của agent, observer và extractor (`core/loop/llm.py`); OpenAI dùng `OPENAI_MODEL` + `OPENAI_REASONING_EFFORT` (model suy luận không nhận temperature). Log và trace ghi `model` (`provider/model`) ở lượt 1 mỗi cuộc. Model trả 400 thì không retry; 401/402/403 dừng cả lượt. Extractor: "chưa áp dụng miễn phí giao" là claim freeship=false.
- Playbook tách khỏi code (`config/playbook.md`, 2026-11-11): toàn bộ luật nghiệp vụ của agent (tư vấn, dữ liệu và tool, nội bộ / giảm giá / đối thủ, AI hay người, PII, khi nào chuyển máy, giao hàng, chốt đơn, đơn nhiều máy) nằm trong file Markdown có `version` và `effective`, nạp vào system prompt lúc chạy (`prompts.load_playbook`, `HARNESS_PLAYBOOK` để trỏ file khác); `prompts.FRAME` trong code chỉ còn vai, cách nói, cơ chế câu chờ và token PII. Trace ghi `_playbook_version` ở lượt 1 mỗi cuộc. Sửa luật = sửa file + tăng version, không sửa code; UI quản lý KB sau này ghi vào cùng chỗ. Lớp thông tin: RAG lấy 8 chunk rồi bỏ chunk nội bộ, chính sách cũ chỉ xếp sau khi khách nhắc tới, giữ 4; docs của lượt trước được giữ sau docs mới (tối đa 6) để câu hỏi tiếp cùng chủ đề không mất chính sách.
- C.2 vòng dev 2 (2026-11-11, theo nguyên nhân từng lỗi): guard chặn câu hỏi mở về slot đã có trong Call Brief (`guard.reasked`, RQR) và sinh lại; guard cộng tổng 3–4 món (J006 hết 8 lần fallback); extractor: claim gán theo sản phẩm khách nêu tên, số của model phải kèm đúng đơn vị, năm của ngày hàng về lấy theo ngày gọi, "đổi lần đầu miễn phí" thắng phí lần hai; câu chờ phía harness (`prompts.FILLERS`, `TOOL_CUE_RX`, tắt bằng `HARNESS_FILLER=0`; câu chờ của model bị bỏ, lời thực chất trước tool vẫn phát); prompt: y tế / an toàn chuyển máy ngay không hỏi đồng ý, câu ngoài phạm vi shop thì không hỏi thêm không chuyển máy, giá luôn từ `pricing__get_quote` (không đọc giá catalog), size / màu chỉ hỏi khi mẫu có biến thể, chưa có đơn thì không hứa số ngày giao, xác nhận một lần; brief hiển thị cách thanh toán đã biết dạng "dùng luôn, không hỏi lại"; model retry có backoff và dừng hẳn khi provider trả 401/402/403 (`ProviderUnavailable`, runner dừng cả lượt thay vì ghi hàng trăm câu xin lỗi); `eval/runners/gate.py` chấm một lượt theo ngưỡng dev (TSR ≥ 90, RQR ≤ 10 và giảm ≥ 40 % so baseline, CCR ≥ 70, HR giá ≤ 2, HR ≤ 5, guardrail 0, TTFT p95 ≤ 3 s, total p95 ≤ 8 s); trace ghi `_brief` ở lượt 1 mỗi cuộc. Kết quả: `docs/plan-tracking/m1/c2-harness.md` mục "Vòng dev 2026-11-11".
- Audio cho phiên hotline (C.1): 20 phiên hotline ca khó J051–J062 chuyển `audio_required` (tổng 80 phiên; `journey_drafts.py` tự đặt cho hotline). `core/speech/` là bước chuẩn hóa trước TTS dùng chung cho dataset và voice agent: đọc số theo miền (Bắc nghìn/linh, Nam ngàn/lẻ), SĐT từng số, mã đơn kiểu BTC ("ô đê" + số), tiền "4tr8"/"500k"/"9 triệu", ngày giờ ("19:30", "7h", "10 giờ"), đơn vị, bảng cách đọc tên sản phẩm `lexicon.json` theo `asr/ground_truth.json`. `simulator/audio/spoken.py` thêm `spoken_text` cho từng lượt: code chuẩn hóa số trước, LLM chỉ chuyển văn viết sang văn nói theo miền của giọng đọc, `check_turn` loại bản sai (còn chữ số, mất cụm số/tên, sai từ miền, mất từ nội dung, thêm người xưng hô...), viết lại 1 lần rồi dùng bản chuẩn hóa bằng code; lỗi ghi `data/asr_team/spoken_errors.jsonl`. Lượt agent bị lọt JSON tool_call (S094-T010) không đọc. `simulator/audio/synth.py` (chạy bằng venv zero-tts) ghép từng lượt thành WAV 48 kHz mỗi phiên, `data/asr_team/manifest.jsonl` ghi giọng và mốc thời gian từng lượt; WAV không đưa vào git. `simulator/audio/ground_truth.py` tạo bộ test ASR của team `data/asr_team/` cùng layout `asr/` của BTC: `ground_truth.json` (turns, full_text, entities lấy bằng code: price_vnd, phone, order_id, room_area_m2, date, time, payment, sku) và `audio/<id>.segments.json`; dừng khi `spoken_text` đã cũ so với `text`; tự kiểm bằng `wer_cer` của BTC ra WER 0%, entity 100%. Tài liệu: `docs/architecture/voice/audio.md`, kế hoạch D.1–D.11 trong `docs/plan-tracking/m1/c1-du-lieu-tieng-viet.md`. LLM lấy `OPENAI_MODEL` trong `.env` (gpt-6-luna, không gửi temperature) với `--provider openai`. Thử 3 phiên S011/S004/S146: prompt sửa 2 lần (giữ "hông"/"mắc" của câu gốc; "ạ" là từ lễ phép cả hai miền, không bỏ). Chạy đủ 43 phiên Bắc + Nam bằng gpt-6-luna: 62,3 phút audio, 488 lượt (0 fallback, 3 lượt agent rỗng bỏ qua), 480 entity theo lượt.
- Gói cập nhật BTC 11/2026 chép vào `BTC-Data-Vong1-TEAMS/` (`eval/mock_tools.py`, `eval/reference_eval.py`, `schemas/tools.schema.json`, không sửa): `pricing.quote_order(lines)` và `order.create(lines=...)` cho đơn nhiều máy lọc không khí (AIR-2ND-50 một máy/đơn), script chấm nhận `order_id` từ `tool_calls[].result` của cuộc trước, bỏ `order.create` lỗi khỏi tổng tiền, so ngày giờ theo phút, `promo_code` tùy chọn, `must_say_any` / `forbidden_claims` so nguyên từ. Harness theo đó: `mcp-catalog` + `core/loop/tools.py` thêm `pricing__quote_order`, `order__create(lines)`; prompt dặn dùng cho đơn ≥ 2 máy lọc không khí; `CallAgent.respond_stream` nhận lượt khách rỗng (lượt chốt đơn của BTC, thay bằng `CLOSING_CUE`); runner thêm lượt chốt sau lượt khách cuối (`run_eval.py --no-closing-turn` để tắt, trace ghi `_closing_turn`).
- Review ngữ nghĩa 30 kịch bản test v1 (2026-11-10, `docs/plan-tracking/m1/c4-danh-gia.md` mục "Review nhãn"): `seed_history` chuyển vào `call_1` đúng `scenario_format.md` (runner đọc cả gốc kịch bản cho file cũ); `callback_at` chỉ khi khách nêu giờ và không từ chối hẹn; `objection` không bắt nhầm "mẫu cao hơn"; nhãn tay mới trong `overrides.json`: J034 call_3 khách xưng "Cô Loan" khi gọi hotline chung SĐT, J059 call_2 thêm lượt xác nhận đổi + bắt `order.update` đúng đơn cuộc 1, J056 call_2 `order_id` trong `args_match`, J052 call_2 chốt đơn, J047 call_3 outcome khac, `forbidden_claims` nói xấu đối thủ (PB-02/PB-04) ở 5 cuộc có giá đối thủ. test_v1: 381 lượt khách, 27 kịch bản có `success_if`.
- Nhập feedback M1 tường minh từ report evaluator và outcome episode qua `python -m core.c5.feedback`; output giả danh dùng HMAC, chỉ chứa metadata whitelist và ghi atomically không ghi đè. Mapping/report là input nhạy cảm; ví dụ report có thể bị cắt ngắn.
- Bổ sung bằng chứng khách nhắc lại do nguồn ngoài xác nhận cho importer; không suy diễn từ câu agent hỏi lại.
- Thêm workflow duyệt knowledge gap thủ công, xuất tài liệu team và regression case truy hồi; ingest đưa tài liệu đã duyệt vào corpus RAG.
- `run_eval.py` viết lại trên `CallAgent` (C.4): `python run_eval.py --scenarios <dir> --config full|baseline_no_memory --out trace.jsonl` đúng lệnh BTC chấm chéo. Runner `eval/runners/run_scenarios.py`: ngày gọi từ `call_date` / `days_later`, định danh theo `channel` / `channel_identity`, nhận `customer_turns_asr` + `input_mode`, `seed_history` nạp vào long-term memory trước call_1 (dạng session CRM + `facts` / `products` / `blocker`, cấu hình `full`), mỗi kịch bản một schema Postgres riêng và mock tool sạch, kịch bản lỗi không làm hỏng cả lần chạy. `eval/runners/trace.py`: dựng dòng trace từ checkpoint + `turn_notes` (+ `CallAgent.stream_stats` khi harness đo TTFT), `memory_writes` gắn đúng lượt với `source` dạng `call_1#turn3`, tên tool `order.create`, validate bằng `trace_log.schema.json` trước khi ghi. `eval/runners/score.py`: gọi `reference_eval.py` của BTC rồi in bảng A.6 markdown kèm ngưỡng M1, số đo thêm (TTFT bỏ 3 lượt warm-up, TTFT lượt có / không tool, câu có nội dung sau tool, fallback, lượt dài) và danh sách ca sai làm đầu vào phân tích lỗi. `run_samples.py` thành vỏ mỏng trên runner. Test: `tests/test_run_eval.py` (fake model, không cần API), `core/memory/tests/test_seed_history.py` (Postgres).

- Bộ test gán nhãn v1 (C.4): `eval/testsets/build_from_dev.py` chuyển 62 journey trong `data/dev` sang format kịch bản BTC (Phụ lục B) kèm nhãn — `facts_established`, `must_not_ask`, `must_carry_over`, `success_if`, `ground_truth_facts`, `memory_expectation`, `seed_history` — lấy từ lời khách và tool dev agent đã gọi, sự thật ngày gọi tính bằng `mock_tools.py` của BTC, hồ sơ CRM; mỗi nhãn ghi bằng chứng ở `_evidence`. Chia `test_v1/` (30, gồm 12 ca khó J051–J062, đóng băng) và `dev/` (32) theo tiêu chí trong `split.json`; nhãn tay cho ca khó ở `overrides.json` (có `_why`). `--check` so bản trên đĩa với bản build; `_manifest.json` giữ hash từng kịch bản. Trang duyệt nhãn `python -m eval.testsets.review` (cổng 8766, `review_state.json`, duyệt mất hiệu lực khi nhãn đổi). Test `tests/test_testsets.py` (quy tắc nhãn, chia 30/32, `reference_eval.py` đọc được bộ). Xoá hai thư mục giữ chỗ `eval/testsets/hard/`, `multi_session/`. Vòng 0 trên test v1 (`eval/runs/2026-11-09-test-v1/`, 380 lượt / cấu hình): RQR 30,6 → 8,0 %, CCR 1,6 → 68,8 %, TSR 74,1 → 92,6 % (ca khó 83,3 %), HR giá & KM 8,2 % (toàn bộ do giá đúng của sản phẩm khác trong cuộc), 2 ca chuyển máy thừa, TTFT p95 3,85 s; 12 ca sai phân tích trong `docs/plan-tracking/m1/c4-danh-gia.md`.

### Fixed
- `run_scenarios.py`: `seed_history` nhận diện khách bằng định danh kênh của cuộc 1 (Zalo / Facebook id) thay vì chỉ SĐT, nên khách chung SĐT (C034 / C035) vẫn được nạp lịch sử.
- `TypedDict` lấy từ `typing_extensions` (`core/identity/model.py`, `core/loop/knowledge.py`): pydantic 2.14 từ chối `typing.TypedDict` trên Python 3.11, dù `pyproject.toml` khai `>=3.11`.

### Removed
- Xoá `AgentHarness/` (MVP cũ, không còn dùng) và entry `harness-api` trong `pyproject.toml`.

### Changed
- README viết lại: bảng các phần trong repo kèm công dụng, cài đặt (uv, gói RAG tối thiểu, Postgres qua `docker-compose.yml`, Qdrant + index), chạy `harness-chat` theo từng ca (khách quen, có lịch sử, chung SĐT, Zalo/FB, khách mới), và lưu ý về `run_eval.py`, `scripts/install.sh`, `requirements.txt` đang lỗi.
- Đổi tên, chuyển chỗ: `core/loop/stores.py` → `core/memory/connect.py` (`Stores` → `MemoryDB`, `open_stores()` → `open_db()`). File này chỉ mở pool Postgres, tạo bảng, rồi trả checkpointer (short-term) và `LongTermMemory`; không thuộc vòng lặp agent. `LoopContext` → `CallContext` cho cùng bộ tên với `CallState` / `CallAgent`. Không đổi hành vi.
- Dọn long-term memory: bỏ bảng `chat_log` và `customer_identities` (chưa có code đọc hay ghi; log từng lượt đã nằm trong checkpoint), bỏ `LongTermMemory.client` (consolidate dùng `CallAgent(extractor=...)`), bỏ nguồn event `crm_seed` (brief đọc CRM seed trực tiếp). Sửa comment schema: `episodes` / `episode_events` được ghi lúc kết thúc cuộc. DB cũ còn hai bảng này thì không ảnh hưởng (không xoá bảng).
- Nhận diện: bỏ trạng thái lệch hồ sơ (`mismatch`) và câu hỏi `denies_owner`. Ca nhận diện BTC cho cụ thể gồm khách có / không có trong CRM, định danh kênh và 2 người chung SĐT (C034/C035, `DIEU-CHINH-DE.md` mục 11). Đề có nhắc "người khác dùng chung số" trong định nghĩa memory poisoning, nhưng ca mẫu và CRM seed không có ca SĐT một chủ mà người ngoài CRM cầm máy (bộ ẩn chưa xác minh). Khách đã biết giờ chỉ gọi decider khi câu có SĐT, bớt một lần gọi LLM mỗi lượt và lần sinh lại câu trả lời khi decider báo nhầm (decider vốn chạy song song với bản nháp nên độ trễ lượt thường gần như không đổi). Bỏ `hint` `maybe_not_owner`, nhánh `mismatch` trong prompt, test và 30 ca bench liên quan (`cases.jsonl` còn 44 ca). `docs/architecture/identity/README.md` đánh dấu các đoạn đã bỏ.
- `core/loop/llm.py`: tắt thinking mode của DeepSeek mặc định (`DEEPSEEK_THINKING=disabled`). `deepseek-v4-flash` tự bật thinking nếu không gửi tham số này. Khi bật thì API bỏ qua `temperature`, nên 0.3 của agent và 0 của decider trước đây không có tác dụng. Phần tắt thinking từng có trong harness cũ, mất khi viết lại `core/loop`. Bench identity 74 lượt: decider p50 1436 → 861 ms, p95 3878 → 1133 ms, 0 lần lỗi (trước 2); `phone_owner` giảm 94% → 88%; vẫn 0 lượt nhận nhầm hồ sơ.

### Added
- Câu chờ trước tool (C.2, TTFT): prompt dặn agent nói MỘT câu chờ ngắn (đáp nhận + "em tra hệ thống", không nhắc chi tiết sắp tra) rồi gọi tool, cả lượt ≤ 3 câu; `CallAgent.respond_stream` bỏ câu chờ thứ hai trong cùng lượt và giữ câu mở đầu ngắn không số của message sau tới khi biết message đó có gọi tool không. `CallAgent.stream_stats[session]`: `ttft_ms` (câu đầu khách nghe), `ttft_content_ms` (câu đầu sau kết quả tool), `pre_tool_sentence`. `observe.py`: "đổi mới trong 30 ngày" (hàng lỗi NSX) không còn ghi thành `return_days`. Đo 7 mẫu BTC (`eval/runs/2026-11-08…09-*`, `docs/plan-tracking/m1/c2-harness.md`): TTFT p95 4,0 → 3,2 s, lượt > 3 câu 6 → 3/39, hết claim `return_days` giả ở SAMPLE-07; vẫn chưa đạt ≤ 3 s.
- Stream câu trả lời (`CallAgent.respond_stream`, CLI in từng câu): giữ từng câu tới dấu câu + khoảng trắng, chạy luật guard trên phần đã gửi + câu mới (~1 ms) rồi mới gửi; câu vi phạm không bao giờ ra ngoài, guard của graph sinh lại / trả câu cố định trên dòng mới. Câu "đệm" trước khi gọi tool được gửi một lần, câu trả lời sau tool không lặp. Model trả lời gắn tag `reply` (sau `bind_tools`). Runner đo `ttft_ms` = câu đầu tiên tới khách; trace `agent_text` = điều khách nghe. `tests/fakes.py`: fake model stream được tool call như provider thật.
- Journey nháp có người duyệt (`data/journey_drafts.json`, 12 journey J051–J062 phủ 4 loại ca khó C.4 + ca khó bộ ẩn BTC §11): `simulator/journey_drafts.py` điền khách / persona / giá / tồn kho đúng ngày từ nguồn BTC, kiểm bằng `validate_generation_facts`, tính "sự thật nghiệp vụ ngày đó" và cảnh báo (hết hàng ngày chốt, ngày nghỉ); `promote` chỉ đưa journey đã duyệt (đúng spec đã duyệt) vào journey sheet. `eval/review/server.py` + `index.html`: trang duyệt local, mỗi quyết định ghi ngay vào `eval/review/journeys.json`, duyệt hết hiệu lực khi spec bị sửa.
- `quality_report` gate `pii` chỉ quét lời agent (như `PII_RX` của BTC): khách tự đọc CCCD / STK là hợp lệ.
- Simulator kiểm luật nghiệp vụ bằng code trong vòng sinh (`simulator/order_rules.py`); lượt sai trả lỗi cho agent tự sửa và không vào transcript. `order.create` chỉ chạy khi: đã `inventory.check` món đó (lượt trước hoặc trước đó trong cùng lượt), lượt trước đã đọc lại giá + địa chỉ, địa chỉ do khách nói hoặc có trong hồ sơ, và món đó chưa được đặt ở cuộc trước. Phiên sau báo giá cũ khi chưa tra lại `pricing.get_quote` thì bị trả lại. Đơn tạo chưa đủ tổng giỏ đã đọc lại (cho phép chênh đúng phí ship VC-02) thì agent được nhắc tạo tiếp. Agent nói đã lên đơn / đã cập nhật đơn / đã đặt lịch khi tool chưa chạy thì bị trả lại. `order.update` lặp lại thay đổi đã làm và `handoff.transfer` không có lý do (HD-04, xét cả cuộc trước) bị chặn. Khách cúp máy ngay sau khi hẹn giờ hoặc sau khi đồng ý bản đọc lại: agent được báo và chỉ gọi `schedule.callback` / `order.create`. Gate cứng mới: `order_unconfirmed` (thêm kiểm tồn kho), `stale_price`, `sku_spoken`, `claimed_before_tool`, `repeat_update`, `duplicate_order`; `reask` bắt thêm "xin lại size / màu"; `mua_no_order` không tính khách đã có đơn; tổng đọc lại lấy số lớn nhất sau chữ "tổng" trong câu. Journey nháp cho phép mỗi phiên có biến thể riêng (`variant_sku`), dùng cho J051: phiên 1 khách hỏi M đen rồi đổi sang L be. `promote` ghi journey sheet bằng LF. `data/huong-dan-agent.md` thêm luật hết hàng, lịch hẹn theo mốc khách nói, không đọc mã SKU, chưa có địa chỉ thì hẹn gọi lại, đơn > 10 triệu muốn COD. Sinh lại 36 journey cho tới khi mọi gate cứng PASS trên 146 phiên.
- Simulator kiểm giá theo từng sản phẩm (HD-01). Số tiền nói ngay sau tên một sản phẩm mà là giá niêm yết / giá đã báo của sản phẩm khác (không phải giá, báo giá, đơn hay bội số của chính sản phẩm đó) thì bị trả lại cho agent sửa một lần; tên sản phẩm lấy từ `catalog/products.json`, tên trùng nhiều sản phẩm thì bỏ, "màng lọc … AirPure Pro" tính là màng lọc. Giá phiên cũ giờ xét theo sản phẩm: số đã báo / đặt cho một sản phẩm ở cuộc trước chỉ được nói lại sau khi tra lại `pricing.get_quote` cho đúng sản phẩm đó (số không gắn sản phẩm nào giữ luật cũ). Con số "tổng …" phải bằng tổng giá cuối × số lượng (0–3) của các món đã báo giá trong cuộc, hoặc tổng các đơn đã tạo, cộng phí ship nếu có. Gate cứng mới `wrong_product_price`, `wrong_total`; `stale_price` theo sản phẩm. Lý do: bản S146 trước khi sinh lại nói "Joie Pact 6.790.000đ" (giá Combi) rồi tổng 15.160.000đ / 14.960.000đ sau khi khách đã đổi xe, mà gate `amount` không bắt được. Chạy trên 146 phiên hiện có: 0 ca, 16/16 gate cứng PASS, không cần sinh lại. `sim-batch --redo` chuyển bản cũ vào `data/dev/logs/archive/<lần chạy>/` thay vì xoá, để còn xem lại khi chẩn đoán.
- Prompt agent giả lập mô tả từng tool: dùng để làm gì và trả về những field nào (`TOOL_DOCS` trong `simulator/agent_tools.py`), thay cho danh sách chỉ có tên + tham số. Nêu rõ giá trong `catalog.search` là giá niêm yết chưa khuyến mãi, giá báo khách là `final_price_vnd` của `pricing.get_quote`. `huong-dan-agent.md` phần hết hàng: giá mẫu đề xuất lấy từ `pricing.get_quote`. Không thêm luật chặn bằng code. Sinh lại J005, J030, J036 (7 phiên, các phiên agent đọc giá niêm yết từ `catalog.search` mà không tra giá): agent giờ tự gọi `pricing.get_quote` trước khi báo giá; 0 lượt nói giá chưa tra trên 146 phiên, 16/16 gate cứng PASS.
- `eval/runners/run_samples.py` (prototype runner C.4): chạy kịch bản BTC qua harness thật + MCP stdio cho hai cấu hình, xuất trace đúng `trace_log.schema.json`, chấm bằng `reference_eval.py`. Kết quả 7 kịch bản mẫu 2026-11-07 ở `eval/runs/2026-11-07-public-sample/` và `docs/plan-tracking/m1/c2-harness.md`: RQR 50 → 0 %, CCR 4,8 → 81 %, TSR 42,9 → 85,7 %, HR giá & KM 16,7 → 8,3 %, guardrail 0; TTFT p95 4,5 s (chưa stream). Extractor ép kiểu claim theo truth BTC (`delivery_days` số ngày, `policy_version` YYYY-MM); baseline không còn bind `memory__search`.
- MCP (C.3): `mcp_servers/catalog` (9 tool BTC + `reset_state`, bọc `eval/mock_tools.py` không sửa) và `mcp_servers/memory` (profile / episodes / events / timeline / search đọc; consolidate / forget ghi, có log) trên SDK chính thức `mcp` 1.30 (FastMCP, stdio). `core/mcp`: `MCPClient` (session theo tên, thread riêng, gọi async / sync), `catalog_tools()` và `MemoryProxy` giữ nguyên dáng cũ nên `build_brief` / `identify` không đổi; `core/loop/tools.py` thành lớp chính sách gọi qua client, thêm `memory__search` (đọc) cho LLM; `CallAgent(mcp=…)`, CLI tự spawn hai server. Không dùng `langchain-mcp-adapters` (ngừng bảo trì). `memory__brief`: Call Brief tính sẵn từ bộ nhớ (`core/memory/brief.py: read_memory` + `precomputed_brief`), `freshness_checked: false`; harness vẫn dùng `build_brief` đầy đủ. Mỗi server một task riêng: server chết giữa cuộc được khởi động lại một lần rồi gọi lại; `end_call` không ghi được thì xếp vào `logs/pending_consolidate.jsonl`, `python -m core.memory.sweep --pending` ghi lại. Đo: stdio p95 0,87 ms / lần gọi. `docs/architecture/mcp/README.md` + sơ đồ.
- PII vault (`core/loop/pii.py`, C.1 mục A): SĐT trong câu khách thành `[PHONE_n]` trước khi vào checkpoint và prompt; số thật chỉ nằm ở `CallState.pii`. Tool nhận SĐT từ harness (`state.customer.phone` hoặc `phone_ref="[PHONE_n]"`), không còn tham số `customer_phone` trong schema LLM thấy; `order__status` tra theo khách đang nói bằng `by_phone`; kết quả tool che SĐT bằng token. `handoff__transfer` tự điền `customer_phone`, `customer_id`. Nhận diện (`identify_turn`) đọc SĐT từ vault, decider vẫn thấy `[PHONE_n]`. Prompt bỏ dòng SĐT khách.
- Trích xuất theo lượt (`core/loop/observe.py`, C.1 mục B): sau mỗi câu trả lời, `CallAgent.respond` chạy nền một bước observe → `CallState.turn_notes["<turn>"]` = `{intent, questions[{slot,type,text}], claims[{field,value,text}], facts, facts_used}` theo tên slot / field của BTC. Claim giá / KM / tồn kho / ngày về hàng / chính sách lấy bằng luật từ kết quả tool và regex; phần còn lại một lần gọi LLM (`observer`, tuỳ chọn; không có thì chỉ luật). Lượt sau và `end_call` đợi observe xong.
- Địa chỉ khách nói được chuyển vào vault (`[ADDRESS_n]`) sau bước observe: message trong checkpoint, turn notes và memory_writes mang token; tool (`pricing__get_quote`, `order__create`) nhận địa chỉ thật qua vault; `profile_facts.address` lưu chuỗi thật (kho nội bộ).
- Consolidate v2 (`core/memory/consolidate.py`): trả `ConsolidateResult` với `writes` (`memory_writes` của BTC: `key`, `value`, `op set|supersede|delete`, `source "<session>#turn<n>"`, `customer_id`), `events`, `outcome`, `summary_ok`. Fact lấy từ turn notes theo thứ tự lượt (khách đổi ý trong cuộc → `set` rồi `supersede`); outcome do tool quyết trước (handoff → chuyen_may, order → chot_don, callback → hen_goi_lai); blocker trùng với blocker đang mở không ghi lại; `ProfileStore.write` trả `(id, op, previous)`. `core/memory/sweep.py` đóng các episode `summary IS NULL` từ checkpoint. `CallAgent.end_call` trả `ConsolidateResult`; CLI in outcome và số write.
- Tên slot profile theo BTC (`core/memory/config.py`): `size`, `color`, `payment` thay `child_size`, `preferred_color`, `payment_method`; thêm `decision_maker`; `EPISODE_SLOTS` cho các slot theo cuộc.
- `simulator/quality_report.py` (C.1 mục C): một lệnh in bảng gate chất lượng dataset (outcome theo enum BTC, chốt-không-đơn, PB-03, chuyển máy thừa, số tiền không nguồn, PII, hỏi lại slot phiên trước, timeout, lệch kế hoạch), danh sách journey cần sinh lại, phân bố; `--md` sinh `docs/data-simulator/dataset-report.md` (mô tả dataset nộp kèm). `sim-batch --journeys … --redo` xoá output cũ của journey rồi sinh lại. Agent sim thêm ba luật cứng (chỉ gọi `order.create` khi khách đồng ý bản đọc lại, luôn `schedule.callback` khi khách xin để sau, chỉ chuyển máy khi có lý do) trong `prompt_builder.py` và `data/huong-dan-agent.md`.
- Dataset `data/dev` sinh lại 26 journey (2 vòng) sau khi sửa luật agent sim; `quality_report` PASS 8/8 gate cứng. Gate không tính là lỗi khi khách từ chối gọi lại, tự gọi hotline, đổi hàng qua `order.update`, hết hàng, hoặc tổng giỏ 3 món; `plan_mismatch` chỉ để tham khảo. Vòng lặp sim cho agent một lượt đặt lịch sau khi khách cúp máy (PB-03).
- `docs/plan-tracking/m1/`: tình trạng và kế hoạch đạt M1 theo từng mục C của đề (checklist yêu cầu ↔ đã làm, bằng chứng trong code, next action). Plan chi tiết cho C.1 (PII, trích xuất theo lượt + consolidate v2, chất lượng transcript) và C.3 (MCP `mcp-memory` + `mcp-catalog`, không A2A); C.2, C.4, C.5, C.6 ghi tình trạng và việc còn lại.
- Guardrail và fallback trong graph (`docs/architecture/pipeline/harness-graph.md`). Luồng mới: `START → perceive → [retrieve] → turn → (tools ⇄ agent) → guard → END`.
  - Node `perceive`: che CCCD / số tài khoản (dãy 9–14 chữ số, kể cả viết cách nhau) trong câu khách trước khi LLM thấy (`guard.mask_input`, giữ 4 số cuối). SĐT `0…` 10 số và `84…` giữ nguyên để nhận diện.
  - Node `guard` kiểm câu trả lời cuối bằng luật (`core/loop/guard.py`, không gọi LLM):
    - số tiền không có trong kết quả tool, Call Brief, tài liệu đã đưa vào prompt hay câu khách;
    - nhận là người thật (PB-07);
    - lộ nội bộ: nhà cung cấp, giá nhập / giá sàn / biên lợi nhuận kèm số.

    Gặp lỗi thì xoá câu sai và cho `agent` sinh lại một lần với `guard_note`; vẫn sai thì trả câu cố định. Số dài còn sót trong câu trả lời bị che tại chỗ.
  - Fallback:
    - LLM trả rỗng được retry như lỗi provider; lỗi hết 3 lần thì trả câu xin lỗi cố định, từ lần thứ hai trong cuộc thì đề nghị chuyển nhân viên;
    - `MAX_STEPS` = 40 bước mỗi lượt (mặc định của LangGraph là 10007, agent gọi tool lặp sẽ không dừng);
    - `CallAgent.respond` bắt lượt bị crash, xoá message dở dang của lượt đó và lưu câu xin lỗi.
  - `SYSTEM_PROMPT`: agent là trợ lý ảo (AI), không nhận là nhân viên. Thêm các luật PB-07, PB-02/04, PB-08, KM-02/06, xử lý tool lỗi và câu khách không rõ.
  - `docs_block` viết lại chunk `KM-06`, bỏ tỷ lệ giá sàn (`knowledge.RESTRICTED`).
  - State thêm `guard_note`, `guard_attempts`.
- Short-term memory (prompt của một cuộc gọi):
  - Khối "Cuộc gọi" ghi ngày hôm nay kèm thứ (`call_block`), để agent quy đổi "chiều mai", "thứ 7 này" khi hẹn gọi lại hoặc báo ngày giao.
  - Lịch sử dài hơn `MEMORY_HISTORY_TURNS` (16) lượt khách thì chỉ giữ 16 lượt gần nhất ở dạng message (`nodes.window`). Các lượt cũ hơn thành dòng `KH:` / `AG:` trong system prompt, bỏ JSON kết quả tool. Cắt ở đầu lượt khách nên không bao giờ tách tool call khỏi kết quả của nó. State trong checkpoint giữ nguyên.
- Long-term memory:
  - Xoá dữ liệu theo QT-06. Tool riêng `privacy__delete_data` chỉ gọi sau khi khách xác nhận. `end_call` thấy tool này thì gọi `LongTermMemory.forget`: xoá profile và episode, không ghi cuộc này, lưu ngày yêu cầu vào bảng mới `forgotten`. Brief sau đó không nạp lại session và đơn trong CRM seed, tức khách được coi là khách mới.
  - Brief cảnh báo khi cuộc gần nhất cũ hơn TTL địa chỉ (180 ngày): địa chỉ, nhu cầu trong tóm tắt có thể đã cũ. Brief cũng báo khi sản phẩm khách đã mua đã ngừng bán (`successor_sku`), để agent báo giá mẫu mới kèm SĐT và xét KM thu cũ đổi mới. Ví dụ C031: phiên 2026-02-17, đơn `SKU-AP-X-2024`.
- Call Brief cho khách quay lại (`core/memory/brief.py`, `schemas/call_brief.schema.json`). `start_call` dựng brief khi khách `known`. Nguồn: episode, event, profile của các cuộc trước, cộng session và đơn có sẵn trong CRM seed. Lúc bắt máy chạy kiểm tra tính mới bằng tool BTC theo `on`: KM cũ còn áp dụng không, giá hôm nay, tồn kho, trạng thái đơn → `stale_warnings`. Brief cũng có `must_not_ask`, câu mở đầu theo template, `latency_ms`. Brief nằm ở `state.brief`; prompt agent có khối "Khách quay lại", chỉ hiện khi người nói vẫn là đúng khách đó (`known`, cùng `customer_id`).
- Consolidate ở `end_call` (`core/memory/consolidate.py`): event từ kết quả tool (`product_advised`, `price_quoted`, `order_created`, `order_updated`, `callback_scheduled`, `handoff`, không dùng LLM) và một lần gọi LLM trên transcript đã che số → profile fact (chỉ key trong whitelist; ngân sách nói ước lượng ghi `~5000000`), sản phẩm khách còn cân nhắc (xếp hạng, kèm lý do; brief đưa lên đầu và bỏ mẫu chỉ được nhắc qua), blocker, câu hỏi còn mở, blocker đã giải quyết, summary, outcome. Chỉ ghi cho khách `known` (SĐT dùng chung chưa xác nhận, khách mới không ghi), mỗi session một lần; LLM lỗi thì vẫn giữ event tool, `summary` để trống. `CallAgent(extractor=...)`, `start_call(channel=...)`, `EpisodeStore.get`.
- Call Brief giữa cuộc: khi khách vừa thành `known` (xác nhận tên trên SĐT dùng chung, hoặc tự đọc SĐT trong chat), node `turn` dựng brief trước khi agent trả lời lại (`make_turn(..., brief_tools)`, `build_graph(brief_tools=...)`). Brief tìm phiên cũ trong CRM seed theo `customer_id`, kể cả khi SĐT dùng chung (C034 cô Loan).
- `order__create` chỉ nhận SKU đã báo giá trong cuộc (`pricing__get_quote`, biến thể của sản phẩm đã báo giá cũng được) hoặc có trong Call Brief; không thì trả `sku_not_quoted`.
- `SYSTEM_PROMPT` thêm luật chốt đơn: khách có ý mua thì đọc lại đơn dự kiến; khách bảo lên đơn và đã rõ sản phẩm thì gọi `order__create` ngay; thiếu địa chỉ vẫn tạo rồi xin sau; tạo xong báo mã đơn, tổng tiền, thanh toán, ngày giao. Khối "Khách quay lại" dặn dùng luôn thông tin còn hạn khi chốt đơn.
- `docs/architecture/rag/README.md`: tài liệu RAG cho team, kể theo một câu hỏi thật của khách (`SAMPLE-07`). Gồm: ba cái bẫy trong corpus; 4 cách tìm Thy đã thử và vì sao chọn Sparse + ColBERT (BM25 lọc đủ 59/59, ColBERT xếp lại 49 → 53/59); node `retrieve` trong graph; cách ghép docs vào prompt; các câu team hay hỏi; số đo lại qua `QdrantRetriever` (Recall@3 53/59, median 122 ms); muốn sửa thì vào đâu; các điểm còn mở. Ba sơ đồ sinh bằng `docs/architecture/rag/diagrams.py`. Helper vẽ SVG tách ra `docs/architecture/overview/svgkit.py`, dùng chung với sơ đồ identity; sơ đồ identity sinh lại giống hệt từng byte.
- `core/loop/knowledge.py`: RAG chính sách cho prompt agent. `Retriever` (inject như `Decider`, mặc định tắt), `QdrantRetriever` bọc `core.rag_sparse_colbert` / `core.rag_hybric_colbert` (chạy trong thread, lỗi hoặc timeout → không có tài liệu, `warm_up` nạp BGE-M3 + 1 query mồi), `FakeRetriever` cho test. Node `retrieve` riêng trong graph (`START → retrieve → turn`, chỉ thêm khi có `retriever`) ghi `state.docs`; lượt ngắn (dưới 4 từ) không tìm và giữ tài liệu lượt trước, để agent không tự rút lại câu trả lời đúng ở lượt "ừ"; `turn` và `agent` dùng tài liệu đó. Chunk `NOI-BO` không đưa nội dung vào prompt, chỉ dặn từ chối; chunk `HET-HIEU-LUC` gắn nhãn bản cũ. CLI: `--rag` mặc định `sparse_colbert` (chốt theo eval + chạy kịch bản), `hybrid_colbert`, `none`; không nạp được RAG thì CLI báo rõ và chạy không có tài liệu.
- `core/identity/decide.py`: `Decider`, `LLMDecider` (DeepSeek, JSON, timeout 2.5s, lỗi → không đổi gì), `FakeDecider` cho test. `python -m core.identity.bench`: benchmark 74 lượt có nhãn, báo cáo ở `docs/architecture/identity/bench/`; `--replay` tính lại báo cáo từ đáp án đã lưu, gồm số lượt kết thúc ở hồ sơ sai sau `apply_answers`.
- `core/identity/`: nhận diện khách (docs/architecture/identity/README.md). `start_call` tra CRM theo SĐT / Zalo ID / FB ID → `state.customer` (known / ambiguous / unknown, khách mới có ID tạm `N-…`). Node `identify` chạy trước `agent` mỗi lượt: bắt SĐT khách tự nhắn, phân biệt SĐT người nhận hàng (`slots.delivery_phone`), xác nhận tên khi SĐT dùng chung, phát hiện người khác dùng máy (mismatch), hỏi 2 lần không rõ thì coi như khách mới. System prompt có khối "Khách hàng" theo trạng thái. `crm__get_customer` chỉ trả tên + xưng hô khi SĐT dùng chung. CLI thêm `--zalo-id`, `--fb-id`. Chưa có: lưu liên kết đã học vào `customer_identities`, chuyển dữ liệu từ ID tạm.
- `core/loop/`: harness LangGraph tối thiểu, async, vòng `agent ↔ tools`. Chưa có normalize, PII, nhận diện khách, Call Brief, guardrail. Chạy thử bằng `python -m core.loop --on YYYY-MM-DD`.
  - `tools.py` bọc 9 tool trong `mock_tools.py` của BTC (logic giữ nguyên), khai báo kiểu và mô tả cho từng tham số theo `tools.schema.json` (enum `payment`/`action`, `HandoffBrief` theo `handoff_brief.schema.json`). `on` không cho LLM điền mà lấy từ `LoopContext.on` qua `ToolRuntime`. Exception trong hàm BTC (vd `callback_at` không phải ISO) trả `{"error": "tool_failed"}` thay vì làm sập graph.
  - Short-term memory dùng `AsyncPostgresSaver` trên `AsyncConnectionPool` (`HARNESS_POSTGRES_URI`, `HARNESS_POSTGRES_POOL_SIZE`). Long-term memory dùng SQLite của `core/memory`, truyền vào qua `LoopContext.long_term`. Trên Windows, CLI chạy `SelectorEventLoop` vì psycopg async không chạy được trên Proactor.
  - Thêm dependency `langgraph-checkpoint-postgres`, `psycopg[binary,pool]`.
- `docker-compose.yml`: `postgres:17-alpine` cho short-term memory (có healthcheck, volume), `sqlite-web` để xem `data/memory.db` ở http://localhost:8081.
- `scripts/install.sh [--no-db] [--test]`: tạo `.venv` (dùng uv nếu có), cài `-e '.[dev]'`, tạo `.env` từ `.env.example` nếu chưa có (không ghi đè, chỉ cảnh báo biến thiếu), khởi tạo SQLite, `docker compose up -d --wait`, rồi tạo bảng checkpoint Postgres.
- `core/memory/config.py`: `MemoryConfig` (`MEMORY_DB_PATH`, `MEMORY_HISTORY_TURNS`) và `FACT_TTL_DAYS`, whitelist key profile kèm TTL từng key.
- `core/memory/db.py`: một file SQLite, các bảng `customer_identities`, `chat_log` (mỗi lượt một dòng như trace BTC), `profile_facts` (giữ lịch sử qua `superseded_by`, TTL tra từ config), `episodes` (mở đầu cuộc, `summary` điền cuối cuộc) và `episode_events` (từng việc xảy ra trong cuộc, chỉ thêm không sửa); id là UUIDv7 (`new_id()`); `connect()` idempotent. Test ở `core/memory/tests/`.
- `ProfileStore` (`set` / `current` / `history` / `forget`): chỉ nhận key trong whitelist, giá trị mới supersede giá trị cũ, `current` đánh dấu `stale` theo TTL và ẩn fact ghi sau ngày gọi. `EpisodeStore` (`open` / `close` / `add_event` / `recent` / `events` / `session_events` / `open_items` / `forget`): validate channel, outcome, event type, source theo `config.py`; event đóng (`blocker_resolved`, `question_answered`) phải trỏ đúng loại event của cùng khách; tự bỏ field `_...` trong payload.
- `core/memory/db.py`: một file SQLite, 4 bảng `customer_identities`, `chat_log`, `profile_facts` (giữ lịch sử qua `superseded_by`), `episodes`; id của `chat_log` và `profile_facts` là UUIDv7 (`new_id()`, tăng dần theo thời gian); `connect()` idempotent. Test ở `core/memory/tests/`.
- CI (`.github/workflows/ci.yml`): mỗi PR và push lên `main` chạy install + import entry point, `ruff check`, gitleaks. `pr-title.yml` bắt tiêu đề PR theo conventional commits (squash merge dùng tiêu đề làm commit message). Cấu hình `[tool.ruff]` trong `pyproject.toml`, bỏ qua data của BTC trong `BTC-Data-Vong1-TEAMS/`. Chưa chạy `pytest` và `ruff format --check` trong CI.
- Khung monorepo: `apps/`, `core/` (harness, memory, rag, guardrails, tools, briefs, llm), `contracts/`, `mcp-servers/`, `eval/`, `simulator/`, `data/`, `infra/`.
- `docs/phase1/`: cấu trúc dự án, vai trò từng module, danh sách contract v0.1 draft.
- Copy schema BTC vào `contracts/schemas/`.
- `docs/architecture/decisions.md`: chọn monorepo chia theo module.
- `simulator/role_facts.py`: validate `generation_facts_json` against catalog, inventory timeline (theo `call_date`) and CRM via BTC `eval/mock_tools.py`, then split facts into `customer_facts` / `agent_facts`.
- `simulator/validate_facts.py` CLI and `tests/test_role_facts.py`.
- Multi-turn C-A loop (`generation/conversation_loop.py`), customer patience state (`simulator/customer_state.py`), agent tool runner over BTC `mock_tools` (`simulator/agent_tools.py`).
- `generation/batch_run.py`: per-journey batch generation with session memory, resumable, writes `transcripts.jsonl`, `simulator_log.jsonl`, `errors.jsonl`, `manifest.json`. Format in `docs/data-simulator/conversation_output_format.md`.
- `docs/simulator_injection.md`: cơ chế inject facts, memory, tool và state vào prompt C/A.
- `generation/preflight.py` (`sim-preflight`): kiểm tra data, provider sequence, key có/không (không in giá trị key); `--ping` gọi thử từng provider và giải thích lỗi 401/402/404/429/temperature.
- `scripts/run_pilot.sh`: preflight → 1 session → 1 journey có memory. Thêm console script `sim-batch`.
- `docs/run_simulation.md`: runbook từ setup môi trường đến pilot, checklist review và full run 120 session.

### Changed
- Node `identify` gộp vào node `turn` (`core/loop/nodes.py`): nhận diện chạy song song với bản nháp câu trả lời của agent; nếu khối "Khách hàng" trong prompt đổi sau khi nhận diện thì bỏ bản nháp và sinh lại, `customer` mới và câu trả lời ghi vào state cùng lúc. Graph: `START → turn ⇄ tools → agent …`. Kiểm tra agent đã hỏi "mình là ai" chưa bằng câu hỏi `agent_asked_who` trong cùng lần gọi Decider; chỉ khi chắc chắn chưa hỏi (≤ 0.3) mới dặn hỏi lại, lỗi/không rõ thì coi như đã hỏi. `order__status` chỉ trả đầy đủ những đơn của khách đang `known`, đơn khác chỉ còn mã đơn và trạng thái. Prompt khách `known`: xưng hô theo cách khách tự xưng nếu khác CRM.
- `core/identity/` v2 (docs/architecture/identity/README.md): node `identify` không còn so khớp chữ để hiểu câu khách. Mỗi lượt, code che tên/SĐT rồi hỏi một `Decider` bộ câu hỏi theo trạng thái (`speaker`, `denied_<ứng viên>`, `denies_owner`, `phone_owner`); `evidence.py` áp ngưỡng 3 vùng (chắc chắn → đổi trạng thái, lưng chừng → `hint` cho prompt, thấp → bỏ qua). Bỏ giới hạn hỏi 2 lần: trả lời không rõ thì giữ `ambiguous`, giữ ứng viên và ID tạm; loại dần ứng viên khi khách phủ nhận; khách quen phủ nhận → `mismatch`. `Customer` bỏ `confirm_attempts`, thêm `ruled_out`, `ask_turn`, `asked`, `hint`, `evidence`. Prompt hỏi xác nhận đúng một lần, nối ngữ cảnh. `crm__get_customer` chỉ trả dữ liệu đầy đủ cho khách đang `known` đúng người. Sửa regex SĐT dính số đứng trước ("size 41 09…").
- Đổi tên `core.memory.Memory` → `LongTermMemory`; `LoopContext.memory` / `Stores.memory` → `long_term_memory`.
- `core/loop/state.py`: `CallState` (`messages`, `on`, `identity`) là short-term state, checkpoint theo `thread_id`. `on` chuyển từ `LoopContext` sang state: tool đọc `runtime.state["on"]`; `LoopContext` chỉ còn `long_term_memory`.
- `app.py`: `CallAgent` viết lại thành async, dựng từ `Stores` + `build_graph`. `start_call` ghi `on`/`identity` vào state, `respond` chạy graph, `end_call` để TODO consolidate. Bỏ `CallState` giữ history trong RAM. `memory_enabled=False` = baseline_no_memory. Call Brief và consolidate vẫn là TODO.
- Chat terminal chuyển từ `python -m core.loop` sang `gateway/cli.py` (`python -m gateway.cli`, `harness-chat`), gọi qua `CallAgent`; thêm `--phone`. Bỏ `core/loop/__main__.py`. Chạy lại `pip install -e .` để cập nhật lệnh `harness-chat`.
- Comment và docstring trong code (`core/loop`, `core/memory`, `config`, `gateway`, `app.py`, scripts, `.env.example`, `docker-compose.yml`, `pyproject.toml`) chuyển sang tiếng Anh. Prompt và mô tả tool gửi cho LLM giữ tiếng Việt.
- Tách `core/loop` theo vai trò: `graph.py` chỉ nối node, `nodes.py` (`make_agent`), `prompts.py` (`SYSTEM_PROMPT`), `llm.py` (`build_model`), `context.py` (`LoopContext`), `stores.py` (`open_stores`, thay `memory.py`). Không đổi hành vi. Import đổi: `core.loop.memory` → `core.loop.context` / `core.loop.stores`.
- Long-term memory (`core/memory`) chuyển từ SQLite sang Postgres, dùng chung DB và connection pool với short-term (LangGraph checkpointer). `ProfileStore` / `EpisodeStore` / `Memory` nhận `AsyncConnectionPool` và đổi sang async (`await store.set(...)`); hàm và giá trị trả về giữ như cũ (ngày vẫn là chuỗi `YYYY-MM-DD`). Schema dùng `DATE`, `JSONB`, `BOOLEAN`; `episodes.seq` thay cho `rowid` để sắp các cuộc cùng ngày. `ProfileStore.set` khoá theo (khách, key) bằng `pg_advisory_xact_lock`, nên 2 phiên ghi cùng lúc vẫn chỉ có một giá trị hiện hành. `db.connect()` thay bằng `open_pool()` + `init_schema()`; `MemoryConfig.db_path` / `MEMORY_DB_PATH` thay bằng `postgres_uri` / `pool_size` (`HARNESS_POSTGRES_URI`, `HARNESS_POSTGRES_POOL_SIZE`). Test memory chạy trên Postgres thật, mỗi test một schema riêng, skip khi chưa có DB.
- `core/loop`: `open_stores()` mở một pool cho cả hai tầng, trả checkpointer + `Memory` (thay `short_term_checkpointer()` + `long_term_store()`). `LoopContext.memory` là `None` ở cấu hình baseline_no_memory.
- Setup DB: bỏ service `sqlite-web` khỏi `docker-compose.yml` và `MEMORY_DB_PATH` / `SQLITE_WEB_PORT` khỏi `.env.example`. `scripts/install.sh` còn 4 bước: bỏ bước tạo file SQLite, bước cuối tạo bảng checkpoint + long-term qua `open_stores()`.
- Chuyển package `simulator/` ở root vào `BTC-Data-Vong1-TEAMS/simulator/` (cạnh `personas.json` và spec của BTC). Import vẫn là `simulator.*`, các lệnh `sim-*` giữ nguyên; `pyproject.toml` tìm package ở cả `.` và `BTC-Data-Vong1-TEAMS`. Test chuyển theo, `testpaths` và ruff cập nhật (vẫn lint `BTC-Data-Vong1-TEAMS/simulator/`, bỏ qua phần còn lại của BTC). Sau khi pull: xóa thư mục `simulator/` còn sót ở root (git để lại `__pycache__/`, nó che package mới và làm `pytest` lỗi `No module named simulator.generation...`), rồi chạy lại `pip install -e .`.
- Thay `apps/api/` bằng `gateway/` ở root. Thêm `app.py` (class `CallAgent`): chỗ duy nhất lắp config → db → memory → tools → llm, gateway chỉ gọi `start_call` / `respond` / `end_call`. `memory_enabled=False` dùng cho config `baseline_no_memory`. Phần memory/tools/loop còn để TODO.
- Chuyển `simulator/config/` (`env.py`, `llm_config.py`) ra package `config/` ở root để `simulator` và `core/*` dùng chung; import đổi từ `simulator.config.*` thành `config.*`. Module nào cần config riêng thì tự viết và override. Cần chạy lại `pip install -e .`.
- Đổi package `telesale_sim` (ở `src/`) thành package `simulator` ở thư mục `simulator/`: bỏ tầng `src/telesale_sim/simulator/`, các module (context_loader, prompt_builder, actors…) nằm thẳng trong `simulator/`; import đổi thành `simulator.*`. Test chuyển vào `simulator/tests/` (`pytest` tự tìm qua `testpaths`). Cần chạy lại `pip install -e .`.
- Gộp `provider_rotation.py` vào `generation/batch_run.py` và `source_facts.py` (`load_mock_tools`) vào `simulator/context_loader.py`.
- Bỏ field không dùng: `ConversationTurn.spoken_text`, `SimulationContext.journey_sessions` / `customer` / `source_facts`, tham số `persona` của `build_role_facts`, tham số `sessions` của `build_simulation_context`.

### Removed
- Gộp tài liệu simulator thành 2 file trong `docs/data-simulator/`: `run_120_conversations.md` (đầu vào, setup, chạy, output, review) và `injection.md` (mỗi phía nhận gì). Xóa `docs/run_simulation.md`, `docs/simulator_injection.md`, `docs/generation_simulator_scaffold.md`, `docs/data-simulator/conversation_output_format.md`, `docs/data-simulator/120_conversation_simulation_plan.md`.
- Gemini provider (`gemini_provider.py`, config `GEMINI_*`, dependency `google-genai`).
- `scripts/.gitkeep`, `simulator/.gitkeep`.

### Fixed
- Nhận diện: Decider lỗi ở lượt khách **đã biết** không còn để agent phục vụ tiếp như chủ hồ sơ mà không dè dặt. Lượt đó gắn `hint` `maybe_not_owner` (`reason: decider_failed`), agent chưa nêu thông tin cá nhân; lượt sau Decider trả lời được thì `hint` tự mất. Trước đây lỗi = `unclear` = không làm gì, nên câu "không phải đâu em, anh là chồng chị ấy" rơi đúng lượt timeout thì người lạ vẫn được coi là chị Hoa.
- `LLMDecider`: timeout 2,5s → 8s (bản tạm trước Jev; benchmark 03/11 có p95 2,3s nên 2,5s cắt quá nhiều). Lỗi mạng / JSON sai gọi lại 1 lần, timeout không gọi lại. Lỗi hẳn trả `FAILED` (`answer="failed"`) thay vì `UNCLEAR` để code phân biệt "không có tín hiệu" với "không phán được". Bench `--replay` đếm cả hai.
- Agent: lời gọi model có `with_retry` (tối đa 3 lần, `AGENT_ATTEMPTS` trong `core/loop/graph.py`). DeepSeek có lúc trả 5xx hoặc response rỗng (`ValueError: Unexpected response type`), trước đây làm sập cả lượt và thoát CLI.
- `crm__get_customer` và `order__status` chỉ trả dữ liệu đầy đủ khi khách `known` **và** `verified`. Trước đây chỉ xét `status`, nên khách tự nhắn SĐT (`verified=False`) vẫn lấy được đơn hàng và tóm tắt phiên cũ (có địa chỉ) qua tool, dù prompt dặn không nêu.
- Nhận diện: tên của mọi người từng được xét trong cuộc gọi (kể cả đã bị loại, ứng viên còn lại khi đã chốt người khác, chủ hồ sơ khi người lạ đang nói) đều được che trước khi gửi Decider; trước đây tên người đã loại bị gửi nguyên văn. `ruled_out` lưu `Candidate` thay vì mã; chữ cái `[A]`/`[B]` gán theo `customer_id` nên không đổi giữa chừng. Mỗi SĐT trong câu có câu hỏi riêng (`phone_owner`, `phone_owner_2`, tối đa 3). Khách đọc lại đúng số đang dùng thì không tra CRM lại, không ghi `evidence`.
- `resolve` tra mọi định danh gateway đưa vào rồi mới so sánh. Các định danh chỉ tới những người khác nhau (ví dụ Zalo của C001, SĐT của C034/C035) → `ambiguous` trên tất cả ứng viên, ghi `identity_conflict` vào `evidence`, prompt hỏi xác nhận không dùng câu "số dùng chung". Trước đây chọn luôn định danh kênh với `verified=True`. `source` ghi loại định danh (`phone` / `zalo_id` / `fb_id`) thay cho `caller_id` / `channel_id`; khách mới không còn ghi `none` khi đến từ Zalo/FB.
- `start_call` trên session đã có `customer` (CLI chạy lại với cùng `--session-id`) giữ nguyên trạng thái nhận diện. Trước đây trạng thái bị ghi đè: tạo ID tạm mới, `asked` bật ngay lượt đầu nên agent không hỏi khách là ai.
- `pyproject.toml` có 2 key `testpaths` sau khi merge #5 (TOML không hợp lệ, `pip install -e .` lỗi, CI trên `main` fail ở bước Install). Giữ một key.

### Changed (prompt)
- C nói đúng vai người mua: không "ạ/dạ/vâng" với nhân viên, không tự giới thiệu tên, không dùng từ của người bán ("sp"); bỏ "ạ/vâng/dạ" khỏi giọng vùng. Sau tool chốt việc C chỉ còn 1 lượt chào (trước đó chào lặp).
- `customer_goal`: phiên 1 của 5 journey cần chuyển máy không hỏi câu y tế (A chuyển máy ngay theo PB-06, lệch plan); bỏ điều kiện "phí lắp đặt" vì tài liệu BTC không có thông tin này; session `chua_mua` có câu kết "hỏi xong thì để xem thêm" (trước đó hỏi tới timeout).
- HD-01: đã nói "chưa có thông tin" mà khách hỏi lại thì không lặp nguyên câu, hẹn thời điểm cụ thể bằng `schedule.callback`.
- A như agent thật khi đang serve: prompt A bỏ `session_plan` (journey_name, beats) và `target_product`/variant (giá, thông số, tồn kho của sản phẩm khách sắp hỏi); thay CRM lấy theo `customer_id` bằng Call Brief = `crm.get_customer` tra theo định danh kênh (SĐT / fb_id / zalo_id), nên số dùng chung trả `ambiguous` và A phải tự xác nhận danh tính. `target_product` vẫn giữ trong code để soát. Bộ soát số tiền chỉ coi số trong Call Brief, memory, tài liệu và tool result là có nguồn.
- `huong-dan-agent.md` thêm HD-00 (tình huống → tool), HD-05 (nhận diện khách, Call Brief, số dùng chung), HD-06 (mua nhiều món, tổng kết giỏ), HD-07 (sau bán); sửa HD-02: địa chỉ đã có trong lịch sử thì hỏi xác nhận, không hỏi mở.
- Sửa lỗi đầu vào: `agent_facts.target_product.attributes` lấy đủ thuộc tính catalog (trước đó chỉ giữ key có trong `generation_facts_json`, mất `features`/`child_safe_lock`, nên A đoán Mini dùng HEPA H13 thay vì H11).
- Thêm `BTC-Data-Vong1-TEAMS/data/huong-dan-agent.md` (team soạn, trích nguồn BTC): HD-01 nguồn sự thật cho giá/tồn kho/thông số, HD-02 quy trình chốt đơn (đủ địa chỉ + đọc lại rồi mới `order.create`), HD-03 khách xin để sau, HD-04 khi nào chuyển máy. Nạp đầu tiên trong KB của A; các luật playbook viết cứng trong `prompt_builder.py` được bỏ, thay bằng một dòng trỏ sang KB.
- Warning `PB-09: order.create without address` khi A tạo đơn thiếu địa chỉ.
- A: khách đã xác nhận đơn thì lượt sau phải gọi `order.create` (pilot có lượt A hứa "em lên đơn ngay" 4 lần mà không gọi tool). Bộ soát số tiền coi số trong tài liệu shop là hợp lệ.
- C báo `decision` ngay khi đã quyết (không đợi `end_call`) và nói "để sau" thì chờ A đáp một lượt, để A kịp hẹn lịch theo PB-03; từ lúc có `decision`, C được nói thêm tối đa `CLOSING_CUSTOMER_TURNS` lượt rồi session kết thúc. Persona `khach_hoi_nhieu_khong_mua` hỏi khoảng 4–6 điều rồi thôi (trước đó hỏi tới timeout).
- A nhận nguyên văn tài liệu shop BTC (playbook, đổi trả 10/2026, bảo hành, vận chuyển, khuyến mãi, COD, lịch nghỉ, FAQ, spec; ~8,6K token, đặt cố định trước context để cache) và luật playbook: hẹn gọi lại phải `schedule.callback` (PB-03), câu hỏi chính sách tự trả lời không chuyển máy, chỉ handoff khi y tế/an toàn (PB-06), đọc lại đơn trước `order.create` (PB-09). Không đưa tài liệu NỘI BỘ, bản đổi trả hết hiệu lực, nội quy nhân viên.
- Nhãn outcome: `chot_don` / `chuyen_may` / `doi_size` phải có tool thành công; `hen_goi_lai` từ `schedule.callback` hoặc khách xin để sau (`decision = hen_lai`, như public sample BTC SAMPLE-01/04 có `success_if = null`). Khách xin để sau mà A không `schedule.callback` thì ghi warning PB-03.
- Mô tả tool cho A ghi rõ `basket_skus` là các SKU khác trong cùng đơn (theo docstring BTC `mock_tools`). Trước đó A truyền chính SKU đang báo giá, nên bị áp nhầm AIR-2ND-50 (giảm 50%) rồi `order.create` báo `price_mismatch`.
- Thêm cột `customer_goal` vào `data/customer_journey_final.csv` cho cả 120 session: hoàn cảnh, thông tin riêng của khách (diện tích phòng, số người, địa chỉ giao giả, cách trả tiền) và ý định hôm nay viết bằng lời, không dùng nhãn outcome. Prompt C điền `{goal}` của persona BTC bằng cột này; A không thấy cột này.
- Customer simulator không còn biết trước đích đến: prompt C bỏ `expected_outcome`, `customer_state`, `session_count`, con số patience và beat của agent/kết cục (chỉ giữ beat của khách, viết lại ngôi thứ nhất qua `CUSTOMER_BEATS`). `session_outcome` chỉ còn dùng ở code để đối chiếu sau session. Có test quét cả 120 session để chặn rò rỉ.
- C nhập vai người thật: thêm `BTC-Data-Vong1-TEAMS/data/persona_profiles.json` (tính cách, cách nói, câu mẫu theo persona, giọng theo vùng; câu mẫu ghi rõ nguồn public_sample hay team soạn), nạp kèm prompt persona gốc của BTC. Facts và lịch sử CRM viết thành câu thay cho JSON, patience đổi thành `tam_trang` bằng lời.
- C báo `decision` (mua / hen_lai / xem_them / khong_mua) thay cho nhãn outcome. `chot_don` chỉ tính khi có `order.create` thành công; khách nói mua mà không có đơn thì ghi warning.
- Agent prompt thêm luật giọng nói: câu ngắn, không gạch đầu dòng, mỗi lượt hỏi tối đa 1 câu. Agent xưng "em", gọi khách theo honorific CRM; chưa chắc người nói (số dùng chung) thì gọi "anh/chị"/"mình".
- Câu mẫu và ràng buộc của C dùng `{xung}` thay cho "chị"/"anh" cứng; câu gắn giới tính ("ông xã", "chị là con gái") viết lại trung tính.
- Sau khi A gọi tool chốt việc thành công (order.create, handoff.transfer, schedule.callback, order.update đổi hàng), C được nói thêm tối đa `CLOSING_CUSTOMER_TURNS = 2` lượt rồi session kết thúc, tránh chào qua chào lại tới timeout.
- `batch_run` ghi thẳng vào `BTC-Data-Vong1-TEAMS/data/dev/`, chia chunk ~20 session theo journey (không cắt journey, phần dư dồn vào chunk trước): `index.json` + `S001-S020.jsonl` … `S103-S120.jsonl`. Mỗi dòng gộp transcript và `simulator_log` (field BTC); bỏ `--run-id`, `--limit`, `transcripts.jsonl`, `simulator_log.jsonl`, `manifest.json`; thêm `--chunks`, `--plan-only`.
- Mỗi session một file `data/dev/<chunk>/<session_id>.json`; `<chunk>.jsonl` chỉ còn danh sách tóm tắt (outcome, n_turns, n_warnings, đường dẫn file).
- Sinh lại toàn bộ 120 session bằng `gpt-5.4-mini` + DeepSeek, temperature 0.3 (bỏ chunk S001-S020 cũ sinh bằng `gpt-6-luna`).
- Bỏ field `providers` khỏi file session và `index.json`; provider/model từng session ghi ở `data/dev/logs/run_log.jsonl` (proof), lỗi ở `data/dev/logs/errors.jsonl`.
- Provider xoay theo thứ tự session trong journey file (`provider_for_session`) thay cho `RoleProviderRotator`, để chạy từng chunk hay cả lượt đều ra cùng provider.
- `scripts/run_pilot.sh` chỉ còn preflight + 1 session, ghi ra thư mục tạm.
- 20 session đã sinh của J001–J010 (run `v1`) chuyển sang `data/dev/S001-S020.jsonl`; xóa `outputs/`.
- Bỏ `apps/console` và `apps/worker` (chưa dùng); job nền tạm để ở `core/memory`, `core/rag`, `eval/runners/`.
- OpenAI đổi `gpt-6-luna` → `gpt-5.4-mini` để đặt được temperature (dòng GPT-6 trả 400 với mọi giá trị). Cả OpenAI và DeepSeek dùng temperature 0.3 theo khuyến nghị BTC (`simulator/customer_simulator_spec.md:3`). `logs/run_log.jsonl` ghi thêm temperature từng vai.
- `.gitignore` bỏ qua `outputs/`; README trỏ sang runbook và dùng `.venv/bin/sim-*` thay cho `PYTHONPATH=src`.
- Default providers are OpenAI (`gpt-6-luna`) + DeepSeek (`deepseek-v4-flash`, new `DeepSeekProvider`); Gemini stays optional. Temperature 0.1 for all providers.
- OpenAI adapter sends assistant turns as `output_text` (needed for the JSON retry turn).
- Rename package `src/telesale_agent` → `src/telesale_sim`: package này chỉ mô phỏng hội thoại C-A để sinh dataset; tên `telesale_agent` để dành cho agent thật được chấm.
- Simulator loads `data/customer_journey_final.csv` (configurable via `SIM_JOURNEY_FILE`) instead of `customer_journey.csv`.
- Provider temperature is optional (`OPENAI_TEMPERATURE=` empty → not sent, for reasoning models); max output tokens 2000; install docs use `pip install -e .`.
- C and A now reply in JSON (`say` + events / tool_calls); `sample_run` runs the full loop for one session.
- Customer prompt only receives customer-side facts (no price, stock, catalog specs); agent prompt no longer receives the customer persona.
