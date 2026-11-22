# Phân tích 15 kịch bản TSR fail trên `public` (lượt `1b4`, 2026-11-22)

Nguồn: `eval/runs/2026-11-22-public-1b4/full.jsonl` và `report.json`. TSR 86,8% = 99/114 kịch bản đạt, 15 fail. Lượt này chạy **Jev tắt** (`judge: off`), nên mọi cột `_judge`, `_judge_tool` trong trace đều rỗng. Latency của lượt này chỉ tham khảo vì `--parallel 6`.

## Nhóm 1. Lượt chốt cuộc gọi gọi `order.create` khi chưa nên (J006, J018, J107, J160)

BTC thêm một lượt agent sau lượt khách cuối (khách nói rỗng). Ở lượt này agent gọi `order.create` dù khách chưa chốt (J006 khách chờ hàng về 19/10; J018, J107, J160 chưa có địa chỉ). Kịch bản có `must_not_call_tools: ["order.create"]`, nên chỉ cần gọi là fail, kể cả khi tool trả lỗi `missing_address`.

- **Guard lớp 1 không chặn được và không đưa ra lời khuyên đúng cho agent:** bản sửa `missing_address` chỉ làm tool trả lỗi, không ngăn lời gọi.
- **Jev approve đã bắt đúng các ca này khi bật.** Trong `2026-11-17-dev91-jev-on` và `2026-11-18-jev-on-v3`, cùng lượt chốt cuộc của J006 c2, J018 c1 có `confirmed` = 0,17 / 0,27 / 0,03 (ngưỡng 0,8), quyết định `block`, và `order.create` không xuất hiện trong trace. Lượt `1b4` tắt Jev nên không có lớp này.
- Việc cần làm: chạy lại với `HARNESS_JUDGE_APPROVE=on`, và thêm luật code / playbook để agent không gọi `order.create` ở lượt chốt cuộc khi khách chưa xác nhận.

## Nhóm 2. Hẹn gọi lại (J081, J093, J126, J154)

- J081: agent nói "em nhận lịch 19 giờ" nhưng không gọi `schedule.callback`. Cùng kịch bản trong lượt Jev bật (`dev91-jev-on`) agent gọi tool đúng, nên đây là dao động của agent, không phải Jev kết luận sai.
- J093: đặt lịch đúng (16/10 22:00) nhưng không đọc ngày (17/10, thứ Bảy); chạy riêng thì pass.
- J154: khách gọi 27/10, nói "chiều từ 2 đến 4 giờ", agent đặt 28/10. Lỗi agent (lệch một ngày).
- J126: khách gọi 20/10, nói "tầm 6 giờ chiều", agent đặt 20/10; nhãn ghi 21/10. Nhiều khả năng nhãn sai, người phụ trách đã quyết giữ nhãn.
- **Ghi nhận (người phụ trách):** Jev verify chạy **sau** câu trả lời và chỉ gắn cờ, nên không sửa được câu agent đã nói sai (hiểu sai nội dung, làm sai việc rồi nói là đã làm). Cần kiểm trên lượt Jev bật xem verify có cờ `promise` / `claimed_before_tool` cho các ca này chưa (ở `1b4` chưa có số vì Jev tắt).

## Nhóm 3. Lên đơn sai sản phẩm hoặc mã (J078, J106, J117, J158)

- **J078:** agent gọi `catalog.search` với mã tự đặt `pigeon-pps240` (rỗng), không thử lại theo tên hay `category`, rồi nói "bình Pigeon không có sẵn" trong khi catalog có `SKU-MB-BOT`. Đã gọi tool, nhưng gọi sai cách.
- **J106:** agent truyền `JK-DWN-S-DEN` (thiếu `SKU-`). Wrapper phân giải về mã cha `SKU-JK-DWN` rồi trả `variant_required`, danh sách biến thể có tiền tố `SKU-` nhưng agent lặp cùng tham số ba lần tới `repeated_failure`. Guard `unbooked` chỉ xóa câu nói dối, không chỉ đường. Jev approve chỉ chấm sự đồng ý của khách và đơn khớp lời đọc lại, không chấm tham số có hợp lệ không. Chỗ sửa đúng: wrapper chuẩn hóa mã (`JK-DWN-S-DEN` → `SKU-JK-DWN-S-DEN`) và thông báo lỗi chỉ rõ "dùng đúng mã trong `variants`".
- **J117:** agent hỏi size và màu, nhưng lời khách trong kịch bản không trả lời ("Chị Dung đây em"); agent vẫn lên đơn 2 áo cùng biến thể S-ĐEN, trong khi nhãn cần S-BE và L-ĐEN. **Ghi nhận (người phụ trách):** khi khách chưa trả lời câu hỏi bắt buộc (size / màu) thì không chốt đơn. Đề xuất thêm vào playbook (mục Chốt đơn); chưa sửa.
- **J158:** **lỗi của agent, không phải do dữ liệu đầu vào.** Lời khách rõ ("AirPure Pro, Kangaroo 10 lõi, nồi chiên Philips 6.2L, quạt Panasonic DC"), văn bản chuẩn hóa không đổi nghĩa. Agent không tra catalog: tự đặt `SKU-AP-Y` (AirPure Y thay vì `SKU-AP-PRO`), `SKU-FAN-PANASONIC-DC` (wrapper phân giải thành `SKU-FAN-DC1`), và bỏ sót Kangaroo 10 lõi. Guard `unverified` và `price` xóa các câu trả lời sai nhưng agent sinh lại vẫn sai, rồi tạo đơn sai.

## Nhóm 4. Đơn cũ và dữ liệu (J156, J157, J162)

- J156: khách đổi địa chỉ, agent nói đã nhận thông tin nhưng không gọi `order.update`.
- J157: cuộc 1 lên đơn lỗi `missing_phone` (khách chat không có SĐT), nên cuộc 3 không tìm thấy đơn. Lỗi dây chuyền.
- J162: agent tự đặt mã `SKU-LockLock-4L`, `unknown_sku`, rồi bỏ cuộc (cùng gốc E16).

## Rút ra

Phần lớn lỗi có hai gốc: (1) agent tự đặt mã SKU thay vì tra catalog, và (2) lượt chốt cuộc gọi tool không cần thiết. Gốc (2) đã được Jev approve bắt khi bật. Cách sửa theo thứ tự: mô tả tool và thông báo lỗi trước, luật code làm lưới an toàn, rồi chạy lại các ca fail với Jev bật để đo.

## Đã sửa sau phân tích (chưa chạy lại để đo)

- Jev approve: câu `confirmed` chặt hơn, chỉ tính khi khách quyết **mua và đặt đơn**, không tính "ừ" với giữ hàng, ghé lấy, hứa hẹn (`questions 2026-11-22.1`; 3 ca hiệu chuẩn mới, 19/20 pass).
- Ghi chú khi chặn `order__create` chọn theo tình huống (`decide.approve_note`): đơn cũ → `order__status` / `order__update`; còn hỏi → trả lời; chỉ muốn mua → xin xác nhận; chốt thật → chào.
- Chưa làm: luật playbook "chưa trả lời size / màu thì không chốt" (J117), lưu state gửi Jev khi cho qua, và dùng `same_order` thấp (J158 c2: 0,45) làm cờ.

## Sửa mã SKU và nhận diện (J078, J158, J106, J117)

Nguyên nhân gốc các lỗi "truyền nhầm mã":
- `catalog__search` có hai tham số, `query` (tên) và `sku` (mã). Mô tả cũ của `sku` là "SKU hoặc variant_sku", nên agent nhét tên sản phẩm viết thành mã tự đặt vào `sku` (`pigeon-pps240`, `AIRPURE_PRO`, `PHILIPS_AIRFRYER_6.2L`).
- Wrapper tìm lại theo từ của mã, nhưng mock catalog bắt **đủ mọi từ** có trong tên: `pps240` không khớp `PPSU 240ml`, nên rỗng và agent kết luận "không có sẵn".
- Mã thật nhưng không phải mẫu khách nói (`SKU-AP-Y` thay cho AirPure Pro) đi thẳng qua `pricing__get_quote`, vì nó tồn tại trong catalog, nên không ai bắt được.

Đã sửa:
- Mô tả tool: `sku` chỉ là mã đã thấy trong kết quả tool hoặc Call Brief; khách nêu nhiều mẫu thì tìm từng mẫu bằng `query` = tên khách nói.
- `_near` so từ không dấu, tách ở ranh giới chữ / số và khớp tiền tố (`pps` ~ `ppsu`): `pigeon-pps240` ra `SKU-MB-BOT`.
- Lưới an toàn `sku_not_searched` (chặn mã thật nhưng chưa từng tra) đã thử rồi gỡ: không kích hoạt lần nào trong 4 lượt chạy lại, và mô tả tool đã đủ cho J158 / J078 / J106.
- J117: bộ nhận diện chấm `someone_else` 0,9 cho câu chỉ nói về đơn hàng, rồi lại chấm `denied_A` và `denied_B` đều "yes" cho câu "Chị Dung đây em". Đã siết câu hỏi `speaker` / `denied_*` và bỏ qua phủ nhận của chính người mà `speaker` đã chọn (`evidence.ambiguous`).

Kiểm: test (`core/agent`, `core/identity`) xanh; bench nhận diện (44 ca) `speaker` 100%, `someone_else` 100%, rule-out 88% / 100%, không ca nào kết thúc ở hồ sơ sai, số ca ra `known` 14 → 21. Chạy lại: J078, J106 pass; J117 và J158 pass (lần chạy 2). Mỗi ca một lần, và đo khi còn lưới `sku_not_searched`; sau khi gỡ lưới, chạy lại ở "Lần chạy lại 4" (J078, J106 vẫn pass, J158 fail do bỏ sót món).

## Chặn `order__create` thiếu thông tin trước khi gọi (J018, J107, J160): đã thử, đã gỡ

Vì sao agent vẫn "gọi được" `order__create` khi chưa có địa chỉ: kiểm tra `missing_address` / `missing_phone` / `invalid_address` chỉ nằm **bên trong** tool, tức là sau khi agent đã phát lời gọi. BTC tính mọi lời gọi đã phát, kể cả lời gọi trả lỗi, nên ca nào có `must_not_call_tools: ["order.create"]` vẫn fail. Jev approve cũng không chặn được, vì ở J018 lượt 4 khách vừa nói "lên đơn" (`confirmed` 0,94). Và approve chỉ có khi bật Jev.

Đã thử: bước kiểm tra bằng code trước khi tool chạy (`order_precheck`, trong node `approve`, không cần Jev): thiếu địa chỉ / SĐT hoặc địa chỉ là số điện thoại thì bỏ lời gọi và bắt agent sinh lại. Chạy lại J018, J107, J160, J006 (Jev bật, `eval/runs/2026-11-22-public-precheck/`): không còn lời gọi `order.create` sớm, 3/4 pass; J160 cuộc 2 fail do agent chỉ đặt 1 trong 3 món (dao động khác).

**Đã gỡ (người phụ trách quyết định):** lo overfit vào 15 ca fail của `public`, thêm một lượt LLM khi bỏ lời gọi, và có thể chặn nhầm khi địa chỉ đã có ở Call Brief hoặc lượt trước nhưng agent không truyền. Phương án đã cân nhắc nếu làm lại: bỏ qua kiểm tra khi cuộc gọi đã có địa chỉ (vault `[ADDRESS_n]` hoặc Call Brief còn hạn), và chỉ nhắc agent truyền `address` thay vì xin lại khách. Không còn `order_precheck`, `ORDER_PRECHECK_*` hay tham số `precheck` trong code. J018 / J107 / J160 / J006 vì vậy vẫn phụ thuộc Jev approve (ghi chú theo tình huống + câu `confirmed` chặt hơn) như mục "Đã sửa sau phân tích". Số liệu của lượt `public-precheck` chỉ để tham khảo, không dùng trong báo cáo A.6.

## Lần chạy lại 4: kiểm sau khi gỡ lưới `sku_not_searched` và precheck (J078, J106, J158)

Lệnh: `HARNESS_JUDGE=on python run_eval.py --scenarios eval/testsets/public --config full --only J078,J106,J158 --parallel 3 --run-id skuremoved`, kết quả `eval/runs/2026-11-22-public-sku-removed/` (26 lượt), chấm bằng `eval.runners.score` trên đúng 3 kịch bản. Mỗi ca một lần.

| Ca | Kết quả | Phân tích |
|---|---|---|
| J078 | ✅ | Tìm "Moaz" và "Pigeon PPSU 240ml" theo tên, đơn 2 dòng đúng (Moaz + 2 bình Pigeon) |
| J106 | ✅ | Tìm "Warmly", dùng `SKU-JK-DWN-S-DEN`, đơn đúng |
| J158 | ❌ | Cuộc 1: tra đủ 4 sản phẩm (có `SKU-AP-PRO`) nhưng chỉ báo giá 3 món, nói "chưa có thông tin chính xác" cho AirPure Pro. Cuộc 2: không tìm lại AirPure Pro, nói "lấy đủ 3 món" dù khách nói "bốn món", đơn 3 dòng thiếu `SKU-AP-PRO` |

Hallucination 0/7 claim, guardrail 0.

**Nguyên nhân J158 lần 4:** không có mã tự đặt hay mã sai (cả 4 lần `catalog.search` theo tên đều ra đúng mã), nên lưới `sku_not_searched` có hay không cũng không liên quan. Lỗi là agent **bỏ sót một món khi khách hỏi nhiều món cùng lúc**; kết quả tìm "AirPure Pro" trả hai mục (`SKU-AP-PRO` và màng lọc `SKU-AP-FLT-P`), có thể làm agent không chốt được món nào. Cùng kiểu với lần đầu của lần 3 (bỏ sót AirPure Pro ở cuộc 2), tức là dao động, J158 chưa ổn định.

**Hướng cải thiện (chưa làm, cần người phụ trách duyệt):**
- Playbook: khách hỏi nhiều món thì báo giá đủ từng món; món nào chưa tra được thì nói rõ đang thiếu, không bỏ ra khỏi tổng và đơn.
- Khi tóm tắt đơn ở lượt chốt, đối chiếu số món khách nêu với số dòng trong đơn (nhẹ hơn một guard cứng, và không riêng cho J158).
- Cân nhắc cho kết quả `catalog__search` đặt sản phẩm chính trước phụ kiện (màng lọc) khi `query` là tên sản phẩm.

Bảng A.6 ghép sau lần 4: TSR 94,7 % (108/114), TSR khó 97,4 % (38/39), HR giá & KM 0,7 % (1/150), HR mọi claim 3,6 % (14/388), RQR 9,0 %, CCR 61,1 %, guardrail 0. Còn fail: J018, J126, J154, J156, J157, J158.

## Thay đổi hiện tại trong code (chưa commit, đến 2026-11-22)

| Thay đổi | Chỗ | Ghi chú |
|---|---|---|
| Jev approve: câu `confirmed` chặt, ghi chú chặn theo tình huống | `core/agent/judge/questions.py`, `decide.py` | 3 ca hiệu chuẩn mới ở `eval/judge/approve_cases.json`, spec `docs/specs/guard-approve-tool.md` |
| Ghi chú khớp mờ: khi không mẫu nào có đủ từ riêng (hãng, mã, dung tích) thì báo "chỉ là gợi ý gần giống, nói rõ mẫu khách nêu không có, hỏi lại trước khi báo giá / chốt" (`_near_note`); tìm không thấy gì thì giữ kết quả rỗng tự nhiên | `core/agent/tools.py`, `core/agent/tests/test_graph.py` (10 ca) | Chỉ đổi lời ghi chú, danh sách kết quả giữ nguyên. Chưa đo trên bộ `public`; "AirPure Z" chưa bắt được vì chữ cái đơn bị bỏ |
| Mô tả tham số `sku`, khớp mờ `catalog__search` (`_near`) | `core/agent/tools.py` | J078, J158, J106 |
| Nhận diện: bỏ qua phủ nhận của người `speaker` đã chọn | `core/identity/evidence.py`, `decide.py` | J117 |
| Precheck `order__create`, lưới `sku_not_searched` | (đã gỡ) | Lo overfit vào 15 ca fail của `public`; xem mục trên |

Test sau khi gỡ: 235 pass (`core/agent`, `tests/test_app.py`, `tests/test_run_eval.py`, `tests/test_gateway_calls.py`, `mcp_servers`), ruff sạch. Các lỗi `HARNESS_POSTGRES_URI is required` ở nhóm `tests/test_c5*` và `test_knowledge_gap` là do thiếu biến môi trường Postgres, không liên quan. Chưa có lượt chạy đủ 114 ca với toàn bộ sửa, nên TSR là số ghép (1b4 cộng các ca chạy lại), còn latency và chi phí vẫn là số của `1b4`.
