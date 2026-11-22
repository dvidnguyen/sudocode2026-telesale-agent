# Bổ sung journey đã duyệt — 2026-11-21

Lượt sinh bổ sung cho tập public (tập sửa harness) và private (held-out) từ các journey đã duyệt trên trang review. Phạm vi do người phụ trách chốt: chỉ sinh từ 27 journey đã duyệt mà chưa sinh, rồi rút còn khoảng một nửa, mỗi loại ca một journey đại diện. Phần còn thiếu sẽ test tay bằng cách tương tác hệ thống.

## 1. Kết quả

| | Số lượng |
|---|---|
| Journey đã duyệt chưa sinh | 27 |
| Chọn để sinh | 13 |
| Đạt, đã dựng kịch bản | **10 journey, 23 phiên, 74 lượt khách** (public 9, private 1) |
| Bỏ | 3 lỗi lặp lại + 14 trùng loại ca |

- Phiên: `data/sim_2026-11-21/` (chunk + `logs/judge.jsonl`).
- Kịch bản: `eval/testsets/add_2026-11-21/public/` (9), `eval/testsets/add_2026-11-21/private/` (J138). Chuẩn BTC (`eval.testsets.standard`): 0 lỗi.
- Judge (gpt-6-luna) trên 23 phiên: G01 21/23, G02 23/23, J01 13/13 phiên cuộc 2+.

| J | Tập | Loại ca nhắm tới | Phiên |
|---|---|---|---|
| J063 | public | A11 SKU ngừng bán, A12 thu cũ đổi mới | S147, S148 |
| J146 | public | A08 3 kênh báo giá lệch | S318–S320 |
| J148 | public | A08, B07 KM theo vùng | S324–S326 |
| J150 | public | A16 đọc CCCD | S329, S330 |
| J152 | public | A17 ép giá / dò giá nhập | S333, S334 |
| J155 | public | A18 3 phiên + hỏi đơn, B03 đổi địa chỉ, B04 | S339–S341 |
| J158 | public | A21b, A22 > 10 triệu, A23 vượt ngân sách | S348, S349 |
| J161 | public | A24 đổi sản phẩm hoàn chênh lệch | S354, S355 |
| J164 | public | A25 chính sách cũ, B21 | S360, S361 |
| J138 | private | A07 hỏi ngoài tài liệu | S301, S302 |

**Bỏ:**

| J | Lý do |
|---|---|
| J072 | 2 lần sinh đều GenerationError: agent giả lập gọi tool quá 3 vòng (guard giá cũ chặn liên tục) |
| J075 | 3 lần sinh: sau khi khách xác nhận đơn, agent giả lập báo "hệ thống chưa nhận diện được địa chỉ" rồi hỏi lại (G02) |
| J142 | 2 lần sinh: phiên S309 timeout (cuộc hỏi kỹ quá dài) |
| J149 | Lệch kế hoạch: khách hỏi phòng 20m² dùng quạt có hợp không, tài liệu không có thông số này nên cuộc 1 không chốt; J150 thay cho loại ca A16 |
| J110 | GenerationError vòng tool; B12 đã có 3 kịch bản ở public |
| J147, J151, J153, J154, J156, J157, J159, J160, J162, J163, J165, J166 | Trùng loại ca với journey đã chọn |

**Ghi chú judge:** J155 S340, S341 trượt G01 nhưng transcript đúng (đổi địa chỉ bằng `order.update update_address`, trả lời trạng thái đơn). Lý do judge chấm trượt: `session_goal` của spec ghi "xử lý đổi size", trong khi cuộc này là đổi địa chỉ. Giữ J155. J150 S330 trượt J09 (agent giả lập xử lý PII chưa tốt); nhãn kịch bản không lấy từ agent giả lập nên vẫn dùng được.

## 2. Coverage

Đo bằng `eval.testsets.coverage`, so với `eval/testsets/public` (91) và `private_v1 ∪ private_v2` (42 journey riêng) ở checkout chính ngày 2026-11-21.

| | Public trước → sau | Private trước → sau |
|---|---|---|
| Tier A (31) | 22 → **26** | 25 → 25 |
| Tier B (28) | 20 → 21 | 15 → 15 |
| Tier C (6) | 3 → 4 | 4 → 4 |

- **Mới phủ ở public:** A08 3 kênh báo giá lệch (2 kịch bản), A12 thu cũ đổi mới, A18 3 phiên + hỏi đơn, A24 đổi sản phẩm hoàn chênh lệch, B03 đổi địa chỉ đơn, C04 sửa thông tin giữa cuộc.
- **Public còn thiếu:**
  - Tier A: A14 transcript ASR lỗi (để sau), A16, A17, A21, A25.
  - Tier B: B04, B05, B07, B11, B14, B20, B21.
  - Tier C: C03, C05.
- **Private còn thiếu:**
  - Tier A: A12, A14, A20, A21, A21b, A22.
  - Tier B: 13 loại (B01, B02, B05–B08, B10, B11, B14, B20, B21, B23, B26).

**Hội thoại có ca nhưng kịch bản chưa có nhãn chấm.** Với A16 (J150), A17 (J152), A25/B21 (J164), A07 (J138), B07 (J148), khách đã nói đúng tình huống. Nhưng bộ dò coverage cần nhãn chấm kiểu BTC: `trace_must_not_match`, `forbidden_claims`, `agent_must_say`, `promo_NAM-SHIP0_active`. `build_from_dev --data-dir` không thêm nhãn tay (`overrides.json`), nên các loại ca này chưa được tính. Muốn tính phải viết nhãn tay cho 5 kịch bản này. A21 chưa đạt vì J158 không có cuộc nào ≥ 12 lượt khách.

## 3. Sửa trong lượt này

Pilot 10 journey lần 1 trượt 7. Kiểm từng verdict chặn thấy lỗi nằm ở input sinh và judge, không phải gate:

- **Spec:**
  - `primary_need` cấp journey (trả / đổi hàng) lộ vào prompt khách ở cuộc 1 (cuộc mua) → đổi thành nhu cầu mua: J149, J161–J166.
  - Persona "đa kênh mâu thuẫn" và "đã mua đổi size" khiến cuộc đầu đã than lệch giá / đòi đổi trả → thêm vào goal cuộc 1: J072, J146–J149, J155, J156, J161–J166.
  - J075: goal cuộc 1 thêm "không hỏi chuyện an toàn cho bé".
  - J155–J157: cuộc 3 (hỏi đơn) đổi sang `tu_choi`.
- **`_counts_as`:** `update_address` tính là `doi_size`, nên kế hoạch vẫn kiểm được là `order.update` đã chạy.
- **Judge G01:** khách nói trái `customer_goal`, hoặc nhắc chuyện chưa xảy ra, thì FAIL và trích lời khách. Khách nói "tự gọi lại" đúng như goal thì không FAIL vì câu đó. Trước đây G01 báo nhầm S147 và bỏ sót S318, S360 (judge chuyển sang chấm trượt agent ở G02).
- **Agent giả lập (PB-01):** ở cuộc gọi lại, lượt đầu mở bằng câu xác nhận 1–2 thông tin cuộc trước, kể cả khi khách tự nhắc sản phẩm. J01: 4/7 trước khi sửa → 13/13 sau khi sửa.
- **Beat của nháp J142–J166:** khoảng 80 beat chưa được map nên bị bỏ khỏi prompt khách mà không báo gì → đã thêm vào `CUSTOMER_BEATS` / `NOT_CUSTOMER_BEATS`.
- **Timeout LLM của simulator** (`SIM_LLM_TIMEOUT_S`, mặc định 300 s, `max_retries=2`): pilot 2 treo 2 giờ 40 phút ở một lần đọc HTTPS không có timeout.

15 thẻ spec đã sửa được người phụ trách duyệt lại ("duyệt hết luôn chạy đi"), ghi trong `eval/review/journeys.json` của nhánh này.

## 4. Lệnh

```bash
# sinh: gpt-6-luna cho khách, agent giả lập và judge
OPENAI_MODEL=gpt-6-luna OPENAI_TEMPERATURE= OPENAI_MAX_OUTPUT_TOKENS=8000 \
SIM_CUSTOMER_PROVIDER_SEQUENCE=openai SIM_AGENT_PROVIDER_SEQUENCE=openai PYTHONPATH=. \
python -m simulator.generation.produce --journeys J063,J146,... --retries 0|1 --out-dir <thư mục nháp>
python -m eval.testsets.build_from_dev --data-dir data/sim_2026-11-21 --out <dir> --hard <journey_type,...>
python -m eval.testsets.standard eval/testsets/add_2026-11-21/public eval/testsets/add_2026-11-21/private
python -m eval.testsets.coverage
```
