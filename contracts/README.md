# Contracts: chuẩn BTC mà mọi đầu ra của team phải theo

Thư mục này trả lời ba câu hỏi: chuẩn lấy từ đâu, đầu ra nào phải theo chuẩn nào, và code nào kiểm. Định dạng chỉ
đổi khi BTC phát bản cập nhật (ví dụ gói 11/2026, commit `6df042e`), không đổi theo ý team.

## 1. Thứ tự nguồn

Khi hai nguồn nói khác nhau, nguồn đứng trước thắng.

| # | Nguồn | Vai trò |
|---|---|---|
| 1 | `BTC-Data-Vong1-TEAMS/SUDO CODE 2026 - Đề Bài Dự Án Cuối Kì.pdf` | Đề gốc: bảng C.1, bộ test (trang 6), Phụ lục A (chỉ số), Phụ lục B (mẫu kịch bản) |
| 2 | `BTC-Data-Vong1-TEAMS/DIEU-CHINH-DE.md` | Điều chỉnh đề, áp dụng cho mọi team, thay phần đề tương ứng |
| 3 | `BTC-Data-Vong1-TEAMS/GIAI-DAP-MENTOR.md` | Mentor giải đáp, cách hiểu chính thức các điểm đề chưa rõ |
| 4 | `BTC-Data-Vong1-TEAMS/README_DATA_GUIDE.md` | Hướng dẫn gói dữ liệu, chỉ ra file nào là hợp đồng |
| 5 | Các file hợp đồng mà 1–4 chỉ tới (mục 2) | Định dạng cụ thể |

Mẫu của BTC (`test_set/public_sample/SAMPLE-01..07`) dùng làm **tiền lệ gán nhãn** (BTC gán nhãn câu nào thế nào).
Không dùng **thống kê** của 7 mẫu (số lượt, cuộc nào được chấm) làm luật: đó là bias theo mẫu.

`simulator/customer_simulator_spec.md` chỉ là chuẩn cho **customer simulator chấm tự động ở M2** (DIEU-CHINH §12,
GIAI-DAP-MENTOR Team 8 câu 2: "chấm chéo 5 chỉ số vẫn dùng `customer_turns` viết sẵn"). Không phải chuẩn để sinh dataset.

## 2. Đầu ra nào theo hợp đồng nào

| Đầu ra của team | Hợp đồng BTC | Nguồn nói phải theo | Code kiểm |
|---|---|---|---|
| Kịch bản test `eval/testsets/*/J*.json` | `schemas/scenario_format.md` (bản chép: `contracts/schemas/scenario_format.md`), Phụ lục B | README_DATA_GUIDE dòng 13; DIEU-CHINH §11 | `eval/testsets/standard.py` (mục 3) |
| Tên tool, tham số, kết quả tool | `schemas/tools.schema.json` (bản 11/2026), logic `eval/mock_tools.py` | DIEU-CHINH §3, §10 | harness `core/loop/tools.py`; simulator `simulator/agent_tools.py` |
| Trace của harness | `schemas/trace_log.schema.json` | DIEU-CHINH §2 | `eval/reference_eval.py` đọc được |
| Call Brief, handoff brief | `schemas/call_brief.schema.json`, `schemas/handoff_brief.schema.json` | DIEU-CHINH §4, §6; GIAI-DAP-MENTOR Team 5 câu 3, 6 | harness |
| Đáp án ASR `data/asr_team/ground_truth.json` | `asr/ground_truth.json` (`hypotheses_format`, `normalization_rule`) | DIEU-CHINH §8 | `simulator/audio/ground_truth.py` |
| Transcript `data/dev/S*/S*.json` | BTC không có schema; chỉ có số lượng (bảng C.1) và luật "không tự bịa giá, tồn kho, KM" (README_DATA_GUIDE, `data/README.md`) | Đề C.1; DIEU-CHINH §2 | `simulator/quality_report.py`: 19 gate hard (có `loop`, `amount_words`, `duplicate_callback`) + 3 gate soft |

`contracts/schemas/` là bản chép từng byte của `BTC-Data-Vong1-TEAMS/schemas/`. Test
`tests/test_testsets.py::test_contract_copies_match_btc` báo lỗi khi hai bản lệch nhau.

## 3. Luật kiểm kịch bản test (`eval/testsets/standard.py`)

Mỗi luật có nguồn. `error` thì kịch bản chưa dùng được; `info` là quy ước của team, chưa xác nhận với BTC.

| Luật | Mức | Kiểm | Nguồn |
|---|---|---|---|
| F1 | error | `expected_outcome` chỉ là `hen_goi_lai / chot_don / chuyen_may / tu_choi` | `scenario_format.md` |
| F2 | error | `success_if` chỉ dùng khóa `reference_eval.py` đọc được | `scenario_format.md` |
| F3 | error | Có `customer_turns_asr` thì phải có `input_mode` | `scenario_format.md` |
| F4 | error | `call_n` chỉ có trường trong định dạng (khóa bắt đầu bằng `_` là ghi chú của team, BTC bỏ qua) | `scenario_format.md` |
| F5 | error | Mỗi kịch bản có ít nhất một `success_if` | Phụ lục A.3: "mỗi kịch bản khai báo trước điều kiện thành công" |
| F6 | error | Mỗi cuộc có `expected_outcome` hoặc `success_if` | Đề trang 6: "có kỳ vọng rõ ràng ở từng cuộc" |
| R1 | error | Khách nêu giờ hẹn cụ thể ở cuộc nào thì cuộc đó chấm `schedule.callback` đúng giờ đó | Phụ lục A.3 |
| R2 | error | Khách nói cách thanh toán thì `args_match` của `order.create` có `payment` | SAMPLE-06 (tiền lệ nhãn) |
| R3 | error | `price_vnd` bằng giá `mock_tools.pricing_get_quote` ngày cuộc gọi | DIEU-CHINH §10; SAMPLE-05 |
| R4 | error | `customer_turns_asr` là bản lỗi thật, không chép y bản gốc | SAMPLE-06 (tiền lệ nhãn) |
| R5 | info | Khách nói giờ dạng khoảng ("3–5h"), nhãn lấy mốc đầu | quy ước team |

Gán `expected_outcome` khi cuộc không kết thúc bằng tool (`simulator/dialogue_rules.py`):
- khách nói sẽ liên hệ lại ("gọi lại", "nhắn sau") → `hen_goi_lai`, như BTC gán ở SAMPLE-01, SAMPLE-05 call_1;
- khách không mua và rời đi ("thôi để chị xem lại") → `tu_choi`;
- cuộc đổi hàng (`order.update`) không có `expected_outcome`, chỉ có `success_if`, như SAMPLE-03 call_2.

Lệnh:

```bash
.venv/bin/python -m eval.testsets.standard                 # 7 mẫu BTC, test v1, dev
.venv/bin/python -m eval.testsets.build_from_dev --data-dir <run> --out <dir>   # journey mới: dừng nếu còn lỗi chuẩn
```

## 4. Luật cho hội thoại sinh ra (`simulator/dialogue_rules.py`, gate `loop` trong `quality_report.py`)

Độ dài cuộc gọi đi theo goal của cuộc và persona, không đặt số lượt. Hai điều bị chặn:
- **Lặp:** cùng người nói lại gần nguyên câu đã nói (độ giống ≥ 0,8) quá một lần trong cuộc. Persona khiếu nại
  (`khach_da_kenh_mau_thuan`, `khach_goi_lan_3_het_kien_nhan`) được nhắc lại lời phàn nàn thêm một lần. Nhắc lại
  tên và giá sản phẩm khi đọc lại đơn là tự nhiên, không tính (độ giống ~0,76).
- **Kéo dài sau khi xong việc:** sau tool chốt việc (`order.create`, `schedule.callback`, `handoff.transfer`,
  `order.update` đổi hàng) khách chỉ còn một lượt chào (`CLOSING_CUSTOMER_TURNS` trong `generation/conversation_loop.py`).

Lúc sinh, câu lặp bị gửi lại cho agent / khách một lần kèm lời nhắc (`system.check` `repeated_reply`, `luu_y`).
Phiên vẫn lặp sau đó thì gate `loop` (hard) đưa journey vào danh sách sinh lại.

**Số tiền trong transcript viết bằng chữ số** (`4.290.000đ`), cả 684 lượt agent của `data/dev` đều theo quy ước này;
bản đọc thành lời theo miền (`spoken_text`) do `simulator.audio.spoken` tạo cho audio. Lý do: mọi gate về tiền
(`amount`, `wrong_total`, `stale_price`, đọc lại đơn) đọc chữ số, giá viết bằng chữ ("4 triệu 290", "500k") sẽ lọt
kiểm tra. Số khách tự nói thì agent được nhắc lại đúng như khách nói. Kiểm: `order_rules.spoken_amounts`, chặn lúc
sinh (`amount_in_words`) và gate hard `amount_words`.

### Một quy trình sinh duy nhất (`simulator/generation/produce.py`)

sinh → kiểm nơi sinh (journey sinh lỗi, phiên không có lượt agent / lượt agent trống, và **chạy lại mọi tool call
trên mock BTC sạch theo từng journey**: kết quả trong transcript phải khớp từng chữ, `simulator/replay.py`) → gate
code (`quality_report.py`, chỉ những gì phải khớp `mock_tools`) → LLM chấm (`simulator/judge.py`: rubric
BTC `eval/llm_judge_rubric.json`, chỉ các tiêu chí áp dụng cho phiên, cộng G01 "đi đúng goal của phiên, nói như người
thật") → journey trượt gate hoặc trượt J02 / G01 thì sinh lại, tối đa 2 lần → còn trượt thì vào `logs/review.json`
cho người duyệt. Các tiêu chí LLM khác chỉ báo cáo (`logs/judge.jsonl`). Lỗi kiểu văn nói giao cho LLM chấm, không
thêm gate code. Độ tin của LLM chấm đo theo `agreement_protocol` của rubric: ≥ 20 cặp (cuộc, tiêu chí) chấm tay, kappa ≥ 0,6.

A và C được đưa gì, lấy từ đâu, kiểm bằng gì: `docs/architecture/simulator-inputs.md` (sinh từ
`simulator/role_inputs.py`). Tool của A đúng `schemas/tools.schema.json` bản 11/2026 (gồm `pricing.quote_order`,
`order.create` nhiều dòng), có test.

`MAX_CUSTOMER_TURNS = 12` (`simulator/customer_state.py`) và gate soft `turns` (3..24 lượt) chỉ là chốt an toàn /
cảnh báo phiên hỏng, không phải độ dài mục tiêu và không chặn phiên.

## 5. Khi BTC phát bản cập nhật

1. Chép gói mới vào `BTC-Data-Vong1-TEAMS/` (một commit `chore(btc): ...`).
2. Chép `BTC-Data-Vong1-TEAMS/schemas/*` vào `contracts/schemas/`.
3. Đọc phần thay đổi trong DIEU-CHINH-DE.md / GIAI-DAP-MENTOR.md; luật nào đổi thì sửa `standard.py` và bảng mục 3.
   Tool đổi thì sửa `simulator/agent_tools.py` (test `test_agent_tools_match_the_btc_schema` báo đỏ), rồi chạy
   `python -m simulator.replay --repair` cho bản ghi cũ chỉ thiếu field mới.
4. Chạy `.venv/bin/python -m pytest -q` và `.venv/bin/python -m eval.testsets.standard`.
