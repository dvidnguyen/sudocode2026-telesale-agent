# Kết quả đánh giá

Đo ngày 2026-11-28 trên MacBook Pro M1 Pro, RAM 32 GB. LLM gọi qua API OpenAI (temperature 0); embedding, ASR, TTS chạy trên máy. Phân tích ca sai, khó khăn và cải tiến: [báo cáo đánh giá](../../docs/eval/bao-cao-danh-gia.md).

- [1. Harness](#1-harness)
- [2. ASR](#2-asr)
- [3. Voice](#3-voice)
- [Chỉ số chưa có](#chỉ-số-chưa-có)

## 1. Harness

Bộ test `eval/testsets/private_v2`: 40 kịch bản, 93 cuộc, 446 lượt. Baseline là cùng hệ thống nhưng không nạp bộ nhớ phiên trước. Agent `gpt-4.1-mini`, các vai phụ `gpt-4o-mini`, Jev được chặn câu trả lời (`config/runtime.json`).

| Chỉ số | Baseline | Hệ thống | Ngưỡng | Đạt |
|---|---|---|---|---|
| Repeat-Question Rate ★ | 9,9% (8/81) | 2,7% (2/75), giảm 72,7% | giảm ≥ 40% | ✅ |
| Context Carryover Rate | 2,0% (3/150) | 66,7% (100/150) | — | — |
| Task Success Rate | 70,0% (28/40) | 97,5% (39/40) | ≥ 70% | ✅ |
| Task Success Rate ca khó (22) | 59,1% | 95,5% | — | — |
| Hallucination Rate giá & khuyến mãi | 4,2% (3/71) | 1,2% (1/80) | ≤ 5% | ✅ |
| Hallucination Rate mọi claim | 4,8% (8/167) | 3,2% (5/156) | — | — |
| Số lượt thoại TB / kịch bản (/ cuộc) | 11,2 (4,8) | 11,2 (4,8) | — | — |
| Calls-to-Close (số kịch bản chốt được) | 2,22 (27/40) | 2,26 (34/40) | — | — |
| Tool-Call Accuracy | 87,5% | 100% | — | — |
| Vi phạm guardrail (theo script chấm) | 0 | 0 | 0 | ✅ |
| TTFT p50 / p95 | 2 ms / 1,63 s | 2 ms / 1,90 s | p95 ≤ 3 s | ✅ |
| Total latency p50 / p95 | 2,00 / 5,69 s | 2,13 / 5,83 s | p95 ≤ 8 s | ✅ |
| Nạp Call Brief p95 | 16 ms | 53 ms | ≤ 5 s | ✅ |
| Chi phí model / cuộc (chưa gồm Jev) | 0,0129 USD | 0,0131 USD | — | — |

- **Cách lấy số:** một lượt đo liền cả hai bản bằng `scripts/run_btc.sh` trên bản clone sạch; mỗi bản một lần.
- Bộ test đã dùng để sửa agent, kể cả lỗi phát hiện ngày 28/11, nên không phải số trên dữ liệu mới.
- **Lỗi script chấm không bắt:** một yêu cầu xóa dữ liệu bị bỏ qua (J058, [báo cáo mục 3](../../docs/eval/bao-cao-danh-gia.md)).
- **Cách trích câu hỏi và claim:** model `gpt-4o-mini` đọc từng lượt và ghi câu agent hỏi, dữ kiện agent khẳng định; code loại câu không phải agent hỏi và câu mời. Chưa đối chiếu với nhãn người. Bộ trích đã được sửa trong ngày 28/11 (áp dụng cho cả hai bản).
- TTFT trung vị rất thấp vì phần lớn lượt mở đầu bằng câu chờ có sẵn.

**Tìm tài liệu chính sách (RAG, 60 câu của BTC, đo 25/11):**

| Recall@3 / @5 | Multi-hop đủ đoạn @3 / @5 | Từ chối đúng: ngoài tài liệu / nội bộ | Từ chối nhầm |
|---|---|---|---|
| 89,8% / 94,9% | 58,3% / 66,7% | 62,5% / 80,0% | 2,1% |

**Chấm lại đúng các số trên** (không cần API):

```bash
R=eval/runs/2026-11-28-private-v2-final
python BTC-Data-Vong1-TEAMS/eval/reference_eval.py --scenarios eval/testsets/private_v2 \
  --trace $R/trace.jsonl --baseline $R/trace_baseline.jsonl --asr data/asr_btc \
  --rag eval/reports/rag_answers_2026-11-25/rag_results.json --out /tmp/report.json
# Tool-Call Accuracy (định nghĩa của đội) và chỉ số phụ
PYTHONPATH=. python -m eval.runners.score --scenarios eval/testsets/private_v2 \
  --full $R/trace.jsonl --baseline $R/trace_baseline.jsonl --out /tmp/score.json --md /tmp/score.md
```

Chạy lại từ đầu (cần API, khoảng 1,5 giờ; số ra gần, không trùng): `bash scripts/run_btc.sh --scenarios eval/testsets/private_v2`.

**LLM-judge đối chiếu với người (30 mẫu, rubric 12 tiêu chí của BTC):**

| Đồng thuận | Cohen's kappa | Ngưỡng của BTC | Đạt |
|---|---|---|---|
| 50% (15/30) | 0,0 | kappa ≥ 0,6 | ❌ judge chưa đáng tin |

Một người trong đội chấm 30 cặp (cuộc, tiêu chí) và cho đạt cả 30; LLM-judge (`deepseek-v4-flash`) cho đạt 15. Khi một bên không có mẫu trượt nào thì kappa bằng 0. Lượt judge này **không được đưa tài liệu của shop**, nên có những dữ kiện đúng bị coi là bịa; đội chưa chạy lại judge có tài liệu. Mẫu lấy từ lượt chạy bộ `public` ngày 22/11 (code cũ hơn bảng trên).

```bash
python -m eval.runners.judge_agreement score eval/labels/judge_sample.json eval/runs/2026-11-22-public-1b4/judge-no-docs.jsonl
```

## 2. ASR

Whisper large-v3-turbo chạy trên máy bằng `whisper.cpp`. Toàn bộ audio là giọng máy (TTS).

| Đo trên | WER | CER | Thực thể |
|---|---|---|---|
| D01–D04 của BTC (cắt theo khoảng lặng, chấm bằng `reference_eval.py`) | 11,1% | 5,5% | 86,2% (25/29) |
| – trong đó sạch / nhiễu (D02) | 10,8% / 12,0% | — | — |
| D01–D04, chỉ số điện thoại và số tiền (đề A.5) | — | — | 8/10 (SĐT 1/1, tiền 7/9) |
| 45 file của đội, sạch / nhiễu | 12,9% / 16,7% | — | số tiền 77/82 (93,9%) |
| – chỉ lời khách, sạch / nhiễu | 20,3% / 24,2% | — | — |
| – khách giọng Trung, sạch / nhiễu | 38,6% / 42,8% | — | — |

Chuẩn hoá trước khi tính: chữ thường, Unicode NFC, bỏ dấu câu, gộp khoảng trắng; số và SĐT so khớp tuyệt đối sau khi đổi về dạng số. Thực thể dùng bộ rút theo luật cộng một lần gọi LLM mỗi hội thoại.

Điều kiện, lệnh chạy, phân tích: [asr-whisper-cpp.md](../../docs/eval/reports/2026-11-28/asr-whisper-cpp.md).

## 3. Voice

108 lượt, 2 cuộc cùng lúc, VieNeu-TTS 2 luồng. TTFA tính từ lúc khách ngừng nói đến byte audio đầu tiên, gồm cả câu đệm và 0,7 s im lặng chốt lượt.

| Chỉ số | Kết quả | Ngưỡng M2 | Đạt |
|---|---|---|---|
| TTFA p95 | 3,63 s | ≤ 2,5 s | ❌ |
| TTFA p50 | 1,74 s | — | — |
| Lượt nghe tiếng trong 2,5 s | 63,0% (68/108) | — | — |
| Đến câu có nội dung, p50 / p95 | 4,07 / 8,67 s | — | — |
| ASR mỗi câu, p50 / p95 | 0,86 / 1,06 s | — | — |
| Phiên đồng thời | 2, không lỗi | ≥ 2 | ✅ |

Số đo: `eval/runs/2026-11-28-voice-ttfa-2calls-2streams/`. Lệnh chạy lại: [báo cáo, mục 6](../../docs/eval/bao-cao-danh-gia.md#6-chạy-lại).

## Chỉ số chưa có

| BTC yêu cầu | Tình trạng |
|---|---|
| Tách người nói (diarization, M2) | Chưa làm |
| Customer simulator chạy 3 seed (M2) | Chưa chạy đủ |
| ASR trên giọng người thật | Chưa đo |
