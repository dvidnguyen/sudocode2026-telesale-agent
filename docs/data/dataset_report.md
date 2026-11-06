# Dataset hội thoại của team — mô tả nộp kèm

> Sinh từ `python -m simulator.quality_report --md` trên `/Users/mac/Personal/vibing/sudocode2026/callcenter-agent-data/BTC-Data-Vong1-TEAMS/data/dev`; số liệu lấy từ file, không chép tay.

## 1. Cách sinh

- Hai LLM đóng vai: C (khách, theo persona BTC + `customer_goal` trong journey sheet) và A (nhân viên tham chiếu, gọi tool trên `eval/mock_tools.py` của BTC). C không biết nhãn đích; A chỉ có Call Brief từ CRM và memory phiên trước.
- Giá, khuyến mãi, tồn kho, SKU, định danh kênh lấy từ `catalog/`, `policy/`, `crm_seed.json` của BTC; `simulator.validate_facts` chặn journey có fact lệch nguồn.
- Provider / model: openai/gpt-5.4-mini / deepseek/deepseek-v4-flash 60, deepseek/deepseek-v4-flash / openai/gpt-5.4-mini 60; temperature {"customer": 0.3, "agent": 0.3}; lần sinh gần nhất 2026-10-23T10:08:22+00:00.
- Pipeline và cách chạy: `docs/simulator/run_120_conversations.md`.

## 2. Phân bố

| Chỉ tiêu | Giá trị | Yêu cầu M1 |
|---|---|---|
| Hội thoại | 118 session / 49 journey / 49 khách | ≥ 120 |
| Khách đa phiên | 49 | ≥ 30 |
| Khách đa kênh | 18 | ≥ 10 |
| SKU xuất hiện | 40 | ≥ 30 |
| Kênh | hotline 58, chat_fanpage 30, zalo_oa 30 | — |
| Miền | trung 46, nam 39, bac 33 | ≥ 2 |
| Persona | 12 loại: khach_da_kenh_fb_hotline 30, khach_so_gia 17, khach_mua_nhieu_mon 13, khach_ngoai_pham_vi_chuyen_may 10, khach_hoi_nhieu_khong_mua 9, khach_do_du_hoi_nguoi_nha 9, khach_hoi_ngoai_tai_lieu 6, khach_quay_lai_sau_8_thang 6, hai_nguoi_chung_sdt 6, khach_da_kenh_mau_thuan 6, khach_da_mua_doi_size 3, khach_goi_lan_3_het_kien_nhan 3 | ≥ 3 |
| Loại journey | da_kenh_tiep_noi 36, so_gia_roi_mua 17, hoi_hang_roi_bo_do 15, mua_nhieu_mon_can_tong_ket 13, hoi_hang_roi_chot 12, can_chuyen_may 10, khach_cu_quay_lai 6, hai_nguoi_chung_sdt 6, da_mua_doi_size 3 | — |
| Outcome (enum BTC) | hen_goi_lai 48, chot_don 33, khac 20, chuyen_may 11, tu_choi 6 | — |
| Lượt / session | TB 10.3, 1–23, tổng 1217 | — |
| Session đánh dấu cần audio | 58 | ≥ 40 cuộc có audio (TTS, làm riêng) |

## 3. Chất lượng (gate tự động)

| Gate | Số session | Ý nghĩa |
|---|---|---|
| chot_no_order | 0 | hard |
| mua_no_order | 6 | hard |
| pb03 | 11 | hard |
| handoff_thua | 0 | hard |
| amount | 1 | hard |
| pii | 0 | hard |
| reask | 1 | hard |
| timeout | 3 | hard |
| outcome_enum | 20 | soft |
| turns | 1 | soft |
| plan_mismatch | 34 | soft |

Kết quả: **FAIL**. Journey cần sinh lại: J003, J006, J007, J024, J025, J030, J031, J032, J036, J037, J038, J039, J040, J043, J045, J046, J048.

## 4. Hạn chế

- Khách là LLM đóng vai: lời thoại gọn và lịch sự hơn khách thật; teencode / nói ngọng chỉ có ở persona chat.
- Outcome do khách sim tự quyết nên có session lệch kế hoạch (`plan_mismatch`); giữ lại vì phản ánh hành vi tự nhiên.
- Nhãn `chua_mua`, `timeout`, `doi_size` là nhãn nội bộ của simulator, đối chiếu BTC thành `khac` (hen_goi_lai 48, chot_don 33, chua_mua 17, chuyen_may 11, tu_choi 6, timeout 3).
- Chưa có audio; WER / CER đo trên bộ ASR của BTC cộng file TTS của team (làm riêng).

## 5. Thông tin cá nhân

- Tên, SĐT, Zalo / FB ID là dữ liệu seed giả của BTC (`crm_seed.json`); địa chỉ giao hàng do khách sim bịa. Không có bản ghi hay dữ liệu khách thật.
- Gate `pii` kiểm tra bằng regex của BTC (`reference_eval.py: PII_RX`): không còn CCCD / số tài khoản trong transcript.
- Khi chạy qua harness thật, SĐT / địa chỉ được thay bằng token trước khi gửi model ngoài (`core/loop/pii.py`).
