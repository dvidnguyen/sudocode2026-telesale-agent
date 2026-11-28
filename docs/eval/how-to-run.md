# Cách chạy đánh giá

Cách chạy hai cấu hình (có và không bộ nhớ) trên một tập kịch bản, chấm bằng `reference_eval.py` của BTC và đọc kết quả. Quy tắc dùng tập nào để làm gì: [protocol.md](protocol.md). Kết quả từng lượt: [reports/](reports/).

## Các tập kịch bản

Vai trò ghi ở `eval/testsets/protocol.json`, khớp theo mã băm nội dung.

| Tập | Số kịch bản | Vai trò | Dùng để |
|---|---|---|---|
| `public` | 114 journey (đã gộp thêm 23 journey 2026-11-21) | sửa | Đọc từng ca, sửa agent theo đó |
| `private_v1` | 30 | đã dùng | Mốc so sánh cũ (trước là `test_v1`); chạy hơn 9 vòng nên không phải số độc lập |
| `private_v2` | 40 | đã dùng | **Tập chạy lượt báo cáo chính thức** (quyết định 2026-11-24). Trước là `test_v1_1`, đã chạy ở các vòng sửa 15–16/11: khi trình bày ghi rõ "tập đã dùng" |
| `report_v1` | ~40 journey khách mới | không làm | Bỏ (2026-11-24): BTC chấm trên bộ test ẩn của BTC, tập báo cáo riêng chỉ là quy tắc nội bộ. Draft J207–J246 giữ lại, không sinh phiên |

Kịch bản dựng từ hội thoại sinh bằng `python -m eval.testsets.build_from_dev`; kiểm chuẩn BTC bằng `python -m eval.testsets.standard -v` (phải 0 error) và độ phủ loại ca bằng `python -m eval.testsets.coverage`. Chi tiết sinh dữ liệu: [../data-simulator/generation-plan.md](../data-simulator/generation-plan.md).

## Chuẩn bị

```bash
docker compose up -d --wait                      # Postgres + Qdrant
.venv/bin/python scripts/check_env.py --ping     # đủ key và dịch vụ chưa
```

Lượt đo mới dùng **hệ thống như khi chạy thật** (bảng A.6 ngày 25/11 đo trước khi có cấu hình này, xem [bao-cao-danh-gia.md](bao-cao-danh-gia.md)): `HARNESS_RUNTIME=config/runtime.json` (đã có trong `.env.example`) cho `run_eval.py` dựng agent theo file này, cùng nội dung cấu hình gateway dùng. Agent `openai/gpt-4.1-mini`; decider, observer, extractor `openai/gpt-4o-mini`; Jev verify `shadow`, approve `on` (cần `TYPESAFE_API_KEY`); RAG `sparse_colbert`; câu chờ bật. `HARNESS_RUNTIME=db` đọc thẳng cấu hình gateway đang lưu trong Postgres; `env` dùng các biến `HARNESS_*` như trước. Log đầu lượt in dòng `== runtime=…`: kiểm dòng này trước khi đọc số. RAG `sparse_colbert` phải bật (log không được có `RAG OFF`). Cây làm việc sạch nếu chạy tập `report`.

## Chạy và chấm

```bash
RUN=eval/runs/<ngày>-<tên>
.venv/bin/python run_eval.py --scenarios eval/testsets/public --config full               --parallel 1 --run-id r1 --out $RUN/full.jsonl
.venv/bin/python run_eval.py --scenarios eval/testsets/public --config baseline_no_memory --parallel 1 --run-id r1 --out $RUN/baseline.jsonl
.venv/bin/python -m eval.runners.score --scenarios eval/testsets/public --full $RUN/full.jsonl --baseline $RUN/baseline.jsonl --out $RUN/report.json --md $RUN/report.md
.venv/bin/python -m eval.runners.gate $RUN                                    # ngưỡng dev
```

- `--parallel 1` mới cho latency hợp lệ; sửa lỗi hoặc chạy nhanh thì để song song. Full và baseline của cùng một đợt dùng cùng `--run-id`.
- `--only J093,J094` chạy lại vài kịch bản; `--rag none` tắt RAG (chỉ để thử); `--no-closing-turn` bỏ lượt chốt cuộc BTC thêm từ 11/2026.
- `score.py` gọi `reference_eval.py` và in bảng A.6, ngưỡng M1 và số đo thêm (TTFT tới câu có nội dung, câu chờ, fallback). Latency báo p95 trên mọi lượt và bỏ 3 lượt warm-up.
- Tập `report`: `run_eval.py` từ chối khi cây bẩn, observer cùng họ agent hoặc RAG tắt (`--force` ghi vào sổ); chấm bằng `score.py --totals-only` (không in ca fail).

Mỗi lần chạy ghi vào `eval/runs/ledger.jsonl` (tập, lần chạy thứ mấy, commit, `dirty`, model, observer, phiên bản bộ đo, Jev). Kết quả thô ở `eval/runs/<ngày>-<tên>/`: `full.jsonl`, `baseline.jsonl`, `report.json`, `report.md`, `*.log`.

## Công cụ đi kèm

| Việc | Lệnh |
|---|---|
| Liệt kê mọi claim (đúng / sai, câu gốc), vì script BTC chỉ in tối đa 20 ví dụ | `python -m eval.runners.claims_report` |
| Chấm lại claim trên trace cũ khi sửa bộ đo | `python -m eval.runners.claims_replay` |
| Chi phí mỗi cuộc từ trace | `python -m eval.runners.cost $RUN/full.jsonl --price-in 0.40 --price-out 1.60 --price-cached 0.10 --md $RUN/cost.md` |
| Đồng thuận giữa các observer | `python eval/runners/observer_agreement.py TRACE.jsonl --observers … --rules` |
| 60 câu RAG qua agent (abstain, version) | `python eval/runners/run_rag_qa.py <thư mục ra>` |
| Hiệu chuẩn Jev | `python eval/runners/run_judge_cases.py` |
| 7 kịch bản mẫu BTC | `python eval/runners/run_samples.py` |
| ASR: chạy và chấm WER / CER / entity | `python -m eval.runners.run_asr`, `score_asr`, `asr_report` |

## Chi phí

```bash
python -m eval.runners.cost trace.jsonl --price-in 0.40 --price-out 1.60 --price-cached 0.10 --md cost.md
```

Giá trên là của `gpt-4.1-mini` (USD / 1M token) và áp cho mọi vai. Vai chạy model khác thì thêm `--role-price <vai>=<vào>,<ra>,<cache>` theo bảng giá của model đó. Chưa gồm phí guard lớp 2; embedding và ASR chạy trên máy.

## Lưu ý khi chạy

- `--parallel 1` để độ trễ hợp lệ. Lượt chốt cuộc của BTC luôn chạy; `--no-closing-turn` để tắt.
- Dòng log đầu `== runtime=… roles=… judge …` cho biết đang đo cấu hình nào.
- Chạy vài kịch bản: `--only J093,J094`.

## Lỗi thường gặp

| Thấy gì | Làm gì |
|---|---|
| `RAG does not work` rồi dừng (mã thoát 5) | `bash scripts/init_data.sh`; muốn chạy không có tài liệu chính sách thì ghi rõ `--rag none` |
| Thiếu key | `scripts/check_env.py` liệt kê key cần cho cấu hình trong `HARNESS_RUNTIME` |
| Thiếu `TYPESAFE_API_KEY` | Vẫn chạy được, guard lớp 2 không chặn được gì nên các ca tạo đơn có thể khác |

## Đọc kết quả

Ngưỡng M1: RQR giảm ≥ 40% so baseline, TSR ≥ 70%, HR giá & KM ≤ 5%, TTFT p95 ≤ 3 s, Total p95 ≤ 8 s, Call Brief ≤ 5 s, guardrail = 0. Ghi số kèm điều kiện đo: tập, model agent, observer, `_observer_version`, commit, `--parallel`, ngày, số lượt. Số trên `public` chỉ để kiểm sửa lỗi, không trích làm kết quả báo cáo. Ca thất bại của tập `report` không dùng để sửa; đã dùng thì đổi tập sang `used` và sinh tập mới.
