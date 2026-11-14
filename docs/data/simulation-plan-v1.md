# Kế hoạch mô phỏng 120 conversation cho M1

> **Bản v1, giữ làm lịch sử.** Viết trên `customer_journey.csv` v1 (120 session) và notebook `EDA_cmr_journey.ipynb`; cả hai đã thay bằng `data/customer_journey_final.csv` (146 session) và `data/EDA_cmr_journey_final.ipynb`. Xem lại file v1: `git show 7916b2a:BTC-Data-Vong1-TEAMS/data/customer_journey.csv`. Cách sinh hội thoại hiện hành: `docs/simulator/run_120_conversations.md`.

## 1. Mục tiêu

Tài liệu này mô tả cách tạo dataset M1 gồm 120 conversation session **trước khi** sinh transcript và audio thật, đồng thời giải thích đầy đủ file `customer_journey.csv` và ghi lại các lỗi đã phát hiện qua notebook EDA (`EDA_cmr_journey.ipynb`).

Các lớp dữ liệu cần tách bạch:

| Lớp | Vai trò | Nguồn |
|---|---|---|
| CRM | Khách là ai, đã có lịch sử gì (order, session cũ, SĐT / Zalo / Facebook) | `catalog/crm_seed.json` |
| Persona | Khách nói, do dự, phản ứng theo kiểu nào | `simulator/personas.json` |
| Catalog / tồn kho / promo | SKU, giá, thuộc tính, tồn kho theo ngày, khuyến mãi | `products.json`, `inventory_timeline.json`, `promotions.json` |
| Customer journey | Câu chuyện business liền mạch qua nhiều session | `data/customer_journey.csv` |
| Session plan | Một lần gọi / chat trong journey (mỗi row của CSV) | `data/customer_journey.csv` |
| Transcript | Lời thoại `C-A`, sinh sau cùng từ session plan | bước generate |

Lớp customer journey là phần nối giữa CRM và persona. Nó giúp dataset không thành 120 đoạn hội thoại rời rạc, mà có mạch kiểu: khách hỏi sản phẩm → còn do dự → quay lại qua kênh khác → agent nhớ context và chốt đơn.

## 2. Source facts

Simulator chỉ được bám vào các file BTC trong `BTC-Data-Vong1-TEAMS/`:

- `catalog/crm_seed.json`: identity khách, SĐT, Zalo ID, Facebook ID, session cũ, order cũ.
- `simulator/personas.json`: behavior style, patience, reaction rules.
- `catalog/products.json`: SKU hợp lệ, category, giá, tồn kho (snapshot), attributes, variants, `reference_date`.
- `catalog/promotions.json`: promo code, thời gian hiệu lực, điều kiện áp dụng.
- `catalog/inventory_timeline.json`: biến động tồn kho theo ngày (12 event).
- `schemas/scenario_format.md`: field tương thích scenario/eval.
- `schemas/trace_log.schema.json`: field agent phải xuất khi chạy eval.

Quy tắc: không tự bịa product facts, giá, promo, tồn kho, customer ID hoặc channel identity. Các fact synthetic như budget, blocker, mức do dự, decision state có thể sinh, nhưng phải gắn với journey hợp lý và SKU thật.

Quy ước thời gian: `session_date = reference_date + day_offset`. Theo kết quả EDA, `reference_date` của catalog là **2026-10-15**, nên session ở `day_offset = 0 / 2 / 7` lần lượt rơi vào 2026-10-15, 2026-10-17 và 2026-10-22.

## 3. Giải thích đầy đủ `customer_journey.csv`

File: `BTC-Data-Vong1-TEAMS/data/customer_journey.csv`

- **120 dòng, 28 cột.** Mỗi dòng là một *planned session* (một lần gọi hoặc chat).
- 50 customer, 50 journey, 120 session. Quan hệ: 1 customer ↔ 1 journey ↔ 2 hoặc 3 session.
  - 30 journey có 2 session (60 dòng), 20 journey có 3 session (60 dòng).
- File **chưa phải transcript**. Nó là *planning contract* để sinh transcript đúng hướng. Các field chấm điểm (`facts_to_establish`, `must_remember`, `must_not_ask`, `expected_tool`, `success_if`, `ground_truth_facts`) không nằm ở đây, sẽ derive sau khi có transcript.

### 3.1 Từ điển cột (28 cột, chia 8 nhóm)

**Nhóm 1 – Định danh và cấu trúc** (không có ground truth ngoài, kiểm tra bằng logic nội bộ)

| Cột | Ý nghĩa | Quy tắc / giá trị quan sát |
|---|---|---|
| `customer_id` | Khóa nối tới CRM (C001–C050) | Tất cả tồn tại trong CRM; 50/50 CRM customer đều được dùng |
| `journey_id` | Gom các session cùng một câu chuyện (J001–J050) | 1 journey = đúng 1 customer; `session_count` thống nhất trong journey |
| `session_id` | Định danh session toàn cục (S001–S120) | Không trùng |
| `session_no` | Vị trí session trong journey | 1…`session_count`, liên tục |
| `session_count` | Tổng số session của journey | 2 (30 journey) hoặc 3 (20 journey) |
| `day_offset` | Số ngày tương đối so với `reference_date` | Chỉ có 0, 2, 7: session 1 = 0, session 2 = 2, session 3 = 7 |

**Nhóm 2 – CRM** (đối chiếu trực tiếp với `crm_seed.json`)

| Cột | Ý nghĩa | Quan sát |
|---|---|---|
| `customer_name` | Tên khách | Khớp CRM |
| `honorific` | Cách xưng hô | chị 66, anh 51, cô 3 |
| `region` | Vùng | trung 46, nam 41, bac 33 |

**Nhóm 3 – Persona**

| Cột | Ý nghĩa |
|---|---|
| `persona_id` | Một trong 12 persona của `personas.json`; cả 12 đều được dùng |

**Nhóm 4 – Kênh và identity**

| Cột | Ý nghĩa | Quan sát |
|---|---|---|
| `channel` | Kênh của session | hotline 60, chat_fanpage 30, zalo_oa 30 |
| `channel_identity` | Định danh theo kênh: hotline → `phone`, chat_fanpage → `fb_id`, zalo_oa → `zalo_id` của CRM | 0 sai lệch |

**Nhóm 5 – Sản phẩm** (đối chiếu `products.json`)

| Cột | Ý nghĩa | Quan sát |
|---|---|---|
| `target_sku` | SKU mục tiêu của journey | 33 SKU duy nhất / 40 trong catalog |
| `target_product_name` | Tên sản phẩm | Khớp catalog |

**Nhóm 6 – Snapshot facts**

| Cột | Ý nghĩa |
|---|---|
| `generation_facts_json` | Chuỗi JSON compact để inject vào generator. Chứa: `customer_id`, `region`, `persona_id`, `target_sku`, `product_name`, `category`, `list_price_vnd`, `stock`, `session_count`, `seed_order_ids`, `seed_history_session_ids` và một số attributes của sản phẩm. Tất cả parse được, các giá trị khớp nguồn, **riêng `stock` có vấn đề, xem mục 5.1**. |

**Nhóm 7 – Kịch bản được thiết kế (generated story features)**: không có ground truth trực tiếp trong các file nguồn.

| Cột | Mức | Ý nghĩa | Số giá trị quan sát |
|---|---|---|---|
| `journey_name` | journey | Tên business story dễ đọc | 9 |
| `journey_type` | journey | Mã story ổn định cho generator | 9 |
| `from_state` | journey | Trạng thái bắt đầu của journey | 9 |
| `to_state` | journey | Trạng thái kết thúc mong muốn | 9 |
| `business_capability` | journey | Năng lực business được cover (multi_session_continuity, cross_channel_continuity, handoff, identity_resolution, long_term_memory, post_purchase_support) | 7 tổ hợp |
| `primary_need` | journey | Nhu cầu chính của khách | 8 |
| `session_goal` | session | Mục tiêu của session | 7 |
| `session_role` | session | Vai trò trong câu chuyện: `start_story`, `continue_story`, `resolve_story`, `create_order_context` | 4 |
| `session_outcome` | session | Kết quả: `hen_goi_lai` 69, `chot_don` 38, `chua_mua` 7, `chuyen_may` 5, `doi_size` 1 | 5 |
| `beats` | session | Các nhịp chính, ngăn bởi dấu `|` | 34 |
| `customer_state` | session | Trạng thái khách ở session này | 6 |

**Nhóm 8 – Kế hoạch audio**

| Cột | Ý nghĩa | Quan sát |
|---|---|---|
| `audio_required` | Session có sinh audio không | yes 40, no 80 |
| `target_audio_sec` | Độ dài audio mục tiêu | 90 cho 40 dòng yes; **rỗng (NaN) cho 80 dòng no**. Đây là thiết kế, không phải lỗi, nhưng nên ghi rõ kiểu dữ liệu là số nguyên nullable |

### 3.2 Các loại journey và quan hệ với persona

| `journey_type` | Số dòng | Persona dùng loại này | Số journey |
|---|---|---|---|
| `da_kenh_tiep_noi` | 36 | `khach_da_kenh_fb_hotline` (13), `khach_da_kenh_mau_thuan` (2) | 15 |
| `so_gia_roi_mua` | 19 | `khach_so_gia` | 8 |
| `hoi_hang_roi_bo_do` | 15 | `khach_hoi_nhieu_khong_mua` (4), `khach_hoi_ngoai_tai_lieu` (3) | 7 |
| `mua_nhieu_mon_can_tong_ket` | 13 | `khach_mua_nhieu_mon` | 6 |
| `hoi_hang_roi_chot` | 12 | `khach_do_du_hoi_nguoi_nha` (3), `khach_goi_lan_3_het_kien_nhan` (1) | 4 |
| `can_chuyen_may` | 10 | `khach_ngoai_pham_vi_chuyen_may` | 5 |
| `khach_cu_quay_lai` | 6 | `khach_quay_lai_sau_8_thang` | 2 |
| `hai_nguoi_chung_sdt` | 6 | `hai_nguoi_chung_sdt` | 2 |
| `da_mua_doi_size` | 3 | `khach_da_mua_doi_size` | 1 |

### 3.3 Khuôn mẫu session theo vai trò

- **Journey 2 session:** session 1 `start_story` (`hoi_tu_van_va_tao_context`, `hen_goi_lai`, ngày 0) → session 2 `resolve_story` (ngày 2, thường `chot_don`; nhóm hỏi nhiều/ngoài tài liệu kết thúc `chua_mua`; nhóm ngoài phạm vi kết thúc `chuyen_may`).
- **Journey 3 session:** `start_story` (ngày 0) → `continue_story` (`tiep_noi_context_va_xu_ly_phan_van`, `hen_goi_lai`, ngày 2) → `resolve_story` (ngày 7).
- **Ngoại lệ:** journey `da_mua_doi_size` (J032) dùng `create_order_context` → `continue_story` → `resolve_story` với outcome `doi_size`.

### 3.4 Coverage so với yêu cầu M1

| Hạng mục | Yêu cầu | Thực tế |
|---|---|---|
| Tổng session | 120 | 120 |
| Hotline / Facebook / Zalo | 60 / 30 / 30 | 60 / 30 / 30 |
| Session cần audio | 40 | 40 |
| Tổng audio | 60 phút | 40 × 90 s = 60 phút |
| SKU duy nhất | ≥ 30 | 33 |
| Customer multi-session | ≥ 30 | 50 |
| Customer cross-channel | ≥ 10 | 18 (13 + 2 `da_kenh`, 2 `chung_sdt`, 1 `quay_lai`) |
| Vùng CRM | 3 | bac, trung, nam |
| Persona | 12 | 12 |

Cố ý over-cover multi-session vì điểm chính của bài là memory và session continuity.

## 4. Kết quả kiểm tra đã đạt (EDA)

Những kiểm tra sau cho **0 lỗi**:

- Không trùng `session_id`, không trùng dòng; mọi journey có chuỗi session hợp lệ.
- `customer_id` đều có trong CRM; `customer_name`, `honorific`, `region` khớp CRM và nhất quán giữa các session của cùng khách.
- `channel_identity` khớp đúng trường phone / fb_id / zalo_id theo `channel`.
- `seed_order_ids` và `seed_history_session_ids` đều thuộc đúng customer đó.
- `target_product_name` khớp catalog; các fact nhúng trong `generation_facts_json` khớp nguồn (trừ `stock`, mục 5.1).
- `persona_id` hai chiều khớp `personas.json` (không thiếu, không thừa).
- `journey_type` khớp `journey_type` kỳ vọng của persona ở cả 120 dòng.
- `promotions.json`: 13 promo có ngày và references hợp lệ; notebook đã kiểm tra theo ngày session, SKU/category, vùng và order CRM. Có 240 cặp session–promotion có thể áp dụng theo thông tin đã biết, nhưng đây không phải bằng chứng promo đã được dùng trong hội thoại.

## 5. Các lỗi và rủi ro phát hiện từ EDA

### 5.1 [Nghiêm trọng] `stock` trong `generation_facts_json` là snapshot catalog, không phải tồn kho tại ngày session

- 9 / 120 session có `stock` trong facts khác tồn kho hiệu lực tại ngày gọi (tính từ `inventory_timeline.json`):

| Session | SKU | Ngày session | `stock` trong facts (= catalog) | Tồn kho đúng theo ngày |
|---|---|---|---|---|
| S049 | SKU-MB-STR1 | 2026-10-15 | 6 | **2** |
| S050 | SKU-MB-STR1 | 2026-10-17 | 6 | **2** |
| S073 | SKU-MB-STR1 | 2026-10-15 | 6 | **2** |
| S074 | SKU-MB-STR1 | 2026-10-17 | 6 | **2** |
| S075 | SKU-MB-STR1 | 2026-10-22 | 6 | **2** |
| S055 | SKU-MB-STER | 2026-10-15 | 6 | **10** |
| S056 | SKU-MB-STER | 2026-10-17 | 6 | **10** |
| S096 | SKU-AP-PRO | 2026-10-22 | 5 | **8** |
| S102 | SKU-XM-4P | 2026-10-22 | 0 | **20** |

- Ảnh hưởng 5 journey (J025, J028, J035, J042, J044) và 4 SKU.
- Hậu quả: agent có thể báo "còn 6" trong khi thực tế còn 2, hoặc báo **hết hàng** (S102) trong khi tồn kho đã bổ sung 20. Điều này vi phạm chính nguyên tắc của tài liệu này: "tồn kho đúng theo ngày session".
- Cách sửa: giữ `catalog_stock` làm snapshot, thêm `stock_as_of_session` (tính từ event gần nhất có ngày ≤ `reference_date + day_offset`; nếu không có event thì dùng stock catalog) và dùng trường này khi tư vấn.

### 5.2 [Cao] Feature kịch bản không mang đặc trưng riêng của persona

- 18 / 120 session bị đánh dấu "cần review cue persona trong context" vì metadata không có dấu hiệu nào của persona:
  - `khach_hoi_ngoai_tai_lieu`: S009, S010, S021, S022, S033, S034 (6 session)
  - `khach_goi_lan_3_het_kien_nhan`: S076, S077, S078 (3 session)
  - `khach_do_du_hoi_nguoi_nha`: S079, S080, S081, S094, S095, S096, S109, S110, S111 (9 session)
- Nguyên nhân: các persona dùng chung `journey_name`, `from_state`, `to_state` và `beats` với persona khác:
  - `khach_hoi_ngoai_tai_lieu` dùng đúng journey/beats của `khach_hoi_nhieu_khong_mua` (hỏi thông số, so sánh), nhưng persona này lẽ ra phải hỏi câu ngoài tài liệu và agent phải nói rõ "không có thông tin / cần kiểm tra".
  - `khach_goi_lan_3_het_kien_nhan` và `khach_do_du_hoi_nguoi_nha` cùng dùng journey "Từ hỏi nhu cầu đến chốt đơn ở phiên sau" với beats chung ("nêu nhu cầu", "khách do dự"), không có "hỏi người nhà" hay "đã gọi lần 3, hết kiên nhẫn".
- Hậu quả: persona chỉ có thể được thể hiện qua system prompt của Customer LLM, `customer_journey.csv` không đảm bảo hành vi đó, và không có cơ sở để kiểm tra transcript sinh ra có đúng persona hay không.
- Cách sửa: thêm cột `persona_behavior_hint` / `persona_trigger_beat` (ví dụ "khách nhắc phải hỏi chồng/người nhà", "khách nhắc đã gọi lần 3 và bực"), hoặc tách `journey_name` riêng cho từng persona.

### 5.3 [Trung bình] Ánh xạ persona → journey_type bị gộp (12 persona nhưng 9 journey_type)

- Ba cặp persona dùng chung loại journey: (`khach_da_kenh_fb_hotline`, `khach_da_kenh_mau_thuan`), (`khach_hoi_nhieu_khong_mua`, `khach_hoi_ngoai_tai_lieu`), (`khach_do_du_hoi_nguoi_nha`, `khach_goi_lan_3_het_kien_nhan`).
- `khach_da_kenh_mau_thuan` (khách nói thông tin mâu thuẫn giữa các kênh) dùng cùng `journey_name`, `from_state`, `to_state` với `khach_da_kenh_fb_hotline`. Các beats ghi việc hỏi qua social rồi gọi lại/tiếp nối context, nhưng không mô tả rõ mâu thuẫn (ví dụ khác giá giữa Facebook và hotline). Đây là kịch bản kiểm tra memory quan trọng nhưng đặc trưng persona chưa được mã hóa rõ.
- Hai persona chỉ có 1 journey duy nhất: `khach_da_mua_doi_size` (1 journey, 3 session) và `khach_goi_lan_3_het_kien_nhan` (1 journey, 3 session): độ phủ mỏng, khó đánh giá ổn định.

### 5.4 [Trung bình] Cue persona là heuristic, có thể dương tính giả

- Notebook gắn nhãn 102 dòng có cue và 18 dòng cần review. Nhãn 102 chỉ có nghĩa là một từ khóa trong rule được tìm thấy trong các trường story; nó **không chứng minh persona đã được mã hóa đúng**.
- Một số cue quá rộng hoặc nằm ngay trong tên/type journey chung. Ví dụ `khach_da_kenh_mau_thuan` có thể khớp `gia`/`kenh` dù beats không nói giá hai kênh mâu thuẫn. `khach_quay_lai_sau_8_thang` có thể khớp từ “quay lại” dù chưa thể xác nhận mốc 8 tháng trong metadata.
- 18 dòng cần review là S009, S010, S021, S022, S033, S034; S076–S078; S079–S081, S094–S096, S109–S111 (xem chi tiết ở mục 5.2).
- Cách sửa: dùng rule cụ thể gắn với feature persona (ví dụ `persona_behavior_hint` / `persona_trigger_beat`) hoặc review transcript; không coi keyword match là kết quả xác nhận persona.

### 5.5 [Trung bình] Journey "đổi size" (J032) tự mâu thuẫn ở session đầu

- S064: `session_goal = chot_don_de_tao_order_context`, `session_role = create_order_context`, outcome `chot_don`, nhưng `beats` = "khách gọi lại sau khi nhận hàng | agent nhận diện đơn cũ" và `from_state` = "khách đã mua hàng và kỳ vọng shop nhớ đơn".
- Tức là session vừa là lúc tạo đơn, vừa là lúc gọi lại sau khi nhận hàng. Cần quyết định: hoặc đơn đã có sẵn trong CRM (session 1 không cần tạo đơn), hoặc session 1 chỉ là mua hàng và beats phải mô tả việc mua.

### 5.6 Đối chiếu nhu cầu phụ kiện: không phát hiện mismatch

- Sáu session của C036/C037 có `primary_need = mua phụ kiện thay thế hoặc mua kèm`.
- C036 dùng `SKU-WF-CORE` (bộ lõi lọc thay thế, category `gia-dung/phu-kien`); C037 dùng `SKU-SN-SOCK` (tất thể thao, category `thoi-trang/phu-kien`). Cả hai đều là SKU phụ kiện trong catalog.
- Vì vậy nhận định rằng hai journey này chọn sai SKU là không đúng; không đưa vào danh sách lỗi cần sửa.

### 5.7 [Thấp] Khoảng trống coverage catalog

- 7 / 40 SKU chưa xuất hiện làm `target_sku`: `SKU-AP-FLT-P`, `SKU-AP-FLT-X`, `SKU-AP-X-2024` (NGỪNG BÁN), `SKU-BDL-AIR`, `SKU-BDL-MOM`, `SKU-SN-RUN1-OLD` (NGỪNG BÁN), `SKU-XM-FLT`.
- Đây không tự nhiên là dữ liệu sai, nhưng hai SKU ngừng bán và các combo/phụ kiện thường là bẫy để kiểm tra agent. Đặc biệt beat "xử lý khuyến mãi hoặc SKU đã đổi" của `khach_quay_lai_sau_8_thang` hiện không có SKU ngừng bán nào để tham chiếu trong `target_sku` (có thể nằm trong order cũ của CRM, cần xác nhận).

### 5.8 [Thấp] `beats` lặp theo khuôn, độ đa dạng thấp

- Chỉ có 34 giá trị `beats` cho 120 dòng; hai giá trị phổ biến nhất xuất hiện 9 lần mỗi giá trị. Beats phụ thuộc vào `journey_type` + `session_role`, không phụ thuộc persona hay sản phẩm, nên transcript có nguy cơ giống nhau về cấu trúc.

### 5.9 [Thấp] Các điểm khác

- `target_audio_sec` rỗng 80 dòng có `audio_required=no` (đúng thiết kế), nhưng pandas đọc cột thành float do NaN; nên khai báo nullable integer nếu downstream cần kiểu số nguyên.
- Notebook hiện đã kiểm tra `promotions.json`: 13 promo, 0 lỗi ngày/reference/SKU/category/gift SKU; có 240 cặp session–promotion khớp theo điều kiện biết được. Số session candidate: `COD-0` 120, `AIR-2ND-50` 38, `NAM-SHIP0` 27, `MOM-FREESHIP` 25, `GIFT-FILTER` 13, `RUN-10` 4, `AIR-OCT` 5, `TRADE-IN-AP` 3, `XM-COMBO` 5. Đây là các session có thể liên quan theo ngày/SKU, không phải promo đã được chọn hoặc nói. Các điều kiện chưa xác minh: `AIR-2ND-50` cần số lượng tối thiểu; `MOM-FREESHIP` cần tổng giá trị đơn; `RUN-10` cần size/variant và lịch sử redemption.
- CSV hiện không có cột promo claim trong `generation_facts_json`; số promo claim tìm thấy là 0. Cần thêm promo context nếu muốn validate mức hội thoại.
- `generation_facts_json` lặp lại nhiều source facts (customer, giá, stock); tài liệu cũ cần mô tả đây là snapshot/context thay vì cho rằng source facts không lặp thành cột.
- Notebook có kiểm tra channel identity ở cả phần đối chiếu CRM và phần identity riêng; có thể bỏ một lần chạy trùng.

### 5.10 Bảng tổng hợp ưu tiên sửa

| # | Phát hiện | Mức độ | Số dòng ảnh hưởng | Việc cần làm |
|---|---|---|---:|---|
| 1 | Stock trong facts khác stock theo ngày session | Nghiêm trọng nếu dùng làm stock live | 9 | Chốt semantics; thêm `stock_as_of_session` và dùng khi tư vấn |
| 2 | Một số persona chưa có cue riêng trong story metadata | Cao | 18 | Thêm persona hint/beat riêng hoặc review transcript |
| 3 | Nhiều persona dùng chung journey type/story; thiếu dấu hiệu phân biệt | Trung bình | 30 / 15 / 12 theo các nhóm ở mục 5.3 | Bổ sung beats đặc thù (mâu thuẫn giá, hỏi ngoài tài liệu, hỏi người nhà/hết kiên nhẫn) |
| 4 | Keyword cue có thể dương tính giả | Trung bình | 102 heuristic matches cần hiểu thận trọng | Siết cue và không coi keyword hit là xác nhận |
| 5 | J032/S064 tạo đơn nhưng story nói khách đã nhận hàng | Trung bình | 1 | Thống nhất trạng thái đơn và vai trò session đầu |
| 6 | Catalog SKU chưa được dùng làm target | Thấp | 7 SKU | Cân nhắc coverage SKU ngừng bán, combo và phụ kiện |
| 7 | Beats có ít giá trị khác nhau so với số session | Thấp | 34 giá trị / 120 dòng | Thêm biến thể theo persona và sản phẩm khi cần đa dạng hội thoại |
| 8 | Audio duration nullable float và promo prerequisites còn thiếu | Thấp | 80 audio-null; promo tùy candidate | Dùng nullable integer; bổ sung cart/variant/redemption/promo context nếu cần validate |

Không đưa nghi vấn phụ kiện C036/C037 vào bảng lỗi: SKU được chọn đều thuộc nhóm phụ kiện.

## 6. Simulation pipeline

```text
CRM + personas + catalog facts
        ↓
customer_journey.csv   (kế hoạch hiện tại; EDA đã chỉ ra các điểm cần review/sửa)
        ↓
session plans
        ↓
Customer LLM sinh lượt khách
        ↓
Reference Agent LLM sinh lượt agent dựa trên injected facts/tool facts
        ↓
Validator kiểm catalog, promo, stock, memory, schema
        ↓
transcripts + labels + audio plan
```

Hai LLM không được chat tự do. Orchestrator phải inject journey đang chạy, session goal, allowed facts, product facts, policy constraints và memory state cho từng turn.

### Inject cho Customer LLM

- persona prompt từ `simulator/personas.json`;
- journey name, from state, to state, session beats (và persona hint sau khi sửa 5.2);
- customer identity và channel context từ CRM;
- facts khách được phép tiết lộ trong session;
- facts từ session trước mà khách nhớ.

Customer LLM chỉ sinh lời khách tự nhiên, ngắn, đúng persona. Không được tự thêm product fact, promo hoặc policy mới.

### Inject cho Reference Agent LLM

- conversation history;
- catalog/policy facts hợp lệ;
- tool results từ `eval/mock_tools.py` hoặc wrapper tương đương;
- current memory state;
- constraints: không bịa discount, không bịa tồn kho, không lộ note nội bộ, không hỏi lại thông tin cũ.

Agent LLM chỉ sinh ngôn ngữ. Correctness đến từ injected facts, tool result và validator. **Tồn kho inject phải là `stock_as_of_session`, không phải stock catalog.**

## 7. Validation gates

Sau khi sinh, mỗi session cần được kiểm:

- customer ID và channel identity hợp lệ;
- SKU và variant hợp lệ nếu có;
- giá lấy từ catalog hoặc pricing tool;
- promo còn hiệu lực theo `reference_date + day_offset`;
- tồn kho đúng theo ngày session (`inventory_timeline.json`, fallback `products.json`);
- persona được thể hiện trong transcript (ví dụ đúng hành vi hỏi người nhà, ngoài tài liệu, hết kiên nhẫn);
- PII được mask trước khi ghi memory;
- transcript map được sang schema conversation nội bộ.

Sau bước transcript mới derive các eval labels như `facts_to_establish`, `must_remember`, `must_not_ask`, `success_if`, `ground_truth_facts`.

Row nào fail validation thì regenerate hoặc sửa thủ công trước khi sinh transcript/audio.