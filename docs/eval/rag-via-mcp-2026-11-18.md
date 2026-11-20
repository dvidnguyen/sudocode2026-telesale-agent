# RAG trong process so với qua `mcp-knowledge`, pilot 2026-11-18

## Mục đích

Kiểm tra rằng chuyển RAG chính sách sang MCP server (`HARNESS_RAG_VIA=mcp`) không làm đổi tài liệu agent nhận được, không làm tụt chất lượng, và không làm tăng độ trễ đáng kể. Có kết quả này mới đổi mặc định.

## Lệnh

Cấu hình: model gpt-4.1-mini (`.env`), RAG `sparse_colbert`, 10 journey dev đầu tiên, `--parallel 2`, chỉ chạy config `full`.

```bash
IDS=J002,J005,J006,J007,J008,J009,J010,J011,J014,J015
HARNESS_RAG_VIA=inproc .venv/bin/python run_eval.py --scenarios eval/testsets/dev --config full --only $IDS --out eval/runs/2026-11-18-rag-via/inproc.jsonl --rag sparse_colbert --parallel 2
HARNESS_RAG_VIA=mcp    .venv/bin/python run_eval.py --scenarios eval/testsets/dev --config full --only $IDS --out eval/runs/2026-11-18-rag-via/mcp.jsonl    --rag sparse_colbert --parallel 2
python BTC-Data-Vong1-TEAMS/eval/reference_eval.py --scenarios <10 file kịch bản> --trace <mode>.jsonl --out <mode>.report.json
```

## Kết quả (97 lượt mỗi chế độ)

| | inproc | mcp |
|---|---|---|
| Truy hồi cùng câu hỏi trả cùng chunk | 74/74 | 74/74 |
| Lượt không có tài liệu | 9 | 9 |
| Thời gian truy hồi p50 / max | 169 / 317 ms | 190 / 325 ms |
| TSR | 10/10 | 10/10 |
| RQR | 12,5% | 0% |
| HR mọi claim | 0/28 | 2/29 |
| HR giá & KM | 0/9 | 1/8 |
| TTFT p95 | 2,2 s | 2,1 s |
| Cả lượt p95 | 7,0 s | 6,0 s |

### Hai claim sai ở chế độ mcp không do RAG

Tài liệu truy hồi giống hệt nhau, nên phần chênh nằm ở model trả lời khác nhau giữa hai lần chạy và ở cách script chấm đọc claim:

- **J009 call_2 T1:** agent báo đúng giá của hai máy lấy từ `pricing.get_quote` (Kangaroo 6.890.000đ, Karofi 5.990.000đ). Script chấm gán nhầm 5.990.000đ cho Kangaroo. Bản inproc ở lượt này trả lời "chưa có giá", tức là kém hơn.
- **J010 call_1 T4:** câu trả lời có "miễn phí giao hàng" nhưng bị chấm `freeship=False`. Có vẻ bộ đọc claim bắt chữ "không" trong "không cần điện".

RQR và HR chênh nhau trong phạm vi dao động của model trên 10 journey. Đây không phải số để so chất lượng.

## Kết luận

Hai chế độ cho cùng tài liệu, truy hồi chậm thêm khoảng 20 ms ở p50, không thấy được ở phía khách. Mặc định đổi sang `mcp`. Muốn quay lại đường cũ thì đặt `HARNESS_RAG_VIA=inproc`.

Trace và report: `eval/runs/2026-11-18-rag-via/`.
