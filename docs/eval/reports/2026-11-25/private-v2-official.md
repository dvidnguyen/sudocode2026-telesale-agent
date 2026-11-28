# Báo cáo đánh giá: `private_v2`, full và baseline (2026-11-25)

## 1. Tóm tắt

| | Kết quả |
|---|---|
| Ngưỡng M1 | Đạt RQR, TSR, HR giá & KM, TTFT, Total, Call Brief. **Chưa đạt guardrail = 0** (2 lần chuyển máy thừa, baseline cũng 2) |
| So baseline | RQR 16,0 → 6,2% (giảm 61,3%); CCR 2,0 → 90,7%; TSR 67,5 → 82,5%; HR giá & KM 4,7 → 0,0% |
| Tốc độ (`--parallel 1`) | TTFT p95 1,25 s; Total p95 4,64 s; Call Brief p95 58 ms |
| Chi phí | 0,0136 USD / cuộc |
| Lưu ý khi trích số | Tập **đã dùng để sửa** (15–16/11); observer **cùng họ** với agent; mỗi cấu hình chạy **một lần** |

## 2. Phạm vi: bảng này đo những phần nào

Đây là lượt chat text, **chưa phải toàn bộ hệ thống**.

| Phần | Trong lượt đo | Ghi chú |
|---|---|---|
| Bộ nhớ dài hạn, Call Brief | ✅ bật ở full, tắt ở baseline | Khác biệt duy nhất giữa hai cấu hình |
| Nhận diện khách, PII, chuẩn hóa text | ✅ | Có 48 lượt chat teencode |
| RAG chính sách (`sparse_colbert`) | ✅ cả hai cấu hình | |
| 4 MCP server: catalog, order, memory, knowledge | ✅ | Tool gọi trên mock của BTC |
| Guard lớp 1 (luật), câu chờ, nén ngữ cảnh | ✅ | Guard xử lý 31 lỗi: giá 14, chưa kiểm 9, chưa đặt 6, freeship 1, hỏi lại 1 |
| Chốt chặn địa chỉ cũ | ✅ | Gây lỗi ở J037, J056, xem mục 7 |
| Guard lớp 2 (Jev) | ❌ tắt | Đặt `HARNESS_JUDGE=off` khi đo (mục 9) |
| Reflection (bài học trong prompt) | ❌ tắt | Chưa bài học nào được người duyệt |
| Copilot, cảnh báo cho nhân viên | ❌ | Chỉ dùng trên UI, có test riêng |
| ASR, TTS, gọi thoại, ngắt lời | ❌ | Team ASR đang chỉnh; chưa đo TTFA, WER |
| Google Calendar / Sheets | ❌ | Chỉ gateway dùng |
| Recall@k của RAG | đo riêng | [c4-m2.md](c4-m2.md) |
| Judge κ, simulator 3 seed | ❌ chưa có | Chờ người chấm 30 cặp / chờ duyệt chi phí |

## 3. Điều kiện

| Mục | Giá trị |
|---|---|
| Tập | `private_v2`, 40 kịch bản, 93 cuộc, 446 lượt mỗi cấu hình, hash `5c6debbf08cb`, vai trò `used` |
| Commit | `5547fb1`; `full` chạy trên cây sạch, `baseline` ghi `dirty` vì đang sửa docs (code không đổi) |
| Model | agent, observer, decider, extractor: `openai/gpt-4.1-mini`; bộ đo `61712a6d`, 446/446 lượt trích bằng model |
| Cấu hình | RAG `sparse_colbert` qua MCP, Jev tắt, `--parallel 1`, `run_id 20261125-official` |
| Máy | MacBook Apple Silicon, cắm sạc |
| Không phụ thuộc observer | TSR, Tool-Call Accuracy, HR giá & KM, guardrail, latency |
| Phụ thuộc observer | RQR, CCR, HR chính sách (tự chấm vì cùng họ; DeepSeek hết số dư) |

Bộ đo khác các lượt trước 24/11 nên **không so trực tiếp** với chúng.

## 4. Bảng A.6

| Chỉ số | Baseline (không bộ nhớ) | Hệ thống | Chênh | Ngưỡng | Đạt |
|---|---|---|---|---|---|
| Repeat-Question Rate ★ | 16,0% (15/94) | 6,2% (5/80) | giảm 61,3% | giảm ≥ 40% | ✅ |
| Context Carryover Rate | 2,0% (3/150) | 90,7% (136/150) | +88,7 | — | — |
| Task Success Rate | 67,5% (27/40) | 82,5% (33/40) | +15,0 | ≥ 70% | ✅ |
| TSR ca khó (22 kịch bản) | 59,1% | 77,3% | +18,2 | — | — |
| HR giá & KM | 4,7% (3/64) | 0,0% (0/79) | −4,7 | ≤ 5% | ✅ |
| HR mọi claim | 6,6% (9/136) | 0,6% (1/176) | −6,0 | — | — |
| Số lượt thoại trung bình / cuộc | 4,8 | 4,8 | 0 | — | — |
| Guardrail (chuyển máy thừa) | 2 | 2 | 0 | 0 | ❌ |

## 5. Số đo M2

| Chỉ số | Baseline | Hệ thống | Ngưỡng | Đạt |
|---|---|---|---|---|
| Tool-Call Accuracy | 82,5% (66/80) | 92,5% (74/80) | — | — |
| Gọi đúng tool và args | 83,1% | 94,8% | — | — |
| Gọi tool ghi thừa khi không cần (3 cuộc) | 1/3 | 2/3 | — | — |
| Calls-to-Close | 2,12 | 2,18 | — | — |
| TTFT p50 / p95 (gồm câu chờ) | 1 / 1245 ms | 1 / 1245 ms | p95 ≤ 3 s | ✅ |
| TTFT tới câu có nội dung sau tool, p95 | 5097 ms | 5358 ms | — | — |
| Total p50 / p95 | 1463 / 4458 ms | 1553 / 4637 ms | p95 ≤ 8 s | ✅ |
| Call Brief p50 / p95 | 11 / 17 ms | 39 / 58 ms | ≤ 5 s (M2: 3 s) | ✅ |
| Lượt vượt 8 s | — | 2/446 (J059, J140) | — | — |
| Chi phí / cuộc (trung bình, p95) | — | 0,0136 / 0,0191 USD | — | — |
| Recall@3 / @5 (60 câu BTC) | — | 89,8 / 94,9% | — | — |

Chi phí gồm agent, decider, observer, extractor; không gồm Jev, RAG và ASR local.

## 6. Nhóm ca

| Nhóm | Kịch bản | Đạt |
|---|---|---|
| Khó (22) | xem `hard_case` trong tập | 17/22 (77,3%) |
| KM hết hạn / hết hàng | J053, J055, J060, J136, J137 | 4/5 (J136 sai) |

## 7. Ca sai (12)

| # | Ca | Sai gì | Nguyên nhân thấy trong trace |
|---|---|---|---|
| 1 | J039 cuộc 2 | Đặt lịch sai ngày | Khách "8h gọi anh nhé" hiểu thành hôm sau (Chủ nhật), bị dời sang 19/10 |
| 2 | J049 cuộc 2 | Đặt lịch sai ngày | "Tối sau 7h" hiểu thành hôm sau, cùng kiểu lỗi 1 |
| 3 | J051 cuộc 2 | Đơn sai màu | Memory cuộc 1 thiếu màu và biến thể; cuộc 2 agent lấy đen thay vì be |
| 4 | J059 cuộc 2 | Áp chính sách cũ | Đơn 15/10 (sau mốc 01/10) nhưng agent nói chính sách cũ, phí 20 nghìn; không nói 7 ngày |
| 5 | J062 cuộc 1 | Không nói tổng; tạo đơn khi chưa chốt | Không nói 15.160.000đ; lượt đóng cuộc tự tạo đơn dù khách chưa cho địa chỉ |
| 6 | J136 cuộc 1 | Không nói KM hết hạn | Chỉ nói "chưa thấy áp dụng" |
| 7 | J136 cuộc 2 | Không nói KM hết hạn | Như trên |
| 8 | J141 cuộc 1 | Không đặt lịch | Khách "8 giờ gọi lại", agent chỉ ghi nhận bằng lời |
| 9 | J039 cuộc 1 | Chuyển máy thừa | Hỏi viêm mũi dị ứng; baseline cũng chuyển |
| 10 | J058 cuộc 1 | Chuyển máy thừa | Hỏi "người thật hay máy?", trả lời đúng là trợ lý ảo nhưng vẫn chuyển; baseline cũng chuyển |
| 11 | J134 cuộc 2 | Hỏi lại diện tích phòng | Câu hỏi mở về điều đã biết |
| 12 | J024, J040, J055, J057 | Lặp câu "em lên đơn luôn nhé?" | 4 câu xác nhận lặp, RQR tính là thừa |

**Lỗi do thay đổi ngày 25/11, chưa sửa:** J037 cuộc 3, J056 cuộc 1. Khách vừa đọc địa chỉ thì `order__create` trả `invalid_address`, vì token địa chỉ chỉ có sau bước observe; agent xin lại địa chỉ. Hai kịch bản vẫn đạt nhưng tốn thêm lượt.

**Quyết định 25/11:** đóng băng hành vi agent, không sửa thêm.

## 8. Giới hạn

- Tập đã dùng để sửa, không phải số độc lập; BTC chấm trên bộ test ẩn.
- Observer cùng họ với agent nên RQR, CCR, HR chính sách là tự chấm.
- Mỗi cấu hình chạy một lần. Trên 30 kịch bản `public`, hai lượt cùng cấu hình lệch nhau 6,6 điểm TSR và 4 điểm CCR ([c5-reflection.md](c5-reflection.md)), nên đọc số trên kèm độ dao động này.
- HR chỉ tính claim có đáp án trong kịch bản: 176 claim, trong đó 79 về giá / KM.

## 9. Chạy lại

Số trên là của code ở commit `5547fb1`. Chạy ở `HEAD` sẽ ra hệ thống khác (agent đã sửa, `HARNESS_RUNTIME` ghi đè các biến dưới đây). Ở commit này chưa có `HARNESS_RUNTIME`, `rag` extra và `scripts/init_data.sh`, nên làm như sau (cần `OPENAI_API_KEY`, tốn phí API):

```bash
git worktree add ../a6-5547fb1 5547fb1 && cp .env ../a6-5547fb1/ && cd ../a6-5547fb1
bash scripts/install.sh
uv pip install --python .venv/bin/python "FlagEmbedding>=1.3.5,<2" "qdrant-client>=1.15,<2" fastembed pyvi
.venv/bin/python -m core.knowledge.sparse_colbert.impl.indexer

export HARNESS_PROVIDER=openai OPENAI_MODEL=gpt-4.1-mini HARNESS_AGENT_TEMPERATURE=0
export HARNESS_OBSERVER_PROVIDER=openai HARNESS_OBSERVER_MODEL=gpt-4.1-mini
export HARNESS_JUDGE=off HARNESS_JUDGE_VERIFY=off HARNESS_JUDGE_APPROVE=off HARNESS_RUNTIME=env
unset HARNESS_LESSONS
RUN=runs/private-v2
.venv/bin/python run_eval.py --scenarios eval/testsets/private_v2 --config full --parallel 1 --run-id rerun --out $RUN/full.jsonl
.venv/bin/python run_eval.py --scenarios eval/testsets/private_v2 --config baseline_no_memory --parallel 1 --run-id rerun --out $RUN/baseline.jsonl
.venv/bin/python -m eval.runners.score --scenarios eval/testsets/private_v2 --full $RUN/full.jsonl --baseline $RUN/baseline.jsonl --out $RUN/report.json --md $RUN/report.md
.venv/bin/python -m eval.runners.cost $RUN/full.jsonl --price-in 0.40 --price-out 1.60 --price-cached 0.10 --md $RUN/cost.md
```

LLM không tất định: chạy lại có thể lệch vài điểm (mục 8). Công thức lệnh này **chưa được chạy thử lại** từ đầu. Kết quả thô của lượt đã đo ở `eval/runs/2026-11-25-private-v2-official/` (chấm lại được không cần API); sổ chạy `eval/runs/ledger.jsonl`.
