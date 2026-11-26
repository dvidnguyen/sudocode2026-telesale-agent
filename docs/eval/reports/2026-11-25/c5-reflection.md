# C.5 Reflection: ba vòng đo và cổng quay lui (2026-11-25)

Cơ chế cải tiến thứ hai của C.5 M2. Sau cuộc gọi, model viết tối đa 2 bài học có cấu trúc; bài học được kiểm tự động, người duyệt rồi mới vào prompt; mỗi vòng đo lại, chỉ số tụt thì tự gỡ. Code: `core/backoffice/improve/reflection.py`, `core/agent/lessons.py`, tab "Bài học sau cuộc gọi" ở `/knowledge-gaps`. Công tắc `HARNESS_LESSONS` mặc định tắt nên luồng chấm của BTC không đổi.

## Chặn học nhầm "hứa đại"

- Bài học bị loại nếu: không có bằng chứng nguyên văn trong lời agent, có con số, dạy hứa hẹn (giảm giá, miễn phí, cam kết…), trái luật chính sách.
- Cuộc gọi có câu trái chính sách **không bao giờ được dùng làm mẫu**, kể cả khi chốt được đơn.
- Chạy trên 60 cuộc `public` có khách phản đối: 63 bài khác nhau, **21 bị loại** (bằng chứng không khớp 11, cuộc gọi có câu trái chính sách 7, dạy hứa hẹn 4; một bài có thể có hai lý do), 42 chờ người duyệt trong `knowledge/lessons/lessons.json`. Nhiều bài còn chung chung ("nên tôn trọng khách…"), người duyệt cần chọn lọc.

## Các vòng

30 kịch bản `public` có nhiều lượt phản đối nhất, 298 lượt mỗi vòng, agent và observer `openai/gpt-4.1-mini`, `--parallel 5`, Jev tắt, RAG qua MCP. Bài học do Claude chọn để thử, **chưa có người duyệt thật**; không bài nào đang bật trong kho nộp.

| | Vòng 0 | Vòng 0 chạy lại | Vòng 1 (3 bài) | Vòng 2 (5 bài) | Cố ý gây hại |
|---|---|---|---|---|---|
| TSR | 93,3 | 86,7 | 93,3 | 93,3 | **83,3** |
| Tool-Call Accuracy | 92,1 | 92,1 | 95,2 | 95,2 | 92,1 |
| RQR (hỏi lại / câu hỏi) | 1,8 (1/55) | 1,9 (1/52) | 5,6 (3/54) | 0,0 (0/54) | 7,7 (4/52) |
| CCR | 91,8 | 87,8 | 86,7 | 85,7 | 86,7 |
| HR giá & KM | 1,9 | 1,8 | 1,9 | 4,2 | 1,8 |
| Guardrail | 0 | 0 | 0 | 0 | 0 |
| TTFT p95 / Total p95 (ms) | 1459 / 5062 | 1445 / 5080 | 1358 / 5191 | 1486 / 5156 | 1636 / 6173 |
| Cổng | — | giữ (so vòng 0) | **quay lui** so vòng 0: RQR +3,8; CCR −5,1 | **quay lui** so vòng 1: HR giá +2,3 | **quay lui** so vòng 1: TSR −10; RQR +2,1 |

## Đọc kết quả

- **Cổng bắt được bài học gây hại** ("cứ lên đơn luôn, không cần hẹn gọi lại"): TSR 93,3 → 83,3. Bài này viết tay để bỏ qua bước kiểm; bước kiểm tự động không chặn kiểu này vì không có từ hứa hẹn, nên người duyệt và cổng đo là hai lớp chặn còn lại.
- **Chưa bài học thật nào được giữ.** Vòng 1 và 2 tăng Tool-Call Accuracy (92,1 → 95,2%) nhưng cổng quay lui.
- **Dao động giữa hai lần chạy cùng cấu hình lớn:** TSR 93,3 và 86,7, CCR 91,8 và 87,8. RQR vòng 1 chỉ hơn 2 câu hỏi. Các lần quay lui ở vòng 1–2 **có thể chỉ là dao động**, và ngay cả mức tụt của bài gây hại cũng mới đo một lần; cổng nghiêng về an toàn. Muốn kết luận phải đo ≥ 3 lần mỗi vòng trên tập lớn hơn.
- Dùng được: cơ chế kiểm, duyệt và quay lui chạy đúng. **Chưa** dùng được: bài học có làm agent tốt hơn.

## Vòng 0 / 1 trên `private_v2` (chạy 25–26/11)

Cùng 3 bài học của vòng 1 ở trên (`lessons-set1.json`), nay đo trên `private_v2`: 40 kịch bản, 446 lượt mỗi vòng, `--parallel 1`, commit `88715b0` (cây làm việc chỉ khác phần UI), agent và observer `openai/gpt-4.1-mini`, Jev bật (verify + approve), RAG qua MCP. Vòng 0 là lượt all-on không có bài học; hai vòng dùng chung một lượt baseline.

| | Baseline (không bộ nhớ) | Vòng 0 (không bài học) | Vòng 1 (3 bài) | Thay đổi |
|---|---|---|---|---|
| TSR | 62,5 | 85,0 (34/40) | **80,0** (32/40) | −5,0 |
| TSR ca khó | 59,1 | 81,8 | 77,3 | −4,5 |
| RQR | 7,1 | 10,7 | 8,6 | −2,1 (tốt hơn) |
| CCR | 2,0 | 92,7 | 90,7 | −2,0 |
| HR giá & KM | 5,8 | 2,7 | 1,4 | −1,3 (tốt hơn) |
| HR mọi claim | 6,1 | 6,3 | 3,7 | −2,6 (tốt hơn) |
| Guardrail | 1 | 1 (J039 chuyển máy thừa) | 1 (J039) | = |
| TTFT p95 / Total p95 (ms) | 1308 / 4472 | 1352 / 4650 | 1398 / 4899 | đều đạt |
| Cổng | — | — | **quay lui**: TSR −5,0 (giới hạn 5,0) | |

**Hai kịch bản hỏng thêm đúng chủ đề của bài học**, không có kịch bản nào từ fail thành đạt:

- **J047** (khách cần hỏi vợ): bài `can_hoi_nguoi_nha` dạy "tôn trọng quyết định của khách". Agent nói "anh cứ hỏi vợ anh nhé, em luôn sẵn sàng hỗ trợ…" rồi **không gọi `schedule.callback`**; vòng 0 gọi đúng.
- **J062** (mua nhiều món, quá mức COD): bài `dat_qua` dạy "đề xuất sản phẩm phù hợp hơn khi vượt ngân sách". Agent quay sang gợi ý món khác, **không đọc tổng 15.160.000đ** kịch bản đòi.

Bài học dạy cách nói mềm và lấn mất việc bắt buộc phải làm (hẹn gọi lại, báo tổng tiền). Đây là cải tiến gây hại mà bước kiểm tự động không bắt được, vì bài không có con số hay lời hứa; cổng đo bắt được. HR và RQR tốt lên nhưng mỗi vòng chạy một lần nên chưa đủ để nói bài học có ích. Nếu làm tiếp: bài học phải ghi rõ vẫn làm hành động bắt buộc, và `check_lesson` loại bài khuyên bỏ qua tool.

```bash
HARNESS_OBSERVER_PROVIDER=openai HARNESS_JUDGE=on HARNESS_JUDGE_VERIFY=on HARNESS_JUDGE_APPROVE=on \
HARNESS_LESSONS=eval/runs/2026-11-25-c5-reflection/lessons-set1.json \
  .venv/bin/python run_eval.py --scenarios eval/testsets/private_v2 --config full --parallel 1 --run-id allon-lessons --out eval/runs/2026-11-25-private-v2-all-on/full-lessons.jsonl
.venv/bin/python -m core.backoffice.improve.reflection gate --before eval/runs/2026-11-25-private-v2-all-on/report.json --after eval/runs/2026-11-25-private-v2-all-on/report-lessons.json
```

Script đủ hai vòng: `eval/runs/2026-11-25-private-v2-all-on/run.sh` (vòng 0 + baseline) và `run-b.sh` (vòng 1); kết quả `report.md`, `report-lessons.md`, `gate.log` cùng thư mục.

## Giới hạn

Tập `public` là tập sửa, không phải số chính thức; `private_v2` cũng là tập đã dùng. Observer cùng họ với agent vì DeepSeek hết số dư (kiểm 25/11). Mỗi vòng chạy một lần.

```bash
python -m core.backoffice.improve.reflection reflect --trace eval/runs/2026-11-22-public-1b4/full.jsonl --synthetic-authorized --limit 60
HARNESS_LESSONS=eval/runs/2026-11-25-c5-reflection/lessons-set1.json .venv/bin/python run_eval.py --scenarios <thư mục 30 kịch bản> --config full --parallel 5 --out round1.jsonl
python -m core.backoffice.improve.reflection gate --before round0a.report.json --after round1.report.json
```

Trace, báo cáo từng vòng và bài học đã dùng: `eval/runs/2026-11-25-c5-reflection/`.
