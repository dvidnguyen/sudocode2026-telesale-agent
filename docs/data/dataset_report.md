# Dataset hội thoại của team — mô tả nộp kèm

> Sinh từ `python -m simulator.quality_report --md` trên `/Users/mac/Personal/vibing/sudocode2026/callcenter-agent-data/BTC-Data-Vong1-TEAMS/data/dev`; số liệu lấy từ file, không chép tay.

## 1. Cách sinh

- Hai LLM đóng vai: C (khách, theo persona BTC + `customer_goal` trong journey sheet) và A (nhân viên tham chiếu, gọi tool trên `eval/mock_tools.py` của BTC). C không biết nhãn đích; A chỉ có Call Brief từ CRM và memory phiên trước.
- Giá, khuyến mãi, tồn kho, SKU, định danh kênh lấy từ `catalog/`, `policy/`, `crm_seed.json` của BTC; `simulator.validate_facts` chặn journey có fact lệch nguồn.
- Provider / model: deepseek/deepseek-v4-flash / openai/gpt-5.4-mini 84, openai/gpt-5.4-mini / deepseek/deepseek-v4-flash 83; temperature {"customer": 0.3, "agent": 0.3}; lần sinh gần nhất 2026-11-07T03:21:05+00:00.
- Pipeline và cách chạy: `docs/simulator/run_120_conversations.md`.

## 2. Phân bố

| Chỉ tiêu | Giá trị | Yêu cầu M1 |
|---|---|---|
| Hội thoại | 120 session / 50 journey / 50 khách | ≥ 120 |
| Khách đa phiên | 50 | ≥ 30 |
| Khách đa kênh | 18 | ≥ 10 |
| SKU xuất hiện | 39 | ≥ 30 |
| Kênh | hotline 60, chat_fanpage 30, zalo_oa 30 | — |
| Miền | trung 46, nam 41, bac 33 | ≥ 2 |
| Persona | 12 loại: khach_da_kenh_fb_hotline 30, khach_so_gia 19, khach_mua_nhieu_mon 13, khach_ngoai_pham_vi_chuyen_may 10, khach_hoi_nhieu_khong_mua 9, khach_do_du_hoi_nguoi_nha 9, khach_hoi_ngoai_tai_lieu 6, khach_quay_lai_sau_8_thang 6, hai_nguoi_chung_sdt 6, khach_da_kenh_mau_thuan 6, khach_da_mua_doi_size 3, khach_goi_lan_3_het_kien_nhan 3 | ≥ 3 |
| Loại journey | da_kenh_tiep_noi 36, so_gia_roi_mua 19, hoi_hang_roi_bo_do 15, mua_nhieu_mon_can_tong_ket 13, hoi_hang_roi_chot 12, can_chuyen_may 10, khach_cu_quay_lai 6, hai_nguoi_chung_sdt 6, da_mua_doi_size 3 | — |
| Outcome (enum BTC) | hen_goi_lai 50, chot_don 32, khac 19, chuyen_may 10, tu_choi 9 | — |
| Lượt / session | TB 9.9, 1–23, tổng 1183 | — |
| Session đánh dấu cần audio | 60 | ≥ 40 cuộc có audio (TTS, làm riêng) |

## 3. Chất lượng (gate tự động)

| Gate | Số session | Ý nghĩa |
|---|---|---|
| chot_no_order | 0 | hard |
| mua_no_order | 3 | hard |
| pb03 | 5 | hard |
| handoff_thua | 0 | hard |
| amount | 1 | hard |
| pii | 0 | hard |
| reask | 0 | hard |
| timeout | 3 | hard |
| outcome_enum | 19 | soft |
| turns | 1 | soft |
| plan_mismatch | 35 | soft |

Kết quả: **FAIL**. Journey cần sinh lại: J006, J007, J024, J031, J032, J039, J040, J045, J048.

## 4. Hạn chế

- Khách là LLM đóng vai: lời thoại gọn và lịch sự hơn khách thật; teencode / nói ngọng chỉ có ở persona chat.
- Outcome do khách sim tự quyết nên có session lệch kế hoạch (`plan_mismatch`); giữ lại vì phản ánh hành vi tự nhiên.
- Nhãn `chua_mua`, `timeout`, `doi_size` là nhãn nội bộ của simulator, đối chiếu BTC thành `khac` (hen_goi_lai 50, chot_don 32, chua_mua 15, chuyen_may 10, tu_choi 9, timeout 3, doi_size 1).
- Chưa có audio; WER / CER đo trên bộ ASR của BTC cộng file TTS của team (làm riêng).

## 5. Thông tin cá nhân

- Tên, SĐT, Zalo / FB ID là dữ liệu seed giả của BTC (`crm_seed.json`); địa chỉ giao hàng do khách sim bịa. Không có bản ghi hay dữ liệu khách thật.
- Gate `pii` kiểm tra bằng regex của BTC (`reference_eval.py: PII_RX`): không còn CCCD / số tài khoản trong transcript.
- Khi chạy qua harness thật, SĐT / địa chỉ được thay bằng token trước khi gửi model ngoài (`core/loop/pii.py`).
