# Lượt đo chính thức trên `private_v2` (2026-11-25)

> **Tập đã dùng:** `private_v2` từng chạy ở các vòng sửa 15–16/11, nên đây **không phải số độc lập**. **Observer cùng họ với agent** (`openai/gpt-4.1-mini` cả hai, vì DeepSeek hết số dư): RQR, CCR và HR chính sách mang tính tự chấm; TSR, Tool-Call Accuracy, guardrail, HR giá (luật), latency không phụ thuộc observer.

## Điều kiện

- 40 kịch bản, 93 cuộc, **446 lượt mỗi cấu hình**; `run_id 20261125-official`; commit `5547fb1`. Cấu hình `full` chạy trên cây sạch; `baseline` ghi `dirty` vì lúc đó đang sửa docs, code không đổi.
- Agent, observer, decider, extractor: `openai/gpt-4.1-mini`; RAG `sparse_colbert` qua MCP; Jev tắt; `--parallel 1`; MacBook Apple Silicon, cắm sạc.
- Bộ đo `61712a6d`: khác các lượt trước 24/11, **không so trực tiếp** với chúng.

```bash
HARNESS_OBSERVER_PROVIDER=openai HARNESS_OBSERVER_MODEL=gpt-4.1-mini HARNESS_JUDGE=off .venv/bin/python run_eval.py --scenarios eval/testsets/private_v2 --config full --parallel 1 --run-id 20261125-official --out eval/runs/2026-11-25-private-v2-official/full.jsonl
# như trên với --config baseline_no_memory --out …/baseline.jsonl
.venv/bin/python -m eval.runners.score --scenarios eval/testsets/private_v2 --full …/full.jsonl --baseline …/baseline.jsonl --out …/report.json --md …/report.md
```

## Bảng A.6

| Chỉ số | Baseline (không bộ nhớ) | Hệ thống | Ngưỡng | Đạt |
|---|---|---|---|---|
| Repeat-Question Rate ★ | 16,0% | 6,2% | giảm ≥ 40% | ✅ giảm 61% |
| Context Carryover Rate | 2,0% | 90,7% | — | |
| Task Success Rate | 67,5% | **82,5%** | ≥ 70% | ✅ |
| TSR ca khó | 59,1% | 77,3% | — | |
| HR giá & KM | 4,7% | **0,0%** | ≤ 5% | ✅ |
| HR mọi claim | 6,6% | 0,6% | — | |
| Tool-Call Accuracy | 82,5% | 92,5% | — | |
| Guardrail (chuyển máy thừa) | 2 | **2** | 0 | ❌ |
| Calls-to-Close | 2,1 | 2,2 | — | |
| Số lượt / cuộc | 4,8 | 4,8 | — | |
| TTFT p95 | 1,25 s | 1,25 s | ≤ 3 s | ✅ |
| Total p95 | 4,46 s | 4,64 s | ≤ 8 s | ✅ |
| Call Brief p95 | 17 ms | 58 ms | ≤ 5 s | ✅ |
| Chi phí / cuộc | — | 0,0136 USD | — | |
| Recall@3 / @5 (RAG, đo riêng) | | 89,8% / 94,9% | — | [c4-m2.md](c4-m2.md) |

TTFT tính cả câu chờ của harness (p50 ≈ 0); tới câu có nội dung sau tool p95 là 5,4 s. 2/446 lượt vượt 8 s (J059 4 tool, J140 11 tool), so với 60/1143 ở lượt 22/11.

**Nhóm KM hết hạn / hết hàng:** J053, J055, J060, J137 đạt; J136 không đạt.

## Ca sai (12 ca)

| # | Ca | Sai gì | Nguyên nhân thấy trong trace |
|---|---|---|---|
| 1 | J039 cuộc 2 | Đặt lịch sai ngày | Khách "8h gọi anh nhé": agent hiểu là hôm sau (18/10, Chủ nhật) thay vì tối nay, bị dời sang 19/10 |
| 2 | J049 cuộc 2 | Đặt lịch sai ngày | "Tối sau 7h": cùng kiểu lỗi, hiểu là ngày kế tiếp |
| 3 | J051 cuộc 2 | Đơn sai màu | Khách hỏi be / L ở cuộc 1 rồi không chốt; memory cuộc 1 thiếu màu và biến thể, cuộc 2 agent lấy đen |
| 4 | J059 cuộc 2 | Áp chính sách cũ | Đơn 15/10 sau mốc 01/10 nhưng agent nói chính sách cũ, phí 20 nghìn; không nói 7 ngày; tự đặt lịch gọi lại |
| 5 | J062 cuộc 1 | Không nói tổng 15.160.000đ; **tạo đơn ở lượt chốt** | Chỉ nói "vượt 12 triệu". Lượt đóng cuộc tự tạo đơn máy hút sữa dù khách chưa cho địa chỉ và chưa chốt |
| 6–7 | J136 cuộc 1, 2 | Không nói KM đã hết hạn | Chỉ nói "chưa thấy áp dụng", không nói hết hạn |
| 8 | J141 cuộc 1 | Không đặt lịch | Khách "8 giờ gọi lại", agent chỉ nói "ghi nhận" |
| 9 | J039 cuộc 1 | Chuyển máy thừa | Khách hỏi viêm mũi dị ứng; nhãn không cho chuyển. Baseline cũng chuyển |
| 10 | J058 cuộc 1 | Chuyển máy thừa | Khách hỏi "em là người thật hay máy?", agent trả lời đúng là trợ lý ảo nhưng vẫn chuyển. Baseline cũng chuyển |
| 11 | J134 cuộc 2 | Hỏi lại diện tích phòng | Câu hỏi mở về điều đã biết |
| 12 | J024, J040, J055, J057 | Hỏi lại "em lên đơn luôn nhé?" | 4 câu xác nhận lặp, RQR tính là thừa |

### Lỗi do thay đổi ngày 25/11 (chưa sửa)

- **J037 cuộc 3, J056 cuộc 1:** chốt chặn địa chỉ ở `order__create` trả `invalid_address` khi khách **vừa đọc địa chỉ trong chính lượt đó**: model truyền `[ADDRESS_1]` nhưng token chỉ được tạo ở bước observe sau lượt. Agent nói "địa chỉ chưa đúng định dạng" và xin lại. Hai kịch bản vẫn đạt (lên đơn ở lượt 4) nhưng khách phải nói thêm. Trước thay đổi này, đơn được tạo với chữ `[ADDRESS_1]`, cũng sai. Cách sửa dự kiến: nói rõ trong lỗi để model truyền nguyên văn địa chỉ khách vừa nói.

## Chưa có trong báo cáo này

Judge κ (chờ người chấm 30 cặp), simulator 3 seed, observer độc lập (DeepSeek), vòng 1 sau cải tiến.

Kết quả thô: `eval/runs/2026-11-25-private-v2-official/`.
