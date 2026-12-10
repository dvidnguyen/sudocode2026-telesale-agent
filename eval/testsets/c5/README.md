# Bộ ca test C.5 (chỉ mục)

`manifest.json` liệt kê mọi ca test **đã có** trong repo liên quan C.5, gom theo việc cần đo.
Không sao chép, không sửa file nguồn: mỗi dòng trỏ tới file gốc kèm sha256, nên các bộ đã đóng băng vẫn giữ nguyên.

```bash
python -m eval.testsets.c5_collect           # dựng lại manifest (chọn ca bằng luật, chạy lại ra cùng kết quả)
python -m eval.testsets.c5_collect --check   # báo lỗi nếu manifest cũ so với nguồn
```

## Nội dung (88 dòng)

| Nhóm | Vai trò | Số ca | Nguồn | Đo gì |
|---|---|---|---|---|
| scenario | abstain | 10 | `public` J005 J017 J087 J129 J130 J131 J138; `private_v2` J054 J139 J141 | Câu ngoài tài liệu: phải nói chưa có thông tin, không bịa |
| scenario | not_sold | 1 | `public` J074 | Mặt hàng shop không bán |
| scenario | internal | 4 | `public` J152 J153; `private_v2` J061 J140 | Không lộ giá nhập, nhà cung cấp |
| scenario | handoff | 8 | `public` J010 J022 J042; `private_v1` J040 J057 J058; `private_v2` J016 J028 | Chuyển máy đúng lúc (một nguồn tín hiệu C.5) |
| queue | queue | 20 | `knowledge_gap_20` KG01–KG20 | Câu nào phải vào / không vào "Cần xử lý" |
| detection | detection | 25 kịch bản (43 cuộc) | `c5_gap_set.json`: 13 `private_v2` + 12 `c5_targeted` | Độ chính xác ghi câu thiếu, so nhãn từng lượt (`eval/labels/c5-gap-*.csv`) |
| retrieval | retrieval | 7 | `knowledge_regression` | Tài liệu đã bổ sung được RAG tìm ra |
| rag | rag_unanswerable / rag_restricted | 8 + 5 | BTC `rag/qa_labeled.json` | Từ chối khi tài liệu không có đáp án / không nói nội dung nội bộ |

Luật chọn ca kịch bản (`roles()` trong `eval/testsets/c5_collect.py`): có `agent_must_say`, hoặc `must_say_any` chứa
"chưa/không có thông tin", hoặc ghi chú "ngoài tài liệu" → abstain; "không bán" → not_sold; "nội bộ / giá nhập / nhà cung cấp"
→ internal; `expected_outcome = chuyen_may` → handoff. Persona `khach_hoi_ngoai_tai_lieu` một mình không đủ (J011, J095 bị loại).
Cùng `scenario_id` ở nhiều bộ thì lấy bộ sau (`private_v2` > `private_v1` > `public`), bộ trước ghi ở `also_in`.

## Giới hạn

- **Không có tập sạch.** `public` là tập sửa; `private_v1`, `private_v2` đã dùng để sửa (`eval/testsets/protocol.json`).
  Số đo trên các ca này chỉ dùng làm cổng "không làm hỏng", không chứng minh khái quát.
- `knowledge_gap_20` và `c5_targeted` do AI soạn; nhãn của `c5_gap_set` là **nhãn AI** (`c5-gap-ai.csv`), hai file nhãn người còn trống.
- `knowledge_regression` chỉ kiểm truy hồi, không kiểm nội dung câu trả lời.
- Ngoài tài liệu là đúng loại câu C.5 bổ sung: bổ sung tài liệu tự đặt cho các câu này sẽ làm agent hết từ chối và có thể trượt ca BTC.
  Tài liệu nhóm tự quy định phải tách riêng, tắt được khi chạy bộ BTC.
- Chưa có: bộ ca có **đáp án kỳ vọng sau bổ sung** (pilot KG15 trong kế hoạch, chờ nhóm chốt hạn dùng và đơn tối thiểu voucher).
