# Sửa bộ đo (observer rules), vòng 1A, 2026-11-21

Vòng 1A của kế hoạch đóng M1 (xem `docs/eval/how-to-run.md`): sửa cách trích claim trong `core/agent/observe.py`, không đụng agent. Theo `docs/eval/protocol.md` mục 3, sửa bộ đo làm ở vòng riêng; `_observer_version` (mã băm của `observe.py`) tự đổi, nên số trước và sau vòng này **không so trực tiếp**.

## Cách kiểm

Mỗi lượt trong trace cũ được dựng lại từ những gì trace giữ (lời khách, tool call và kết quả, câu trả lời), rồi chạy qua **cả hai** bản `observe.py` với cùng đầu vào. Mọi khác biệt là của bộ đo, không phải do agent chạy lại. Chỉ tính claim do luật trích (giá, KM, tồn kho, freeship, số ngày đổi trả / giao, bảo hành, phí); claim do model thêm không có trong cả hai bên. Không gọi model, không tốn chi phí.

```bash
cp core/agent/observe.py /tmp/observe_before.py   # bản trước khi sửa: lấy từ git, commit 545fa33
python -m eval.runners.claims_replay --scenarios eval/testsets/public \
    --trace eval/runs/2026-11-17-dev91-r2/full.jsonl --old /tmp/observe_before.py --show-changes
python -m eval.runners.claims_report --scenarios eval/testsets/public --trace <trace> --only wrong   # mọi claim sai, không giới hạn 20
```

Chấm giống `hallucination_rate` của BTC: claim chỉ tính khi tên field nằm trong `ground_truth_facts`.

## Kết quả (rule claims, tập public, trace cũ)

| Trace | Claim tính điểm: trước → sau | Claim sai: trước → sau | Giá & KM sai: trước → sau |
|---|---|---|---|
| `2026-11-17-dev91-r2` | 370 → 361 | 13 → 6 | 1/134 → 0/132 |
| `2026-11-17-dev-c5` | 321 → 314 | 18 → 13 | 6/121 → 6/120 |

- **Không có claim nào từ đúng thành sai** (0 ở cả hai trace).
- Số claim tính điểm giảm 7–9: một phần là claim sai bị bỏ, phần còn lại là claim đúng không còn quy được (đúng cho mọi chỉ số "bớt claim": HR tốt lên một phần vì mẫu số nhỏ lại). Báo cáo phải kèm số claim tính điểm.
- Đây là số trên **tập public đã dùng để sửa** và trace cũ; chỉ chứng minh bộ đo bỏ đúng những lỗi nhắm tới, không phải ước lượng HR trên tập mới.

## Đã sửa (đều có test trong `core/agent/tests/test_observe.py`)

| Lỗi bộ đo | Ca | Sửa |
|---|---|---|
| Phủ định freeship đi qua dấu phẩy: "không cần điện, miễn phí giao" thành freeship = false | J010 | `NO_FREESHIP_RX` không vượt dấu phẩy |
| "bình không được miễn phí giao riêng" (một món) bị coi là freeship của cả đơn | J078, J092 | Cụm "... riêng" không tạo claim; không làm mất câu "máy được miễn phí giao" cùng câu |
| "chưa có thông tin ... không có khuyến mãi freeship" thành freeship = false | J102 | Câu có ABSTAIN thì không tạo claim phủ định |
| `return_days` lấy từ "hoàn tiền trong 3–5 ngày", "đổi trả trong 1–2 ngày làm việc", "30 ngày nếu lỗi do nhà sản xuất" | J091, J105, J116, J084, J026 | `_is_return_window` loại thời gian hoàn tiền, ngày làm việc và cửa sổ đổi do lỗi nhà sản xuất. "7 ngày nếu lỗi kỹ thuật" vẫn là cửa sổ đổi trả, vẫn tính |
| Biến thể trùng tên sản phẩm cha làm lệch sản phẩm chính; giá áo gắn nhầm vào `price_vnd` | J145 | `focus_sku_of`: SKU có cùng bộ từ trong tên là cùng sản phẩm |
| "40m2" do model ghi thành `size` | J064 | `_parse_note`: số kèm m² / mét vuông là `room_area_m2` |

## Chưa sửa ở bộ đo (và vì sao)

| Ca | Nguyên nhân thật |
|---|---|
| J009 call_2 | Khách so sánh "con này" (sản phẩm trong brief) với Karofi; focus là sản phẩm khách nêu tên. Muốn sửa phải đoán ý so sánh, rủi ro cao hơn lợi |
| J078, J103 call_1/2 | Agent không tìm ra sản phẩm chính (Moaz, Spectra S1) nên chỉ báo giá phụ kiện. Lỗi agent / tool, không phải bộ đo |
| J018 call_2 | Brief của cuộc không có đôi giày (lỗi ghi bộ nhớ), nên không có sản phẩm chính để gán |
| J067, J145 call_1, J101, J125 | Giá agent nói khác `ground_truth_facts` (KM hết hạn, giá đổi): HR thật |
| J086 call_2 (3 lượt) | Agent tự nói freeship cho đơn dưới ngưỡng: HR thật (sửa ở vòng 1B) |

Chưa thử cách "claim mơ hồ thì gắn `:SKU`" cho mọi lượt nhiều sản phẩm: nó làm mất cả claim đúng lẫn sai, che số thay vì sửa.

## Kiểm lại trước khi dùng cho báo cáo

- `observer_agreement.py` trên một trace với hai model observer, so với lần 2026-11-19 (`eval/runs/2026-11-19-observer-deepseek/agreement.json`), để chắc phần model không đổi.
- Chạy lại `claims_replay` sau mỗi lần sửa thêm `observe.py` (mỗi lần là một `_observer_version` mới).
