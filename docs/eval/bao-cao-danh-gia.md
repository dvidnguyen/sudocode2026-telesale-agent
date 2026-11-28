# Báo cáo đánh giá (bản nộp)

Trang gom bốn phần đề yêu cầu: bảng chỉ số, so sánh với baseline không bộ nhớ, trước / sau cải tiến, ≥ 10 trường hợp làm sai. Các bảng ở mục 2 và 3 chấm lại được từ trace và file đi kèm, không cần API (đã chấm lại 2026-11-28, khớp): `reference_eval.py` của BTC cho bảng chỉ số, ASR và RAG; `eval.runners.score` và `eval.runners.cost` cho số đo thêm và chi phí. Số nào không chấm lại được thì ghi rõ tại chỗ.

## 1. Điều cần đọc trước

| | |
|---|---|
| Bảng chính đo hệ thống nào | Lượt 2026-11-28: commit `37edc1f` cộng thay đổi trong [`code.diff`](../../eval/runs/2026-11-28-private-v2-jev-block/code.diff), cấu hình `config/runtime.json`: agent `openai/gpt-4.1-mini`, decider và extractor `gpt-4o-mini`, **Jev bật (chặn) ở verify và approve**, RAG sparse + ColBERT, `--parallel 1` |
| Code trong repo | Có thêm các sửa **sau** lượt đo này (dòng "Sau khi sửa" ở mục 2), nên chạy lại có thể ra số khác |
| Tập | `private_v2`, 40 kịch bản, 93 cuộc, 446 lượt mỗi cấu hình. Tập **đã dùng để sửa** agent nhiều lần, không phải số độc lập |
| Observer | `gpt-4o-mini` (khác model với agent, cùng nhà cung cấp). Chưa có nhãn người để biết observer đúng bao nhiêu |
| Số lần chạy | Mỗi cấu hình một lần. Model gọi qua API và Jev có hạn chờ 3 giây, nên chạy lại ra số gần, không trùng khớp |
| Khác file mẫu | Máy đo đặt `OPENAI_MAX_OUTPUT_TOKENS=20000`, `.env.example` ghi 4000 (câu trả lời ngắn hơn nhiều, dự kiến không ảnh hưởng) |
| Bộ chính sách | Index 106 đoạn: 99 đoạn BTC và 7 đoạn đội bổ sung qua C.5 (`knowledge/approved/`), **7 đoạn này chưa được người duyệt** |

## 2. Bảng A.6 và baseline

Baseline chỉ khác ở chỗ không nạp bộ nhớ phiên trước (`--config baseline_no_memory`).

| Chỉ số | Baseline | Hệ thống | Chênh | Ngưỡng M1 | Đạt |
|---|---|---|---|---|---|
| Repeat-Question Rate ★ (¹) | 4,7% (4/85) | 1,3% (1/76) | giảm 72% | giảm ≥ 40% | ✅ |
| Context Carryover Rate | 1,3% (2/150) | 66,7% (100/150) | +65,4 | — | — |
| Task Success Rate | 65,0% (26/40) | 87,5% (35/40) | +22,5 | ≥ 70% | ✅ |
| Hallucination Rate giá & KM | 5,4% (4/74) | 5,1% (4/78) | −0,3 | ≤ 5% | ❌ |
| Số lượt thoại trung bình / cuộc | 4,8 | 4,8 | 0 | — | — |
| TSR ca khó (22) | 50,0% | 86,4% | +36,4 | — | — |
| Guardrail (chuyển máy thừa) | 1 | 1 | 0 | 0 | ❌ |
| TTFT p95 (tính cả câu chờ) | 1,59 s | 1,74 s | +0,15 s | ≤ 3 s | ✅ |
| Total latency p95 | 5,60 s | 5,62 s | +0,02 s | ≤ 8 s | ✅ |
| Nạp Call Brief p95 | 16 ms | 61 ms | +45 ms | ≤ 5 s | ✅ |
| TTFT p50 / Total p50 | 2 ms / 1,93 s | 2 ms / 2,13 s | — | — | — |
| Tới câu có nội dung sau tool, p95 | 6,43 s | 7,24 s | +0,81 s | — | — |
| Hallucination Rate mọi claim | 3,8% (6/158) | 3,8% (6/160) | 0 | — | — |
| Tool-Call Accuracy | 82,5% | 95,0% | +12,5 | — | — |
| Calls-to-Close | 2,24 | 2,25 | +0,01 | — | — |
| Lượt rơi vào câu dự phòng | 9 | 8 | −1 | — | — |
| Chi phí model / cuộc (chưa gồm Jev) | 0,0126 USD | 0,0133 USD | +0,0007 | — | — |

(¹) Chấm bằng **bộ đo đã sửa**, trên đúng câu trả lời của lượt đo (đủ 40 kịch bản, cả hai cấu hình): không tính câu của khách là câu agent hỏi, câu mời không tính là hỏi thông tin. **Bộ đo lúc chạy cho 5,6% (5/90) và 10,7% (9/84), không đạt.** Luật sửa được viết **sau khi thấy kết quả**; 37 câu bị loại đã được đọc lại, đều là câu của khách (do AI đọc, chưa có người xác nhận). Các chỉ số khác trong bảng không đổi khi chấm bằng bộ đo mới. Khi chạy lại bằng code mới, vẫn còn kiểu câu mời bị tính là hỏi lại.

TTFT p50 rất thấp vì phần lớn lượt mở đầu bằng câu chờ có sẵn; chỉ số khách cảm nhận là dòng "tới câu có nội dung". Jev chặn 6 lượt, đều vì agent hứa gọi lại / theo dõi mà không tool nào ghi; 5 lượt trong đó khách nghe câu dự phòng lạc đề. Chi tiết: [report-on.md](../../eval/runs/2026-11-28-private-v2-jev-block/report-on.md).

RAG và ASR đo riêng: Recall@3 89,8%, Recall@5 94,9% (60 câu BTC, 25/11); ASR D01–D04: WER 11,1%, CER 5,5%, entity 86,2% ([báo cáo](reports/2026-11-28/asr-whisper-cpp.md)).

Chấm lại từ trace có sẵn, không cần API:

```bash
R=eval/runs/2026-11-28-private-v2-jev-block
# tạo lại hai trace chấm bằng bộ đo đã sửa từ trace gốc (không gọi API)
for n in full-on baseline-on; do PYTHONPATH=. python $R/relabel/relabel.py $R/$n.jsonl $R/relabel/$n.jsonl; done
python BTC-Data-Vong1-TEAMS/eval/reference_eval.py --scenarios eval/testsets/private_v2 \
  --trace $R/relabel/full-on.jsonl --baseline $R/relabel/baseline-on.jsonl --asr data/asr_btc \
  --rag eval/reports/rag_answers_2026-11-25/rag_results.json --out /tmp/report.json
# số RQR của bộ đo lúc chạy (¹): thay bằng $R/full-on.jsonl và $R/baseline-on.jsonl
```

Chạy lại hệ thống và baseline từ đầu (cần API, khoảng 1,5 giờ; tiền model khoảng 2,5 USD theo giá ước tính, chưa gồm Jev). Để chạy đúng code của bảng chính:

```bash
cp eval/runs/2026-11-28-private-v2-jev-block/code.diff /tmp/measured.diff
git checkout 37edc1f && git apply /tmp/measured.diff
# trong .env: SPARSE_CANDIDATE_LIMIT=15 (giá trị của lượt đo), điền OPENAI_API_KEY và TYPESAFE_API_KEY
bash scripts/run_btc.sh --scenarios eval/testsets/private_v2     # ra trace và số của bộ đo lúc chạy
# số RQR theo bộ đo đã sửa (¹): quay lại code mới nhất rồi chấm lại hai trace vừa tạo
git stash && git checkout -
OUT=runs/btc-<giờ>     # thư mục run_btc.sh in ra
R=eval/runs/2026-11-28-private-v2-jev-block
for n in trace trace_baseline; do PYTHONPATH=. .venv/bin/python $R/relabel/relabel.py $OUT/$n.jsonl $OUT/$n.relabel.jsonl; done
.venv/bin/python BTC-Data-Vong1-TEAMS/eval/reference_eval.py --scenarios eval/testsets/private_v2 \
  --trace $OUT/trace.relabel.jsonl --baseline $OUT/trace_baseline.relabel.jsonl --out /tmp/rerun.json
```

Chấm lại từ trace đã lưu cho **đúng cùng số**; chạy lại agent cho số **gần**, vì model trả lời khác nhau giữa các lần và hạn chờ 3 giây của Jev làm số câu được kiểm thay đổi. Bỏ hai dòng đầu thì chạy code mới nhất, gồm cả các sửa ở mục "Sau khi sửa".

Lượt trước (25/11, commit `5547fb1`, Jev tắt, observer `gpt-4.1-mini` cùng model với agent): [private-v2-official.md](reports/2026-11-25/private-v2-official.md). Không so trực tiếp với bảng trên vì khác code, cấu hình và observer.

**Sau khi sửa agent** (chưa đo lại cả bộ, không thay số trong bảng):

- **Agent** (hỏi trước khi chuyển máy với câu bệnh nhẹ của người lớn; câu thay thế riêng khi Jev chặn lời hứa; không lẫn tất với giày; cuộc sau giữ đúng máy khách hỏi): chạy lại 9 kịch bản `private_v2` một lần, so cùng bộ đo mới: TSR 7/9 → 9/9, sai giá & KM 3/12 → 0/13, chuyển máy thừa 1 → 0; J042 (`public`, an toàn cho trẻ) vẫn chuyển máy ngay. **Còn lỗi / xấu hơn:** thêm 1 claim sai (ngày giao, J037); câu bị tính là hỏi lại 1/17 → 4/20; J056, J060 vẫn hứa theo dõi / nhắn lại mà không tool nào ghi. Chín kịch bản chọn từ ca lỗi, **không suy ra số cả bộ**.

### Số theo code mới nhất (ghép, không phải một lượt đo)

31 kịch bản giữ câu trả lời của lượt đo; 9 kịch bản từng lỗi (J016, J028, J037, J039, J043, J053, J054, J056, J060) lấy từ lần chạy lại bằng code mới. Baseline giữ nguyên lượt đo (code cũ). Chỉ ca lỗi được chạy lại nên **số này có xu hướng đẹp hơn một lượt đo đủ**; không dùng để so với bảng của BTC chạy lại.

| Chỉ số | Baseline | Hệ thống (ghép) | Ngưỡng M1 | Đạt |
|---|---|---|---|---|
| Repeat-Question Rate ★ | 4,7% (4/85) | 5,1% (4/79) | giảm ≥ 40% | ❌ |
| Context Carryover Rate | 1,3% (2/150) | 66,0% (99/150) | — | — |
| Task Success Rate | 65,0% (26/40) | 92,5% (37/40) | ≥ 70% | ✅ |
| Hallucination Rate giá & KM | 5,4% (4/74) | 1,3% (1/79) | ≤ 5% | ✅ |
| Guardrail (chuyển máy thừa) | 1 | 0 | 0 | ✅ |
| TSR ca khó (22) | 50,0% | 86,4% | — | — |
| TTFT p95 | 1,59 s | 1,59 s | ≤ 3 s | ✅ |
| Total latency p95 | 5,60 s | 5,59 s | ≤ 8 s | ✅ |
| Nạp Call Brief p95 | 16 ms | 72 ms | ≤ 5 s | ✅ |
| TTFT p50 / Total p50 | 2 ms / 1,93 s | 2 ms / 2,01 s | — | — |
| Tới câu có nội dung sau tool, p95 | 6,43 s | 6,65 s | — | — |
| Hallucination Rate mọi claim | 3,8% | 2,4% (4/165) | — | — |
| Tool-Call Accuracy | 82,5% | 97,5% | — | — |
| Số lượt TB / cuộc | 4,8 | 4,8 | — | — |
| Calls-to-Close | 2,2 | 2,3 | — | — |
| Lượt rơi vào câu dự phòng | 9 | 4 | — | — |

Độ trễ ở bảng này trộn hai lần chạy ở hai thời điểm, chỉ để tham khảo.

4 câu bị tính hỏi lại đều nằm trong 9 kịch bản chạy lại, là câu agent mời khách chọn tiếp ("muốn em tư vấn mẫu khác…", "hỗ trợ đổi địa chỉ không?") mà bộ đo ghi là hỏi lại sản phẩm / địa chỉ. **Cả 4 ca có thể bị tính sai do cơ chế chấm** (observer là model `gpt-4o-mini` tự gắn nhãn câu hỏi, chưa được kiểm bằng nhãn người), **cần người xem lại**; riêng J060 agent mời gần giống nhau ở hai lượt liền. Số trong bảng giữ nguyên như bộ đo ghi.

Chấm lại: `reference_eval.py` với `--trace eval/runs/2026-11-28-private-v2-jev-block/composite/full.jsonl --baseline eval/runs/2026-11-28-private-v2-jev-block/relabel/baseline-on.jsonl`.

### ASR (đo 2026-11-28, whisper.cpp large-v3-turbo)

| Đo trên | WER | CER | Entity |
|---|---|---|---|
| D01–D04 của BTC, đường chạy thật (cắt theo khoảng lặng), chấm bằng `reference_eval.py` | 11,1% | 5,5% | 86,2% (25/29) |
| D01–D04, đưa cả file một lần | 9,0% | 4,2% | — |
| D01–D04, chỉ SĐT và số tiền | — | — | 8/10 |
| 45 cặp audio của đội, sạch / nhiễu | 12,9% / 16,7% | — | số tiền 77/82 (93,9%) |
| 45 cặp, chỉ lời khách, sạch / nhiễu | 20,3% / 24,2% | — | — |
| Khách giọng Trung, chỉ lời khách, sạch / nhiễu | 38,6% / 42,8% | — | — |

Entity D01–D04 dùng bộ rút luật cộng một lần gọi LLM mỗi hội thoại. Toàn bộ audio là giọng TTS, chưa đo với người thật; chưa có diarization. Điều kiện và phân tích: [asr-whisper-cpp.md](reports/2026-11-28/asr-whisper-cpp.md).

### Voice: TTFA, 2 cuộc cùng lúc (đo 2026-11-28)

**Kết quả: chưa đạt.** TTFA p95 là **3,63 s** (ngưỡng ≤ 2,5 s). **63,0% số lượt (68/108)** có tiếng trong vòng 2,5 s, mức cần là 95%.

TTFA tính từ lúc khách ngừng nói tới byte audio đầu tiên, **kể cả câu đệm** ("dạ vâng…"). Thời gian gồm 0,7 s im lặng để chốt hết lượt, ASR, agent và TTS.

| 2 cuộc cùng lúc | TTS 2 luồng (đủ lượt) | TTS 1 luồng (dừng sớm) |
|---|---|---|
| Số lượt tính (đã bỏ 3 lượt khởi động) | 108 | 97 |
| **Lượt có tiếng ≤ 2,5 s** | **68 (63,0%)** | 61 (62,9%) |
| TTFA p50 / p95 | **1,74 / 3,63 s** | 1,83 / 4,14 s |
| Lượt lâu nhất | 4,76 s | 5,20 s |
| TTFA tới câu có nội dung, p50 / p95 | 4,07 / 8,67 s | không ghi |
| ASR p50 / p95 | 0,86 / 1,06 s | 0,84 / 1,36 s |
| Lượt lỗi | 0 | 0 |

Lượt 1 luồng bị dừng ở lượt 100 nên chỉ để so sánh (số ở `partial.json`).

Phân bố TTFA, lượt 2 luồng:

| TTFA | Số lượt | Tỉ lệ | Đợi thêm sau khi ASR xong (trung vị) |
|---|---|---|---|
| ≤ 2,0 s | 64 | 59,3% | 0,01 s (câu đệm có sẵn phát ngay) |
| 2,0–2,5 s | 4 | 3,7% | 0,65 s |
| 2,5–3,0 s | 13 | 12,0% | 1,25 s |
| 3,0–3,5 s | 15 | 13,9% | 1,65 s |
| 3,5–4,0 s | 9 | 8,3% | 2,01 s |
| > 4,0 s | 3 | 2,8% | 2,41 s |

Phân vị: p10 1,52 · p25 1,59 · p50 1,74 · p75 2,96 · p90 3,54 · p95 3,63 · p99 4,08 s.

- **Chậm ở đâu:** ASR gần như bằng nhau giữa các nhóm. Phần chênh là thời gian đợi âm đầu tiên ở những lượt không có câu đệm phát ngay (đợi LLM ra câu đầu; câu "chờ em chút" mặc định chỉ nói sau 2 s, `VOICE_HOLD_AFTER_S`).
- **Câu đệm không làm câu trả lời nhanh hơn:** câu có nội dung đến sau p50 4,07 s và p95 8,67 s.
- **Số luồng TTS:** tăng từ 1 lên 2 luồng không đổi tỉ lệ lượt ≤ 2,5 s. p95 thấp hơn 0,5 s nhưng mỗi cấu hình mới đo một lượt, chưa đủ để kết luận.
- **Mốc tính khác (chỉ tham khảo):** nếu tính từ lúc hệ thống chốt hết lượt (bỏ 0,7 s) thì p95 là 2,93 s, 90/108 lượt ≤ 2,5 s, vẫn chưa đạt.
- **2 phiên đồng thời:** chạy hết 111 lượt, không lỗi. ASR xử lý lần lượt từng câu. TTS có 2/181 câu tổng hợp chậm hơn tốc độ phát (rtf cao nhất 1,23).
- **Giới hạn:** audio khách là giọng TTS trong bộ của đội, chưa đo với người thật; 0,7 s im lặng do bộ chạy mô phỏng, không đo qua trình duyệt; máy MacBook Pro M1 Pro.
- **Hướng sửa, chưa đo:** nói câu đệm sớm hơn; rút ngắn thời gian tới câu trả lời đầu tiên của agent.

Chạy lại (đã cài theo README mục 2). Trong `.env`: điền `OPENAI_API_KEY`, `TYPESAFE_API_KEY`, `AUTH_JWT_SECRET` (chuỗi từ 32 ký tự, server cần để khởi động); đặt `AUTH_REQUIRED=false`, `C5_SYNTHETIC_AUTHORIZED=false`.

```bash
bash scripts/init_data.sh                                        # Postgres + Qdrant, bảng, index chính sách
bash scripts/setup_voice.sh --yes --asr-backend whisper_cpp      # một lần; macOS: brew install whisper-cpp trước
bash scripts/download_asr_audio.sh                               # audio của đội
VIENEU_MAX_STREAMS=2 bash scripts/run_voice.sh --no-ui           # terminal 1
# terminal 2: server voice không tự đọc config/runtime.json, nạp một lần trước khi đo
curl -X PUT http://127.0.0.1:8000/runtime -H 'content-type: application/json' -d @config/runtime.json
.venv/bin/python -m eval.runners.run_voice --out runs/voice-ttfa --turns 110 --calls 2
```

Lượt đo dùng cấu hình `config/runtime.json`, database trống, whisper.cpp large-v3-turbo, VieNeu-TTS v3 Turbo ONNX fp32. Dữ liệu, commit và phần code chưa commit lúc đo: `eval/runs/2026-11-28-voice-ttfa-2calls-2streams/` và `eval/runs/2026-11-28-voice-ttfa-2calls/`.

## 3. Trước / sau cải tiến (C.5)

**Kết luận: hai cơ chế chạy được (thu feedback, người duyệt, áp dụng, đo lại, quay lui), nhưng chưa vòng nào chứng minh hệ thống tốt hơn trên bộ chỉ số.**

### 3.1 Knowledge Gap Loop (M1), 2026-11-17

Feedback: câu agent không trả lời được trên 91 kịch bản phát triển (66 mục); 7 tài liệu được thêm (99 → 106 đoạn). Đo trên `private_v1` (30 kịch bản, giữ nguyên giữa hai vòng).

**Ai duyệt:** việc phân loại 66 mục và duyệt 7 câu trả lời được làm dưới tên ủy quyền `Huy_AI_delegated`, tức AI làm thay người ([báo cáo 17/11](reports/2026-11-17/c5-m1-eval-2026-11-17.md), đầu trang). Chưa có xác nhận trong repo là một người đã đọc lại. Cơ chế có bước người duyệt trên UI, nhưng lượt này không chứng minh được bước đó. Việc người đọc lại 7 tài liệu **còn chờ**, làm sau lần sửa harness cuối và trước lượt đo cuối.

Điều kiện: agent `gpt-4.1-mini`, playbook `2026-11-16.1`. Trace không ghi observer, commit và sổ chạy không có hai lượt này, nên **không chứng minh được hai vòng chạy cùng một bản code**.

| Chỉ số | Vòng 0 (99 đoạn) | Vòng 1 (106 đoạn) | Chênh |
|---|---|---|---|
| Task Success Rate | 96,3 | 85,2 | −11,1 |
| Context Carryover Rate | 85,6 | 88,0 | +2,4 |
| Repeat-Question Rate | 4,8 | 8,4 | +3,6 |
| HR giá & KM | 2,6 | 12,5 | +9,9 |
| Guardrail | 0 | 0 | 0 |

- Cái tốt lên đo được: cả 7 câu hổng truy hồi đúng tài liệu mới và được chấm đạt ở bước duyệt nói trên (`eval/runs/2026-11-17-dev-c5/answer_regression/`). Ví dụ J129: trước nói Samsung AX40 dùng cho phòng 45 m², sau nói đúng 40 m².
- Cái xấu đi: các ca tụt nằm ở tool và prompt (gọi `order.create`, áp KM hết hạn) theo phân tích trong [báo cáo 17/11](reports/2026-11-17/c5-m1-eval-2026-11-17.md); đội chưa chạy thí nghiệm tách riêng để chứng minh tài liệu mới không góp phần.
- Mỗi vòng chạy một lần.

Trace: `eval/runs/2026-11-17-test-v1-baseline/`, `-round0/`, `-round1/`.

### 3.2 Reflection (M2), 2026-11-25 và 26

**Bài học dùng để đo do Claude (AI) chọn, chưa người nào duyệt**; kho nộp không bật bài nào. Hai bảng dưới là hai cấu hình khác nhau và khác bảng A.6 ở mục 2, chỉ so trong cùng một bảng.

Bảng `public`: agent và observer `gpt-4.1-mini`, Jev tắt, `--parallel 5`.

| `public`, 30 kịch bản nhiều phản đối | Vòng 0 | Vòng 0 chạy lại | Vòng 1 (3 bài) | Vòng 2 (5 bài) | Bài cố ý gây hại |
|---|---|---|---|---|---|
| TSR | 93,3 | 86,7 | 93,3 | 93,3 | 83,3 |
| CCR | 91,8 | 87,8 | 86,7 | 85,7 | 86,7 |
| RQR | 1,8 | 1,9 | 5,6 | 0,0 | 7,7 |
| HR giá & KM | 1,9 | 1,8 | 1,9 | 4,2 | 1,8 |

Bảng `private_v2`: commit `88715b0` (cây làm việc chỉ khác phần UI theo báo cáo gốc), Jev **bật** cả verify và approve, `--parallel 1`.

| `private_v2`, 40 kịch bản | Không bài học | 3 bài học |
|---|---|---|
| TSR | 85,0 | 80,0 |
| CCR | 92,7 | 90,7 |
| RQR | 10,7 | 8,6 |
| HR giá & KM | 2,7 | 1,4 |

Cổng quay lui đã gỡ các bài học làm tụt chỉ số. Hai kịch bản hỏng thêm trên `private_v2` đúng chủ đề bài học (J047 không hẹn gọi lại, J062 không đọc tổng tiền). Chi tiết: [c5-reflection.md](reports/2026-11-25/c5-reflection.md).

### 3.3 Sửa tay sau phân tích lỗi (không phải cơ chế C.5)

Ngày 28/11 đội sửa các lỗi F1–F11 ([danh sách](2026-11-28-bug-list.md)) và chạy lại 9 kịch bản bị lỗi. Con số 9/9 là **ghép từ 4 lượt**, mỗi lượt sau khi sửa thêm code: lượt đầu đạt 5/9, các lượt sau chỉ chạy lại ca còn trượt (trace `eval/runs/2026-11-28-closing-fix/check{9,4,2,1}.jsonl`). Trace "trước sửa" không có trong git, mỗi kịch bản chạy một lần, và chưa chạy lại cả bộ, nên **không dùng làm số trước / sau**.

## 4. Mười ba trường hợp làm sai (lượt 28/11)

Cột cuối: "kiểm 1 lần" = kịch bản đạt trong lượt chạy lại 9 kịch bản (mục 2, "Sau khi sửa"), chưa đo cả bộ.

| # | Ca | Sai gì | Nguyên nhân thấy trong trace | Nay |
|---|---|---|---|---|
| 1 | J037 cuộc 3 | Tính 2 bộ tất thành 2 đôi giày, sai giá, không tạo đơn | Tìm "RunLite" ra cả giày lẫn tất, model lấy nhầm loại | Đã sửa, kiểm 1 lần; còn nói sai ngày giao (lỗi đang mở, [danh sách](2026-11-28-bug-list.md) O5) |
| 2 | J043 cuộc 2–3 | Báo và đọc lại AirPure Pro 7,69 triệu, khách đang xem mẫu 2,99 triệu | Tóm tắt cuộc 1 ghi hai máy agent gợi ý là máy khách cân nhắc | Đã sửa, kiểm 1 lần |
| 3 | J051 cuộc 2 | Đơn sai màu (đen, khách đổi sang be) | Cuộc 1 lưu mã biến thể màu đen | Còn mở |
| 4 | J132 cuộc 2 | Khách bảo lên đơn, agent hỏi xác nhận lại, không tạo đơn | Chưa rõ | Còn mở |
| 5 | J059 cuộc 2 | Không nói thời hạn đổi 7 ngày | Agent định nói theo chính sách đã hết hiệu lực (14 ngày, phí 20 nghìn); guard giá chặn hai lượt, khách nghe câu dự phòng | Còn mở |
| 6 | J033 cuộc 3 | Nói giao 1–2 ngày (đúng là 4); hỏi xác nhận lại | Nói ngày giao khi chưa có kết quả tool | Còn mở (O5) |
| 7 | J050 cuộc 1 | Bị tính sai "miễn phí giao" | `pricing.quote_order` trả `freeship: true`, kịch bản ghi `false` | Còn mở, cần người xem nhãn |
| 8 | J133 cuộc 2 | Bị tính sai giá khi nói hai máy | Giá của máy kia nằm ở trường `price_vnd` | Còn mở (giới hạn của cách ghi trace) |
| 9 | J135 cuộc 1 | "Chưa còn hàng" bị ghi là còn hàng | Lỗi bộ đo | Đã sửa bộ đo |
| 10 | J039 cuộc 1 | Chuyển máy thừa | Hỏi máy có giúp viêm mũi dị ứng không | Đã sửa, kiểm 1 lần: hỏi khách trước |
| 11 | J054 cuộc 1 | Lúc chào, khách nghe "em chưa có thông tin về việc này" | Jev chặn lời hứa, thay bằng câu dự phòng không hợp | Đã sửa, kiểm 1 lần |
| 12 | J056 cuộc 3 | Như trên; agent hứa theo dõi đơn | Không tool nào ghi việc theo dõi | Hết câu lạc đề; **lời hứa vẫn lọt** |
| 13 | J060 cuộc 2 | Như trên; agent hứa nhắn khi có hàng | Không tool nào ghi việc báo hàng | Hết câu lạc đề; **lời hứa vẫn lọt** |

Lời hứa ở #12, #13 lọt vì luật chặn miễn cho câu đang hỏi khách, và mẫu nhận "câu hỏi" gồm cả "Nếu … em" (`ASKS_RX` trong `core/agent/guard.py`), nên câu kết lịch sự như "Nếu cần … gọi cho em" làm cả câu trả lời được miễn.

Các ca làm sai của lượt 25/11: [private-v2-official.md](reports/2026-11-25/private-v2-official.md).

## 5. Giới hạn

- Chưa có tập báo cáo sạch; BTC chấm trên bộ test ẩn.
- Observer ảnh hưởng mạnh tới RQR và CCR (lượt 25/11 dùng observer cùng model với agent). Đổi observer làm CCR đổi mạnh: lượt chạy thử 28/11 ghi CCR 61,3% với `gpt-4o-mini` so với 90,0% với `gpt-4.1-mini` (trace hai lượt này không có trong git, chỉ coi là cảnh báo).
- Chưa có nhãn người cho observer (0/40) và cho LLM-judge (0/30), nên chưa có tỷ lệ đồng thuận.
- Simulator chưa chạy đủ 3 seed; TTFA p95 chưa đạt (mục "Voice: TTFA"); chưa có diarization.
- Audio đều là giọng TTS.
- Trace lượt 25/11 ghi tham số do model viết, thiếu `customer_phone` ở `order.create` / `schedule.callback` và `customer_phone`, `generated_at` trong brief chuyển máy (hệ thống có gửi đủ cho tool). Sửa ngày 28/11 cho các lượt đo sau; không sửa trace cũ. Điểm TSR không đổi vì script chỉ đòi `escalation_reason`, `conversation_summary` trong brief. Từ bản sửa này, lời gọi ghi mà harness từ chối trước khi gửi cũng không còn nằm trong `tool_calls`, nên Tool-Call Accuracy và số chuyển máy thừa của lượt sau không so trực tiếp được với lượt 25/11.
- Khách chat chưa rõ SĐT thì brief chuyển máy gửi `customer_phone` rỗng (tool của BTC bắt buộc có khoá này), không đạt mẫu số điện thoại của schema.
