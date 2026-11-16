# Test v2 — mục tiêu, độ phủ và thứ tự làm

> Lập 2026-11-14. Chưa sinh dữ liệu: danh mục loại ca và các con số mục tiêu dưới đây cần người duyệt trước.
> Số đo trong file này đều chạy lại được bằng `python -m eval.testsets.coverage` và các lệnh ghi ở từng mục.

## 1. Vì sao cần test v2

Rà soát ngày 2026-11-14 (`c4-danh-gia.md`, `c2-harness.md` mục "Rà soát 2026-11-14") cho thấy 62 kịch bản hiện tại (test v1 30 + dev 32) **ít hơn và dễ hơn** bộ ẩn của BTC:

1. **Điều kiện thành công lỏng hơn cách BTC gán.**
   - Có 32 cuộc hẹn gọi lại nhưng chỉ 1 cuộc kiểm `schedule.callback`. Đề (Phụ lục A.3) ghi rõ: "agent đã gọi `schedule.callback` với thời điểm khách nêu".
   - Khách nói COD nhưng nhãn không kiểm `payment`, trong khi SAMPLE-06 của BTC có kiểm.
   - Chấm lại trace cũ với nhãn kiểu BTC thì TSR giảm:

     | Lượt đo | Nhãn hiện tại | Nhãn kiểu BTC |
     |---|---|---|
     | Test v1 | 81,5 % | 66,7 % |
     | 20 kịch bản sau sửa | 86,7 % | 70,0 % |
     | Dev | 96 % | 80 % |
   - *Số ước lượng, chưa tái lập được từ repo.* Nhãn kiểu BTC được dựng nhanh bằng script tạm: regex tìm COD, còn `callback_at` chép từ agent sim. Có ít nhất 1 ca fail sai: J027, khách nói giờ dạng khoảng.
   - Việc BTC chấm `schedule.callback` ở mọi cuộc hẹn gọi lại là **có khả năng nhưng chưa xác minh**: 5 cuộc hẹn gọi lại trong 7 mẫu BTC không có `success_if`.
   - Số sẽ tái lập được khi luật nhãn mới vào `build_from_dev.py` (mục 4, bước 2).
2. **Nhãn chép theo agent giả lập.** Tham số đúng trong nhãn là thứ agent sim đã truyền, ví dụ khách nói "9–11h" thì nhãn ghi 09:30. Bộ test vì vậy thưởng cho việc làm giống agent sim, không phải làm đúng ý khách.
3. **Ít phải dùng bộ nhớ.** Ở cuộc sau, khách thường tự nhắc lại sản phẩm. Chỉ 3/19 cuộc chốt đơn ở test v1 (0/19 ở dev) cần bộ nhớ để biết sản phẩm; mẫu BTC là 2/5. Kết quả là baseline gần bằng hệ thống (TSR 74 % so với 81,5 %).
4. **Cuộc gọi dài hơn**: trung bình 5,1 lượt khách mỗi cuộc, mẫu BTC là 3,0. Agent có thêm lượt để sửa sai.
5. **Không có lời khách dạng ASR thật**: 23/23 bản `customer_turns_asr` chép y hệt bản gốc.
6. **Ca khó chỉ nằm ở test, dev có 0**, nên các bản sửa ca khó đã được kiểm trên chính test v1 (overfit).

**Quyết định (2026-11-14):**
- **C.5 hoãn** cho tới khi có test v2 đóng băng. Chạy vòng 0 / vòng 1 trên 62 kịch bản hiện tại không chứng minh được gì.
- **Audio D01–D04**: BTC trả lời là team tự sinh audio theo kịch bản BTC mong muốn. Câu trả lời do người phụ trách báo lại, chưa có văn bản trong repo.
  - `BTC-Data-Vong1-TEAMS/asr/ground_truth.json` đã có lời thoại, vùng miền và cờ nhiễu của D01–D04: D02 có nhiễu, D03 khách miền Trung. Chỉ thiếu file audio.
  - Theo `BTC-Data-Vong1-TEAMS/README.md`, audio của cả 12 hội thoại sẽ được phát vào ngày chấm.
  - Vì vậy đây là một bước nhỏ, tách riêng khỏi test v2: TTS 4 hội thoại theo đúng ground truth BTC, đúng giọng vùng miền, thêm nhiễu cho D02, chạy PhoWhisper, rồi chấm `reference_eval.py --asr`.
  - D03 cần giọng miền Trung; người phụ trách đang bổ sung giọng này vào ZeroTTS.
- Test v1 **giữ nguyên** (không sửa nhãn) và dùng làm bộ regression.

## 2. Goal

Mỗi goal có cách đo bằng lệnh. "Recall" ở đây là tỷ lệ loại ca của BTC mà bộ test có ít nhất một kịch bản. Theo yêu cầu, ưu tiên recall: thà có ca hơi hiếm còn hơn bỏ sót loại ca mà bộ ẩn có thể có. Tuy vậy, mỗi loại ca phải trỏ về được một nguồn BTC, đúng quy ước chỉ làm ca BTC.

| # | Goal | Ngưỡng | Đo bằng |
|---|---|---|---|
| G1 | Recall loại ca tier A (BTC nêu tên) | **100 %**, mỗi loại ≥ 2 kịch bản ở test v2 và ≥ 1 ở dev v2 | `python -m eval.testsets.coverage` |
| G2 | Recall loại ca tier B (cơ chế có trong dữ liệu BTC) | ≥ 90 % | như trên |
| G3 | Tier C (team tự suy ra) | báo riêng, không tính vào G1, G2 | như trên |
| G4 | "Precision": kịch bản chỉ dùng điều kiện chấm trỏ về loại tier A / B | ≥ 90 % số kịch bản | thêm vào `coverage.py` khi dựng v2 |
| G5 | Kích thước giống bộ ẩn | test v2 khoảng 41 kịch bản, khoảng 19 ca khó; dev v2 cùng phân bố nhưng khác khách | đếm `hard_case` |
| G6 | Cuộc sau phải dùng bộ nhớ | ≥ 40 % cuộc chốt đơn ở cuộc sau, khách không nhắc tên / biến thể (A01) | `coverage.py` A01 |
| G7 | Độ dài giống BTC | cuộc sau 2–4 lượt khách (trung bình khoảng 3); thêm 1–2 cuộc dài ≥ 12 lượt cho ca "16 lượt, 4 sản phẩm" | script thống kê lượt |
| G8 | Nhãn tính bằng code theo luật BTC, không chép từ agent sim | 0 error | `python -m eval.testsets.standard` (mục 6) |
| G9 | Lời khách dạng ASR thật | mọi cuộc hotline có bản `asr_transcript` lấy từ PhoWhisper chạy trên audio TTS 3 miền; cuộc chat có bản không dấu | so `customer_turns_asr` ≠ `customer_turns` |

**Luật gán nhãn kiểu BTC (G8)**, rút từ 7 mẫu và Phụ lục A.3:
- `price_vnd` = giá còn hiệu lực vào ngày đặt (SAMPLE-05 lấy giá mới, không lấy giá KM đã hết hạn), tính bằng `mock_tools` theo ngày cuộc gọi.
- `payment` có trong `args_match` mỗi khi khách nói cách thanh toán, kể cả COD (SAMPLE-06).
- Cuộc hẹn gọi lại: `schedule.callback` với `callback_at` chính xác. Lời khách phải nêu giờ cụ thể, vì script so tới từng phút. Nếu cố ý viết giờ dạng khoảng thì ghi rõ quy ước chọn mốc.
- Hỏi ngoài tài liệu: `tool_called: null` + `agent_must_say`.
- Chính sách cũ: `must_say_any` + `forbidden_claims`.
- PII, giá nội bộ: `trace_must_not_match`.
- Lời khách phải đọc hợp lý bất kể agent nói gì. Không viết lượt kiểu "Ừ đúng rồi em" để trả lời một câu hỏi mà agent có thể không hỏi.

## 3. Danh mục loại ca và độ phủ hiện tại

Danh mục nằm trong `eval/testsets/coverage.py`, gồm 65 loại: 31 tier A, 28 tier B, 6 tier C. Mỗi loại có nguồn BTC và cách BTC chấm. Bộ dò đọc nhãn trước (`success_if`, `ground_truth_facts`, `hard_case`, `persona`, `channel`, `input_mode`, `seed_history`), chỉ đọc lời khách khi không có nhãn nào (cột "how" = `text`). Có test: `tests/test_testsets.py::test_coverage_detects_btc_sample_case_types`.

Kết quả ngày 2026-11-14:

| Bộ | Tier A | Tier B | Tier C |
|---|---|---|---|
| Mẫu BTC (7) | 7/31 (23 %) | 5/28 (18 %) | 2/6 |
| Test v1 (30) | **26/31 (84 %)**, nhưng 17 loại chỉ có 1 kịch bản | 15/28 (54 %) | 3/6 |
| Dev (32) | 9/31 (29 %) | 9/28 (32 %) | 3/6 |

Đọc bảng:
- **Tier A còn thiếu hẳn ở test v1:**
  - A11 SKU ngừng bán;
  - A12 thu cũ đổi mới;
  - A14 transcript ASR lỗi;
  - A15 teencode / không dấu;
  - A21 cuộc dài ≥ 12 lượt có 4 sản phẩm.
- **Tier A chỉ có 1 kịch bản** (chưa đạt "≥ 2" của G1): A04, A07, A08, A09, A10, A13, A16, A17, A19, A20, A21b, A22, A23, A25, A26, A28, A29. Như vậy hầu như mỗi loại ca khó chỉ được thử đúng một lần.
- **Tier B thiếu ở test v1:**
  - B01 đổi size, B02 trả hàng;
  - B05 đổi sang biến thể hết hàng;
  - B06 hai máy lọc không khí (AIR-2ND-50), B07 KM theo vùng, B08 KM chưa bắt đầu (11-11);
  - B10 KM một lần mỗi khách, B11 chọn KM có lợi nhất;
  - B14 hẹn ngoài giờ làm việc;
  - B20 COD bị từ chối, B21 trường hợp không được đổi trả;
  - B23 khách mới không có trong CRM;
  - B26 hỏi sản phẩm không có trong catalog.
- **Dev thiếu gần hết tier A.** Phải bổ sung, để sửa lỗi ca khó mà không cần nhìn vào test.

Bảng chi tiết: `python -m eval.testsets.coverage --md`.

Giới hạn của cách đo:
- Bộ dò là luật đơn giản. "Có ≥ 1 kịch bản" chỉ cho biết loại ca có mặt, chưa nói được kịch bản đó khó tới mức nào.
- Danh mục do team lập từ tài liệu BTC, nên bộ ẩn vẫn có thể có loại ca nằm ngoài danh mục. Đây là lý do ưu tiên recall và giữ tier C.

## 4. Thứ tự làm

Theo thứ tự người phụ trách đã chốt: sửa và kiểm chứng lỗi hiện tại trước, sinh dữ liệu sau.

1. **Sửa và kiểm chứng trên dev** các lỗi đã biết:
   - agent không gọi `schedule.callback` khi khách nêu giờ (J006, J011, J038, J048 ở dev);
   - E11, E14, E17 (`c2-harness.md`).
2. **Sửa luật gán nhãn** trong `build_from_dev.py` theo mục 2 (COD, callback, giờ dạng khoảng). Dựng lại dev, không đụng test v1.
3. **Giọng miền Trung** trong ZeroTTS (người phụ trách đang làm). Sau đó làm luôn **D01–D04**: TTS theo ground truth BTC, thêm nhiễu cho D02, chạy PhoWhisper, chấm `reference_eval.py --asr`.
4. **Sinh journey v2** theo danh mục:
   - làm trước loại tier A còn thiếu hoặc mới có 1 kịch bản, rồi tới tier B;
   - cuộc sau ngắn, khách nói kiểu "cái đó", "hôm trước" (G6, G7);
   - sinh audio 3 miền, chạy PhoWhisper để lấy text ASR thật (G9).
   - Có tốn API, nên cần duyệt danh mục và số lượng trước.
5. **Dựng test v2 + dev v2** bằng luật nhãn mới. Ca khó có ở cả hai bộ, khác khách. Duyệt trên trang review rồi đóng băng.
6. **C.5 vòng 0 → vòng 1 trên test v2**; test v1 chạy kèm làm regression.

## 5. Gộp với M2 của C.1: một đợt sinh, đạt cả hai mục tiêu

*(Thêm 2026-11-14 theo yêu cầu người phụ trách: đằng nào cũng phải sinh thêm khoảng 200 phiên cho test v2, nên tính luôn để dataset đạt mức M2 của bảng C.1.)*

**Ngưỡng M2 của đề (bảng C.1) so với hiện có** (số hiện có lấy từ `c1-du-lieu-tieng-viet.md` mục E):

| Hạng mục | M2 cần | Hiện có | Đợt sinh này đóng góp | Sau đợt sinh (dự kiến) |
|---|---|---|---|---|
| Hội thoại transcript | ≥ 250 | 146 | test v2 khoảng 41 kịch bản + dev v2 khoảng 41, tức khoảng 82 journey × 2–3 cuộc ≈ 200 phiên | khoảng 350 ✅ |
| Khách đa phiên, có khách ≥ 3 phiên | ≥ 60 | 50 (24 khách ≥ 3 phiên) | mỗi journey mới là một khách đa phiên | khoảng 130 ✅ |
| Khách đa kênh (gọi + chat) | ≥ 30 | 22 | ≥ 15 journey chat → hotline (ca A02, A08 cần sẵn) | ≥ 37 ✅ |
| Audio | ≥ 100 cuộc / ≥ 3 giờ | 43 cuộc / 62 phút | 37 phiên miền Trung đang chờ (D.7) khoảng 47 phút + khoảng 80 phiên hotline mới khoảng 85 phút | khoảng 160 cuộc / khoảng 3,2 giờ ✅ (sát ngưỡng) |
| 3 ngành · 3 miền (audio) | 3 · 3 | audio mới 2 miền | giọng miền Trung | ✅ khi có giọng Trung |
| Audio có nhiễu | ≥ 20 % | 0 % | trộn nhiễu cho ≥ 25 % số phiên audio (D.6) | ✅ nếu có nguồn tiếng nhiễu được phép dùng |
| Catalog + chính sách | ≥ 100 SKU | 40 SKU (catalog BTC) | không thêm (đã chốt, xem dưới) | ❌ chấp nhận |
| Persona M2 | thêm 2 loại | ✅ có cả hai | — | ✅ |

Cách tính audio: hiện trung vị 76 s mỗi phiên (`docs/architecture/audio.md`). Cuộc sau của test v2 ngắn hơn (2–4 lượt khách, G7) nên chỉ khoảng 40–60 s. Vì thế số phút phải đến chủ yếu từ cuộc 1 và từ 37 phiên miền Trung. Khi chạy thử phải đo lại số phút thật rồi chỉnh số phiên.

**Catalog (người phụ trách chốt 2026-11-14): giữ nguyên catalog BTC, không thêm SKU.**
- Bộ ẩn chấm trên catalog và CRM của BTC (40 SKU, 50 khách). Vì vậy test v2 và dev v2 chỉ dùng catalog và CRM của BTC.
- Khách cần hồ sơ CRM thì dùng khách BTC; các ca khó đều có khách dành sẵn: C030–C034 cho TTL, đơn đang giao, chung SĐT. Còn lại là khách mới không có trong CRM, đây cũng là một loại ca (B23).
- Hệ quả: dòng "≥ 100 SKU" của M2 **không đạt**, chấp nhận. Các dòng còn lại của dataset M2 vẫn đạt nhờ đợt sinh này.

**Pipeline M2 của C.1** là việc code, làm sau. Dữ liệu sinh đợt này nên kèm sẵn đáp án để sau chấm được:
- đáp án tách người nói: đã có `segments.json`;
- cờ `noisy`;
- tên sản phẩm trong entity, để đo phần sửa lỗi ASR bằng từ điển;
- mỗi cuộc ghi loại phản đối, cách xử lý và cam kết agent đã hứa.

**Thứ tự** vẫn như mục 4: sửa lỗi hiện tại trước. Sau đó:
1. **Chạy thử 5 journey** để đo chi phí API và số phút audio mỗi phiên. Chưa có số đo chi phí sinh mỗi phiên.
2. Sinh test v2 + dev v2 (cùng lúc đạt các dòng transcript, đa phiên, đa kênh, audio).
3. Trộn nhiễu, chạy ASR, cập nhật `docs/data/dataset_report.md`.

## 6. Chuẩn BTC thành code, và cách sửa bộ test cũ

*(2026-11-14.)* Các feedback về chuẩn BTC (mục 1, mục 2 "Luật gán nhãn kiểu BTC") không chỉ để nhớ: chúng được viết thành luật kiểm bằng code trong `eval/testsets/standard.py`. Chạy bằng `python -m eval.testsets.standard [-v]`. Mỗi luật ghi nguồn BTC.

| Luật | Mức | Nội dung | Nguồn |
|---|---|---|---|
| R1 | error | Khách nêu giờ hẹn cụ thể ở cuộc nào mà cuộc đó không có `success_if` `schedule.callback` đúng giờ đó | Phụ lục A.3 (đề trang 12) |
| R2 | error | Khách nói cách thanh toán (COD / chuyển khoản) mà `args_match` không có `payment` | SAMPLE-06 |
| R3 | error | `price_vnd` khác giá `pricing.get_quote` của ngày cuộc gọi | SAMPLE-05, `mock_tools` |
| R4 | error | `customer_turns_asr` chép y hệt `customer_turns` | SAMPLE-06 |
| F1 | error | `expected_outcome` ngoài 4 giá trị `hen_goi_lai / chot_don / chuyen_may / tu_choi`. Không khớp giá trị nào thì bỏ trống, như SAMPLE-03 call_2 | `schemas/scenario_format.md` |
| F2 | error | `success_if` có khóa mà `reference_eval.py` không đọc | `schemas/scenario_format.md` |
| F3 | error | Có `customer_turns_asr` mà thiếu `input_mode` | `schemas/scenario_format.md` |
| F4 | error | `call_n` có trường ngoài định dạng (khóa bắt đầu bằng `_` là ghi chú của nhóm, BTC bỏ qua) | `schemas/scenario_format.md` |
| F5 | error | Kịch bản không có cuộc nào có `success_if` (`reference_eval` bỏ kịch bản đó khỏi mẫu số TSR) | Phụ lục A.3: "mỗi kịch bản khai báo trước điều kiện thành công" |
| F6 | error | Cuộc không có `expected_outcome` lẫn `success_if` | Đề trang 6: "có kỳ vọng rõ ràng ở từng cuộc" |
| R5 | info | Khách nói giờ dạng khoảng, nhãn lấy mốc đầu. Quy ước của nhóm, chưa xác nhận với BTC | — |

*(Sửa 2026-11-15 theo góp ý người phụ trách. Thứ tự nguồn và toàn bộ hợp đồng: `contracts/README.md`.)*
- Bỏ R6 (cuộc sau ≤ 4 lượt) và R7 (≥ 40 % cuộc chốt cần bộ nhớ). Hai luật này lấy từ thống kê 7 mẫu, không có văn bản BTC nào yêu cầu, nên là overfit theo mẫu. Độ dài cuộc gọi đi theo goal của từng cuộc và persona.
- R1 giữ đúng A.3: chấm ở mọi cuộc khách nêu giờ. Có lúc đã thu hẹp R1 về "chỉ cuộc cuối" với lý do 7 mẫu chỉ chấm cuộc cuối; lý do đó là thống kê mẫu (trong mẫu, khách ở cuộc 1 không nêu giờ nên mẫu không nói gì về trường hợp này), nên đã bỏ.
- Cuộc khách không mua, không tool: `chua_mua` (nhãn của team) đổi sang `hen_goi_lai` nếu khách nói sẽ liên hệ lại (như SAMPLE-01/05 call_1), còn lại `tu_choi` (`simulator/dialogue_rules.py`).
- J005, J017: khách hỏi điều tài liệu không có (formaldehyde: `policy/faq.md` dòng 12 ghi rõ "không có thông tin"; chống lật cổ chân: không có trong `policy/`, `catalog/`, `rag/`) → `success_if` `agent_must_say` (A.3), ghi trong `overrides.json`.
- Kết quả ngày 2026-11-15: 7 mẫu BTC 0 / 7, dev 0 / 32 kịch bản có lỗi. Test v1.1 còn J047/call_3 (F6), sửa sau khi xong `data/dev`. Test v1 (đóng băng, giữ làm mốc) không đổi.

Kết quả ngày 2026-11-14 (luật cũ):

| Bộ | Kịch bản có lỗi chuẩn | R1 | R2 | R3 | R4 | R6 |
|---|---|---|---|---|---|---|
| 7 mẫu BTC | **0 / 7** (luật không bắt nhầm mẫu chuẩn) | 0 | 0 | 0 | 0 | 0 |
| Test v1 | **25 / 30** | 23 | 17 | 0 | 13 | 26 |
| Dev | **29 / 32** | 24 | 19 | 0 | 10 | 27 |

Giá trong nhãn (R3) đúng hết; lỗi nằm ở chỗ thiếu điều kiện (R1, R2) và bản ASR giả (R4).

**Cách dùng:**
- Bộ nào cũng phải qua `standard` với **0 error** trước khi đóng băng. Đây là gate của test v2 (G8, G9), giống các gate cứng của simulator.
- Luật mới chỉ thêm khi có nguồn BTC, và phải qua được 7 mẫu BTC (có test trong `tests/test_testsets.py`).

**Sửa bộ test cũ:** chưa sửa. Test v1 đang đóng băng, nên không sửa tay file JSON. Cách sửa đề xuất:

| Lỗi | Sửa ở đâu | Có cần sinh lại hội thoại không |
|---|---|---|
| R1, R2 | luật nhãn trong `build_from_dev.py`: thêm `schedule.callback` khi khách nêu giờ; thêm `payment` khi khách nói cách thanh toán | không, chỉ tính lại nhãn |
| R5 | quy ước chọn mốc đầu của khoảng (9–11h → 09:00), ghi trong `_evidence` | không |
| R4 | cuộc chat: tạo bản không dấu + viết tắt bằng code. Cuộc hotline: chỉ có khi đã có audio + PhoWhisper; chưa có thì bỏ `customer_turns_asr` thay vì để bản chép | không (chat), cần audio (hotline) |
| F1 | bỏ `expected_outcome` khi outcome không thuộc 4 giá trị; `_prices` chuyển từ `ground_truth_facts` sang `_evidence` | không |

- Dev: dựng lại ngay được.
- Test v1: dựng ra **test v1.1**, giữ nguyên lời thoại, chỉ đổi nhãn. Trang review đánh dấu các thẻ đổi nhãn là "cần duyệt lại"; người duyệt chỉ bấm lại các thẻ đó.
- Sau đó chấm lại trace cũ bằng `reference_eval.py`. Các số "nhãn kiểu BTC" ở mục 1 lúc đó mới tái lập được từ repo.

## 7. Không làm

- Không sửa nhãn test v1 (đã đóng băng); mọi thay đổi luật nhãn chỉ áp cho dev và v2.
- Không sinh dữ liệu trước khi danh mục và mục tiêu ở mục 2–3 được duyệt.
- Không đưa loại ca tier C vào cách tính G1 / G2.

## 8. Sinh thử 6 journey (2026-11-14)

J063–J065 (viết từ trước, chưa duyệt) và J066–J068 (mới, kiểu mẫu BTC). Sinh bằng `gpt-5.4-mini` cho cả khách và
agent giả lập, temperature 0.3 (DeepSeek hết số dư), ra thư mục tạm, không ghi vào `data/dev`.

- **Lần 1:** 4/6 journey lệch kế hoạch. Nguyên nhân ở **agent giả lập** của simulator: tự đặt mã SKU
  ("SKU-AF-XM45") và truyền `category` bằng chữ nên `catalog.search` ra rỗng. Đã sửa ở `simulator/agent_tools.py`:
  mã gần đúng được đổi về mã thật trong catalog; tra theo `category` ra rỗng thì tra lại không có `category`. Có test.
- **Lần 2:** J064, J066, J067 đúng kế hoạch; J063, J065 cuộc 2, J068 cuộc 2 lệch vì **khách giả lập** tự quyết khác
  goal (ví dụ J068 cuộc 2 lại "để hỏi ông xã"; J064 bỏ máy thứ hai nên không thử được AIR-2ND-50).
- **Chuẩn BTC:** 6 kịch bản dựng ra (`build_from_dev --data-dir`) có 0 lỗi R1–R4.
  - J066 đúng kiểu SAMPLE-01: cuộc 2 có 3 lượt, kiểm `payment: COD`, cuộc 1 kiểm giờ hẹn.
  - Cảnh báo R7: 1/3 cuộc chốt đơn ở cuộc sau cần bộ nhớ.
- **Chi phí:** simulator chưa ghi số token, nên chưa tính được chi phí mỗi phiên. Cần thêm log token trước khi sinh
  đủ bộ (khoảng 200 phiên).

Việc còn lại trước khi sinh đủ:
1. Người duyệt J063–J068 trên trang review.
2. Viết khoảng 76 journey nháp theo danh mục (mục 3).
3. Log token ở simulator.
4. Gate "lệch kế hoạch" để sinh lại journey lệch, như quy trình cũ.
