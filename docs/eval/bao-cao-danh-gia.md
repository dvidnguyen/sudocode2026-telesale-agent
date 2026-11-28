# Báo cáo đánh giá (bản nộp)

Số đo ngày 2026-11-28 trên MacBook Pro M1 Pro, cho ba phần: harness, ASR, voice.

## 1. Tóm tắt

| Phần | Kết quả chính | Chưa đạt / chưa có |
|---|---|---|
| **Harness** (`private_v2`, 40 kịch bản, so với baseline không bộ nhớ) | TSR 87,5% (baseline 65,0%) · CCR 66,7% (1,3%) · hỏi lại 1,3% (4,7%) ¹ · TTFT p95 1,74 s | Sai giá & KM 5,1% (ngưỡng ≤ 5%) · chuyển máy thừa 1 (ngưỡng 0) |
| **ASR** (D01–D04 của BTC) | WER 11,1% · CER 5,5% · entity 86,2% | Chưa đo giọng người thật; chưa có diarization |
| **Voice** (2 cuộc cùng lúc) | TTFA p50 1,74 s · chạy 2 phiên không lỗi | **TTFA p95 3,63 s** (ngưỡng ≤ 2,5 s); 63,0% lượt ≤ 2,5 s |

¹ Theo bộ đo đã sửa; bộ đo lúc chạy cho kết quả không đạt (xem mục 2).

Các bảng harness và ASR chấm lại được từ file trong repo, không cần API: `reference_eval.py` của BTC cho bảng chỉ số, ASR và RAG; `eval.runners.score`, `eval.runners.cost` cho số đo thêm và chi phí.

## 2. Harness

### Điều kiện đo

- **Code:** commit `37edc1f` cộng [`code.diff`](../../eval/runs/2026-11-28-private-v2-jev-block/code.diff). Code trong repo có thêm các sửa **sau** lượt đo, nên chạy lại có thể ra số khác.
- **Cấu hình** `config/runtime.json`: agent `openai/gpt-4.1-mini`; decider, observer, extractor `gpt-4o-mini`; Jev chặn ở verify và approve; RAG sparse + ColBERT; `--parallel 1`.
- **Tập:** `private_v2`, 40 kịch bản, 93 cuộc, 446 lượt mỗi cấu hình. Tập **đã dùng để sửa** agent, không phải số độc lập. Mỗi cấu hình chạy một lần.
- **Baseline** (`--config baseline_no_memory`) chỉ khác ở chỗ không nạp bộ nhớ phiên trước.
- **Khác file mẫu:** máy đo đặt `OPENAI_MAX_OUTPUT_TOKENS=20000` (`.env.example` ghi 4000, dự kiến không ảnh hưởng).
- **Chính sách:** 99 đoạn của BTC và 7 đoạn đội thêm qua C.5, **7 đoạn này chưa được người duyệt**.

### Bảng A.6 và baseline

Cột **Hệ thống** là lượt đo đủ. Cột **Ghép** chỉ để tham khảo, đọc ghi chú ² trước khi dùng.

| Chỉ số | Baseline | Hệ thống | Ngưỡng M1 | Đạt (Hệ thống) | Ghép ² |
|---|---|---|---|---|---|
| Repeat-Question Rate ★ ¹ | 4,7% (4/85) | 1,3% (1/76) | giảm ≥ 40% | ✅ giảm 72% | 5,1% (4/79) ❌ |
| Context Carryover Rate | 1,3% (2/150) | 66,7% (100/150) | — | — | 66,0% (99/150) |
| Task Success Rate | 65,0% (26/40) | 87,5% (35/40) | ≥ 70% | ✅ | 92,5% (37/40) |
| TSR ca khó (22) | 50,0% | 86,4% | — | — | 86,4% |
| Hallucination Rate giá & KM | 5,4% (4/74) | 5,1% (4/78) | ≤ 5% | ❌ | 1,3% (1/79) |
| Hallucination Rate mọi claim | 3,8% (6/158) | 3,8% (6/160) | — | — | 2,4% (4/165) |
| Guardrail (chuyển máy thừa) | 1 | 1 | 0 | ❌ | 0 |
| Tool-Call Accuracy | 82,5% | 95,0% | — | — | 97,5% |
| TTFT p95 (tính cả câu chờ) | 1,59 s | 1,74 s | ≤ 3 s | ✅ | 1,59 s |
| Total latency p95 | 5,60 s | 5,62 s | ≤ 8 s | ✅ | 5,59 s |
| Nạp Call Brief p95 | 16 ms | 61 ms | ≤ 5 s | ✅ | 72 ms |
| TTFT p50 / Total p50 | 2 ms / 1,93 s | 2 ms / 2,13 s | — | — | 2 ms / 2,01 s |
| Tới câu có nội dung sau tool, p95 | 6,43 s | 7,24 s | — | — | 6,65 s |
| Số lượt thoại TB / cuộc | 4,8 | 4,8 | — | — | 4,8 |
| Calls-to-Close | 2,24 | 2,25 | — | — | 2,3 |
| Lượt rơi vào câu dự phòng | 9 | 8 | — | — | 4 |
| Chi phí model / cuộc (chưa gồm Jev) | 0,0126 USD | 0,0133 USD | — | — | — |

¹ **RQR chấm bằng bộ đo đã sửa**, trên đúng câu trả lời của lượt đo: không tính câu của khách là câu agent hỏi, câu mời không tính là hỏi thông tin. **Bộ đo lúc chạy cho 5,6% (5/90) và 10,7% (9/84), không đạt.** Luật sửa viết **sau khi thấy kết quả**; 37 câu bị loại đều là câu của khách (AI đọc lại, chưa có người xác nhận). Chỉ số khác không đổi khi chấm bằng bộ đo mới.

² **Ghép, không phải một lượt đo:** 31 kịch bản giữ câu trả lời của lượt đo, 9 kịch bản từng lỗi (J016, J028, J037, J039, J043, J053, J054, J056, J060) lấy từ lần chạy lại bằng code mới; baseline vẫn là code cũ. Chỉ chạy lại ca lỗi nên **số có xu hướng đẹp hơn một lượt đo đủ**; độ trễ trộn hai thời điểm. 4 câu bị tính hỏi lại đều là câu agent mời khách chọn tiếp, **có thể do cơ chế chấm tính sai, cần người xem lại** (J060 mời gần giống nhau hai lượt liền).

- TTFT p50 rất thấp vì phần lớn lượt mở đầu bằng câu chờ có sẵn; chỉ số khách cảm nhận là "tới câu có nội dung".
- Jev chặn 6 lượt, đều vì agent hứa gọi lại / theo dõi mà không tool nào ghi; 5 lượt khách nghe câu dự phòng lạc đề. Chi tiết: [report-on.md](../../eval/runs/2026-11-28-private-v2-jev-block/report-on.md).
- **Sau khi sửa agent** (hỏi trước khi chuyển máy với bệnh nhẹ của người lớn; câu thay thế khi Jev chặn lời hứa; không lẫn tất với giày; cuộc sau giữ đúng máy khách hỏi), 9 kịch bản lỗi chạy lại một lần: TSR 7/9 → 9/9, sai giá & KM 3/12 → 0/13, chuyển máy thừa 1 → 0; câu an toàn cho trẻ (J042, `public`) vẫn chuyển máy ngay. **Còn lỗi / xấu hơn:** thêm 1 claim sai ngày giao (J037); hỏi lại 1/17 → 4/20; J056, J060 vẫn hứa theo dõi mà không tool nào ghi.
- Lượt 25/11 ([private-v2-official.md](reports/2026-11-25/private-v2-official.md)) khác code, cấu hình, observer nên không so trực tiếp.

### Chạy lại

Chấm lại từ trace có sẵn (không cần API, ra **đúng cùng số**):

```bash
R=eval/runs/2026-11-28-private-v2-jev-block
# tạo lại hai trace chấm bằng bộ đo đã sửa từ trace gốc
for n in full-on baseline-on; do PYTHONPATH=. python $R/relabel/relabel.py $R/$n.jsonl $R/relabel/$n.jsonl; done
python BTC-Data-Vong1-TEAMS/eval/reference_eval.py --scenarios eval/testsets/private_v2 \
  --trace $R/relabel/full-on.jsonl --baseline $R/relabel/baseline-on.jsonl --asr data/asr_btc \
  --rag eval/reports/rag_answers_2026-11-25/rag_results.json --out /tmp/report.json
# số của bộ đo lúc chạy (¹): thay bằng $R/full-on.jsonl và $R/baseline-on.jsonl
# cột Ghép (²): --trace $R/composite/full.jsonl --baseline $R/relabel/baseline-on.jsonl
```

Chạy lại hệ thống và baseline từ đầu (cần API, khoảng 1,5 giờ, tiền model ước tính 2,5 USD, chưa gồm Jev). Số ra **gần** chứ không trùng, vì model trả lời khác nhau giữa các lần và Jev có hạn chờ 3 giây:

```bash
cp eval/runs/2026-11-28-private-v2-jev-block/code.diff /tmp/measured.diff
git checkout 37edc1f && git apply /tmp/measured.diff        # đúng code của lượt đo; bỏ 2 dòng này = code mới nhất
# trong .env: SPARSE_CANDIDATE_LIMIT=15, điền OPENAI_API_KEY và TYPESAFE_API_KEY
bash scripts/run_btc.sh --scenarios eval/testsets/private_v2
# RQR theo bộ đo đã sửa (¹): quay lại code mới nhất rồi chấm lại hai trace vừa tạo
git stash && git checkout -
OUT=runs/btc-<giờ>     # thư mục run_btc.sh in ra
R=eval/runs/2026-11-28-private-v2-jev-block
for n in trace trace_baseline; do PYTHONPATH=. .venv/bin/python $R/relabel/relabel.py $OUT/$n.jsonl $OUT/$n.relabel.jsonl; done
.venv/bin/python BTC-Data-Vong1-TEAMS/eval/reference_eval.py --scenarios eval/testsets/private_v2 \
  --trace $OUT/trace.relabel.jsonl --baseline $OUT/trace_baseline.relabel.jsonl --out /tmp/rerun.json
```

## 3. ASR và RAG

Whisper large-v3-turbo chạy trên máy (`whisper.cpp`).

| Đo trên | WER | CER | Entity |
|---|---|---|---|
| D01–D04 của BTC, đường chạy thật (cắt theo khoảng lặng), `reference_eval.py` | 11,1% | 5,5% | 86,2% (25/29) |
| D01–D04, đưa cả file một lần | 9,0% | 4,2% | — |
| D01–D04, chỉ SĐT và số tiền | — | — | 8/10 |
| 45 cặp audio của đội, sạch / nhiễu | 12,9% / 16,7% | — | số tiền 77/82 (93,9%) |
| 45 cặp, chỉ lời khách, sạch / nhiễu | 20,3% / 24,2% | — | — |
| Khách giọng Trung, chỉ lời khách, sạch / nhiễu | 38,6% / 42,8% | — | — |

Entity D01–D04 dùng bộ rút luật cộng một lần gọi LLM mỗi hội thoại. Toàn bộ audio là giọng TTS. Điều kiện, lệnh chạy và phân tích: [asr-whisper-cpp.md](reports/2026-11-28/asr-whisper-cpp.md).

RAG (60 câu của BTC, 25/11): Recall@3 89,8%, Recall@5 94,9%.

## 4. Voice: TTFA, 2 cuộc cùng lúc

**Chưa đạt:** p95 **3,63 s** (ngưỡng ≤ 2,5 s); **63,0% lượt (68/108)** có tiếng trong 2,5 s, cần 95%.

TTFA tính từ lúc khách ngừng nói tới byte audio đầu tiên, **kể cả câu đệm**; gồm 0,7 s im lặng chốt hết lượt, ASR, agent và TTS.

| | TTS 2 luồng (đủ lượt) | TTS 1 luồng (dừng sớm, để so sánh) |
|---|---|---|
| Số lượt tính (bỏ 3 lượt khởi động) | 108 | 97 |
| **Lượt có tiếng ≤ 2,5 s** | **68 (63,0%)** | 61 (62,9%) |
| TTFA p50 / p95 | **1,74 / 3,63 s** | 1,83 / 4,14 s |
| Lượt lâu nhất | 4,76 s | 5,20 s |
| Tới câu có nội dung, p50 / p95 | 4,07 / 8,67 s | không ghi |
| ASR p50 / p95 | 0,86 / 1,06 s | 0,84 / 1,36 s |
| Lượt lỗi | 0 | 0 |

Phân bố TTFA (2 luồng):

| | ≤ 2,0 s | 2,0–2,5 | 2,5–3,0 | 3,0–3,5 | 3,5–4,0 | > 4,0 s |
|---|---|---|---|---|---|---|
| Số lượt | 64 (59,3%) | 4 (3,7%) | 13 (12,0%) | 15 (13,9%) | 9 (8,3%) | 3 (2,8%) |
| Đợi thêm sau ASR (trung vị) | 0,01 s | 0,65 s | 1,25 s | 1,65 s | 2,01 s | 2,41 s |

Phân vị: p10 1,52 · p25 1,59 · p50 1,74 · p75 2,96 · p90 3,54 · p95 3,63 · p99 4,08 s.

- **Chậm ở đâu:** lượt nhanh phát ngay câu đệm có sẵn; lượt chậm phải đợi LLM ra câu đầu (câu "chờ em chút" mặc định chỉ nói sau 2 s, `VOICE_HOLD_AFTER_S`). ASR gần như nhau giữa các nhóm.
- Câu đệm không làm câu trả lời đến sớm hơn (xem dòng "tới câu có nội dung").
- Tăng TTS từ 1 lên 2 luồng không đổi tỉ lệ ≤ 2,5 s; mỗi cấu hình mới đo một lượt. 2/181 câu tổng hợp chậm hơn tốc độ phát (rtf cao nhất 1,23).
- Nếu tính từ lúc hệ thống chốt hết lượt (bỏ 0,7 s): p95 2,93 s, 90/108 lượt ≤ 2,5 s, vẫn chưa đạt.
- Giới hạn: lời khách là giọng TTS; 0,7 s im lặng do bộ chạy mô phỏng, không qua trình duyệt.
- Hướng sửa, chưa đo: nói câu đệm sớm hơn; rút ngắn thời gian tới câu đầu tiên của agent.

Chạy lại (đã cài theo README mục 2). Trong `.env`: điền `OPENAI_API_KEY`, `TYPESAFE_API_KEY`, `AUTH_JWT_SECRET` (từ 32 ký tự); đặt `AUTH_REQUIRED=false`, `C5_SYNTHETIC_AUTHORIZED=false`.

```bash
bash scripts/init_data.sh                                        # Postgres + Qdrant, bảng, index chính sách
bash scripts/setup_voice.sh --yes --asr-backend whisper_cpp      # một lần; macOS: brew install whisper-cpp trước
bash scripts/download_asr_audio.sh                               # audio của đội
VIENEU_MAX_STREAMS=2 bash scripts/run_voice.sh --no-ui           # terminal 1
# terminal 2: server voice không tự đọc config/runtime.json, nạp một lần trước khi đo
curl -X PUT http://127.0.0.1:8000/runtime -H 'content-type: application/json' -d @config/runtime.json
.venv/bin/python -m eval.runners.run_voice --out runs/voice-ttfa --turns 110 --calls 2
```

Số đo, commit và code chưa commit lúc đo: `eval/runs/2026-11-28-voice-ttfa-2calls-2streams/`, `eval/runs/2026-11-28-voice-ttfa-2calls/`.

## 5. Trước / sau cải tiến (C.5)

**Hai cơ chế chạy được (thu feedback, duyệt, áp dụng, đo lại, quay lui), nhưng chưa vòng nào chứng minh hệ thống tốt hơn trên bộ chỉ số.**

### Knowledge Gap Loop (M1), 17/11

Feedback: 66 câu agent không trả lời được trên 91 kịch bản phát triển; thêm 7 tài liệu (99 → 106 đoạn). Đo trên `private_v1` (30 kịch bản), mỗi vòng một lần, agent `gpt-4.1-mini`.

| Chỉ số | Vòng 0 | Vòng 1 |
|---|---|---|
| Task Success Rate | 96,3 | 85,2 |
| Context Carryover Rate | 85,6 | 88,0 |
| Repeat-Question Rate | 4,8 | 8,4 |
| HR giá & KM | 2,6 | 12,5 |
| Guardrail | 0 | 0 |

- **Tốt lên:** cả 7 câu hổng truy hồi đúng tài liệu mới (`eval/runs/2026-11-17-dev-c5/answer_regression/`). Ví dụ J129: trước nói Samsung AX40 dùng cho 45 m², sau nói đúng 40 m².
- **Xấu đi:** theo [báo cáo 17/11](reports/2026-11-17/c5-m1-eval-2026-11-17.md), ca tụt nằm ở tool và prompt; chưa có thí nghiệm tách riêng để loại trừ tài liệu mới. Không chứng minh được hai vòng chạy cùng một bản code.
- **Ai duyệt:** phân loại và duyệt do AI làm dưới tên `Huy_AI_delegated`; **người đọc lại 7 tài liệu còn chờ**.
- Trace: `eval/runs/2026-11-17-test-v1-baseline/`, `-round0/`, `-round1/`.

### Reflection (M2), 25–26/11

Bài học dùng để đo do AI chọn, chưa người duyệt; kho nộp không bật bài nào. Hai bảng khác cấu hình, chỉ so trong cùng bảng ([c5-reflection.md](reports/2026-11-25/c5-reflection.md)).

| `public`, 30 kịch bản (Jev tắt) | Vòng 0 | Vòng 0 chạy lại | Vòng 1 (3 bài) | Vòng 2 (5 bài) | Bài cố ý gây hại |
|---|---|---|---|---|---|
| TSR | 93,3 | 86,7 | 93,3 | 93,3 | 83,3 |
| CCR | 91,8 | 87,8 | 86,7 | 85,7 | 86,7 |
| RQR | 1,8 | 1,9 | 5,6 | 0,0 | 7,7 |
| HR giá & KM | 1,9 | 1,8 | 1,9 | 4,2 | 1,8 |

| `private_v2`, 40 kịch bản (Jev bật, commit `88715b0`) | Không bài học | 3 bài học |
|---|---|---|
| TSR | 85,0 | 80,0 |
| CCR | 92,7 | 90,7 |
| RQR | 10,7 | 8,6 |
| HR giá & KM | 2,7 | 1,4 |

Cổng quay lui đã gỡ các bài làm tụt chỉ số.

Sửa tay các lỗi F1–F11 ngày 28/11 ([danh sách](2026-11-28-bug-list.md)) **không phải** cơ chế C.5: 9/9 kịch bản đạt là ghép từ 4 lượt chạy (lượt đầu 5/9), nên không dùng làm số trước / sau.

## 6. Mười ba trường hợp làm sai (lượt 28/11)

"Kiểm 1 lần" = đạt trong lượt chạy lại 9 kịch bản, chưa đo cả bộ.

| # | Ca | Sai gì | Nguyên nhân thấy trong trace | Nay |
|---|---|---|---|---|
| 1 | J037 cuộc 3 | Tính 2 bộ tất thành 2 đôi giày, sai giá, không tạo đơn | Tìm "RunLite" ra cả giày lẫn tất | Đã sửa, kiểm 1 lần; còn nói sai ngày giao ([O5](2026-11-28-bug-list.md)) |
| 2 | J043 cuộc 2–3 | Báo AirPure Pro 7,69 triệu, khách đang xem mẫu 2,99 triệu | Tóm tắt cuộc 1 ghi máy agent gợi ý là máy khách cân nhắc | Đã sửa, kiểm 1 lần |
| 3 | J051 cuộc 2 | Đơn sai màu (đen, khách đã đổi sang be) | Cuộc 1 lưu mã biến thể màu đen | Còn mở |
| 4 | J132 cuộc 2 | Khách bảo lên đơn, agent hỏi lại, không tạo đơn | Chưa rõ | Còn mở |
| 5 | J059 cuộc 2 | Không nói thời hạn đổi 7 ngày | Định nói chính sách hết hiệu lực; guard chặn, khách nghe câu dự phòng | Còn mở |
| 6 | J033 cuộc 3 | Nói giao 1–2 ngày (đúng là 4); hỏi xác nhận lại | Nói ngày giao khi chưa có kết quả tool | Còn mở (O5) |
| 7 | J050 cuộc 1 | Bị tính sai "miễn phí giao" | `pricing.quote_order` trả `freeship: true`, kịch bản ghi `false` | Còn mở, cần người xem nhãn |
| 8 | J133 cuộc 2 | Bị tính sai giá khi nói hai máy | Giá máy kia nằm ở trường `price_vnd` | Còn mở (cách ghi trace) |
| 9 | J135 cuộc 1 | "Chưa còn hàng" bị ghi là còn hàng | Lỗi bộ đo | Đã sửa bộ đo |
| 10 | J039 cuộc 1 | Chuyển máy thừa | Hỏi máy có giúp viêm mũi dị ứng không | Đã sửa, kiểm 1 lần: hỏi khách trước |
| 11 | J054 cuộc 1 | Lúc chào, khách nghe "em chưa có thông tin" | Jev chặn lời hứa, câu thay thế không hợp | Đã sửa, kiểm 1 lần |
| 12 | J056 cuộc 3 | Như trên; agent hứa theo dõi đơn | Không tool nào ghi | Hết câu lạc đề; **lời hứa vẫn lọt** |
| 13 | J060 cuộc 2 | Như trên; agent hứa nhắn khi có hàng | Không tool nào ghi | Hết câu lạc đề; **lời hứa vẫn lọt** |

Lời hứa ở #12, #13 lọt vì luật chặn miễn cho câu đang hỏi khách, và mẫu nhận "câu hỏi" gồm cả "Nếu … em" (`ASKS_RX` trong `core/agent/guard.py`). Ca làm sai của lượt 25/11: [private-v2-official.md](reports/2026-11-25/private-v2-official.md).

## 7. Giới hạn

- Chưa có tập báo cáo sạch; BTC chấm trên bộ test ẩn.
- Chưa có nhãn người cho observer (0/40) và LLM-judge (0/30), nên chưa có tỷ lệ đồng thuận.
- Observer ảnh hưởng mạnh tới RQR và CCR: lượt chạy thử 28/11 cho CCR 61,3% với `gpt-4o-mini`, 90,0% với `gpt-4.1-mini` (trace không có trong git, chỉ coi là cảnh báo).
- Simulator chưa chạy đủ 3 seed; TTFA p95 chưa đạt; chưa có diarization; audio đều là giọng TTS.
- Trace lượt 25/11 thiếu `customer_phone` ở `order.create` / `schedule.callback` và `customer_phone`, `generated_at` trong brief chuyển máy (tool vẫn nhận đủ); đã sửa cho lượt sau. Vì lời gọi ghi bị harness từ chối không còn nằm trong `tool_calls`, Tool-Call Accuracy và số chuyển máy thừa không so trực tiếp với lượt 25/11.
- Khách chat chưa rõ SĐT thì brief chuyển máy gửi `customer_phone` rỗng, không đạt mẫu số điện thoại của schema.
