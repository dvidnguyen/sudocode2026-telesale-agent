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

## Giới hạn

Tập `public` là tập sửa, không phải số chính thức. Observer cùng họ với agent vì DeepSeek hết số dư (kiểm 25/11). Vòng 0 / 1 chính thức trên `private_v2` chưa chạy.

```bash
python -m core.backoffice.improve.reflection reflect --trace eval/runs/2026-11-22-public-1b4/full.jsonl --synthetic-authorized --limit 60
HARNESS_LESSONS=eval/runs/2026-11-25-c5-reflection/lessons-set1.json .venv/bin/python run_eval.py --scenarios <thư mục 30 kịch bản> --config full --parallel 5 --out round1.jsonl
python -m core.backoffice.improve.reflection gate --before round0a.report.json --after round1.report.json
```

Trace, báo cáo từng vòng và bài học đã dùng: `eval/runs/2026-11-25-c5-reflection/`.
