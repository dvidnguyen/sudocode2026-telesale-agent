# Module `core/speech`: Text Normalization (TN) Cho TTS Tiếng Việt

Tài liệu chi tiết về kiến trúc, cơ chế hoạt động và hướng dẫn sử dụng module Text Normalization (TN) thuộc thư mục `core/speech`.

---

## 1. Giới thiệu & Mục đích

Module `core/speech` chịu trách nhiệm **chuẩn hoá văn bản (Forward Text Normalization - TN) trước khi đưa vào mô hình Text-to-Speech (TTS)** trong hệ thống trợ lý ảo telesale AI.

```mermaid
flowchart LR
    A["Agent LLM Reply<br/>(vd: Giá 5.200.000đ, OD600001)"] --> B["core.speech.normalize()<br/>(Text Normalization)"]
    B --> C["Spoken Text<br/>(vd: Giá năm triệu hai trăm ngàn...)"]
    C --> D["TTS Engine<br/>(Voice Generator)"]
    C --> E["Audio Dataset Builder<br/>(Tạo dữ liệu huấn luyện)"]
```

### Tại sao cần Text Normalization cho TTS?
- Các mô hình TTS tiếng Việt (Vbee, FPT, Coqui, ElevenLabs, v.v.) thường phát âm kém hoặc đọc sai các định dạng: số tiền (`5.200.000đ`, `4tr8`, `500k`), số điện thoại (`0917223456`), mã đơn hàng / SKU (`OD600001`, `AIR-2ND-50`), đơn vị đo (`m²`, `kg`, `ml`, `dB`), ngày giờ (`20/10/2026`, `19:30`, `9-11h`) và tên thương hiệu tiếng Anh (`AirPure X`, `Xiaomi`, `Lock&Lock`).
- Module này chuyển đổi triệt để các ký hiệu và từ viết tắt thành **chữ viết phát âm tự nhiên (spoken words)**, đồng thời hỗ trợ linh hoạt **phương ngữ Bắc - Nam**.

### Cả hai chiều dùng chung một bảng (cập nhật 2026-11-12)

`core/speech` không còn chỉ có chiều ra. Nó có cả **chiều vào**: `itn.py` đổi lời nói (kết quả ASR) về số, mã và tên (`"năm triệu rưỡi"` → `5.500.000đ`, `"ô đê sáu trăm ngàn không trăm lẻ một"` → `OD600001`). `core/normalization` gọi bước này ở stage 2, thay cho `StructuredITN`. Hai chiều dùng chung `lexicon.json`, nên tên nào đọc được thì cũng đổi ngược lại được. `entities.py` lấy entity theo đúng key trong `asr/ground_truth.json` của BTC. Hàm này dùng cho cả đáp án lẫn kết quả ASR. Cách đo và kết quả xem ở `docs/architecture/voice/audio.md`.

---

## 2. Cấu trúc thư mục

```
core/speech/
├── __init__.py           # Export API công khai (normalize, read_int, Dialect, TNResult...)
├── lexicon.json          # Từ điển thương hiệu, mã, chữ cái & từ mượn; itn_aliases, itn_skip cho chiều ngược
├── numbers.py            # Thuật toán chuyển số thành chữ theo phương ngữ Bắc/Nam
├── tn.py                 # Engine chuẩn hoá chính (Regex rules + Token replacement)
├── itn.py                # Chiều ngược: lời nói → số, mã, tên (ITN)
├── entities.py           # Entity (price_vnd, phone, order_id, date, time, room_area_m2, payment, sku)
└── tests/
    ├── test_tn.py
    └── test_itn.py       # gồm test khứ hồi TN → ITN
```

---

## 3. Chi tiết các thành phần

### 3.1. `numbers.py` – Đọc số tiếng Việt theo phương ngữ

Phụ trách quy đổi các con số thành chữ phát âm chuẩn ngữ pháp tiếng Việt:

- **Hỗ trợ 2 phương ngữ (`Dialect = "bac" | "nam"`)**:
  - Hàng nghìn: Miền Bắc dùng **"nghìn"**, miền Nam dùng **"ngàn"**.
  - Số 0 ở hàng chục: Miền Bắc dùng **"linh"** (vd: *một trăm linh năm*), miền Nam dùng **"lẻ"** (vd: *một trăm lẻ năm*).
- **Quy tắc ngữ âm biến âm tiếng Việt**:
  - `mốt` khi hàng chục > 1 (21: *hai mươi mốt* vs 11: *mười một*).
  - `tư` khi hàng chục > 1 (24: *hai mươi tư* vs 14: *mười bốn*).
  - `lăm` khi ở hàng đơn vị có hàng chục (15: *mười lăm*, 105: *một trăm linh năm*).
- **Các hàm chính**:
  - `read_int(n: int, dialect: Dialect = "bac") -> str`: Đọc số nguyên tới hàng tỷ, triệu, nghìn.
  - `read_digits(s: str) -> str`: Đọc tách từng chữ số (phù hợp cho số điện thoại, số CCCD, mã số dài).
  - `read_number(s: str, dialect: Dialect = "bac") -> str`: Đọc số nguyên hoặc số thập phân có dấu `,` hoặc `.` (vd: `"6.2"` -> *"sáu phẩy hai"*).

---

### 3.2. `lexicon.json` – Từ điển phiên âm và thuật ngữ

Bao gồm 3 phần chính, được đồng bộ theo tập ground-truth của BTC:

1. **`terms`**: Bản đồ chuyển đổi các tên riêng, thương hiệu, từ viết tắt sang phiên âm tiếng Việt:
   - Tên sản phẩm: `"AirPure X"` -> `"e pia x"`, `"Xiaomi Smart 4 Lite"` -> `"xao mi smart 4 lai"`.
   - Thương hiệu: `"Lock&Lock"` -> `"lóc en lóc"`, `"Karofi"` -> `"ka rô phi"`, `"Panasonic"` -> `"pa na sô níc"`.
   - Địa danh & viết tắt: `"TP.HCM"` / `"TPHCM"` -> `"thành phố Hồ Chí Minh"`, `"COD"` -> `"cê ô đê"`, `"SĐT"` -> `"số điện thoại"`.
2. **`letters`**: Phiên âm từng chữ cái tiếng Anh/Việt khi đánh vần mã sản phẩm (`A` -> `"a"`, `B` -> `"bê"`, `F` -> `"ép"`, `S` -> `"ét"`, v.v.).
3. **`loanwords`**: Danh sách từ mượn thông dụng trong telesale thương mại điện tử (`freeship`, `voucher`, `order`, `combo`, `size`, `shipper`,...).

---

### 3.3. `tn.py` – Engine chuẩn hoá quy tắc (Regex + Safe Replacement)

Module xử lý trung tâm với các đặc điểm kiến trúc nổi bật:

#### A. Kỹ thuật Private Use Area Tokenization
Để tránh lỗi phổ biến trong xử lý chuỗi: **quy tắc sau khớp đè lên kết quả của quy tắc trước**, `tn.py` sử dụng các ký tự thuộc Unicode Private-Use Plane (`0xF0000` đến `0xFFFFD`) làm placeholder tạm:
1. Khi một quy tắc Regex khớp, kết quả `Span` được lưu vào mảng `spans`.
2. Vị trí khớp được tạm thay thế bằng một ký tự đặc biệt `chr(_MARK_BASE + index)`.
3. Sau khi tất cả các quy tắc đã quét xong, một lượt pass duy nhất sẽ giải mã các placeholder thành chuỗi đọc (`spoken`).

#### B. Thứ tự ưu tiên của quy tắc (`_rules`)
Các quy tắc được áp dụng tuần tự từ cụ thể đến tổng quát:
1. **Lexicon Terms**: Khớp tên thương hiệu và thuật ngữ dài nhất trước (`longest first`).
2. **Mã đơn hàng**: `OD(\d+)` -> `"ô đê + [số đọc]"`.
3. **Mã SKU / Ký hiệu viết hoa**: `AIR-2ND-50`, `TS16` -> Đánh vần chữ cái và đọc số qua `spell_code()`.
4. **Số điện thoại**: `(\+84|0)\d{9,10}` -> Đọc từng chữ số rời rạc.
5. **Khoảng ngày & Ngày tháng**: `1-2/10`, `20/10/2026` -> `"hai mươi tháng mười năm..."`.
6. **Khoảng giờ & Giờ giấc**: `9-11h`, `19:30`, `7h`, `10 giờ 30 phút`.
7. **Tiền tệ chuẩn**: `5.200.000đ`, `1.500.000 VNĐ`.
8. **Tiền tệ văn nói / viết tắt**: `4tr8` -> *"bốn triệu tám"*, `500k` -> *"năm trăm nghìn/ngàn"*.
9. **Tiền tệ định lượng**: `9 triệu`, `1,5 triệu`, `500 nghìn`.
10. **Đơn vị đo lường**: `25m²`, `6.2L`, `2kg` (tự đổi: Bắc dùng *"cân"*, Nam dùng *"ký"*).
11. **Khoảng số**: `1-2` -> *"một đến hai"*, đặc biệt `1-1` -> *"một đổi một"*.
12. **Số thuần**: Các con số còn lại được chuyển thành từ ngữ tương ứng.

#### C. Đối tượng dữ liệu đầu ra:
```python
@dataclass(frozen=True)
class Span:
    kind: str      # 'money', 'phone', 'order_id', 'date', 'time', 'lexicon', ...
    source: str    # Văn bản gốc (vd: '5.200.000đ')
    spoken: str    # Dạng phát âm (vd: 'năm triệu hai trăm ngàn')
    value: Any     # Giá trị đã parse (vd: 5200000)

@dataclass
class TNResult:
    text: str          # Văn bản hoàn chỉnh đã chuẩn hoá
    spans: list[Span]  # Danh sách tất cả các thực thể đã được thay thế
```

---

## 4. Hướng dẫn sử dụng

### 4.1. Chuẩn hoá phát biểu của Agent trước TTS

```python
from core.speech import normalize

# Giọng miền Nam
res_nam = normalize("Giá chỉ 5.200.000đ, tặng kèm 2kg đường, giao TP.HCM", dialect="nam")
print(res_nam.text)
# Output: "Giá chỉ năm triệu hai trăm ngàn, tặng kèm hai ký đường, giao thành phố Hồ Chí Minh"

# Giọng miền Bắc
res_bac = normalize("Bên em còn 500k, giao 1-2 ngày lúc 19:30", dialect="bac")
print(res_bac.text)
# Output: "Bên em còn năm trăm nghìn, giao một đến hai ngày lúc mười chín giờ ba mươi"
```

### 4.2. Trích xuất thông tin thực thể (Entity Value Extraction)

Nhờ thuộc tính `.spans`, ta có thể đồng thời lấy được các thực thể đã chuẩn hoá mà không cần parser thứ hai:

```python
result = normalize("Mã OD600001 tổng 4tr8 đã xác nhận", dialect="bac")

for span in result.spans:
    print(f"Loại: {span.kind} | Gốc: {span.source} | Đọc: {span.spoken} | Giá trị: {span.value}")

# Output:
# Loại: order_id | Gốc: OD600001 | Đọc: ô đê sáu trăm nghìn không trăm linh một | Giá trị: OD600001
# Loại: money    | Gốc: 4tr8     | Đọc: bốn triệu tám                             | Giá trị: 4800000
```

### 4.3. Đọc số riêng biệt

```python
from core.speech import read_int, read_digits, read_number

print(read_int(105, dialect="bac"))      # "một trăm linh năm"
print(read_int(105, dialect="nam"))      # "một trăm lẻ năm"
print(read_digits("0917223456"))        # "không chín một bảy hai hai ba bốn năm sáu"
print(read_number("6.2"))               # "sáu phẩy hai"
```

---

## 5. Kiểm thử & Đảm bảo chất lượng

Module có sẵn bộ test tự động tại `core/speech/tests/test_tn.py`:

```bash
python -m pytest core/speech/tests/test_tn.py -v
```

### Tiêu chí nghiệm thu đã kiểm chứng:
- [x] Đọc đúng toàn bộ hệ số thập phân, tiền tệ, số âm, số 0 hàng chục, biến âm (mốt, tư, lăm).
- [x] Phân biệt rõ ràng phương ngữ Bắc (`nghìn`, `linh`, `cân`) vs Nam (`ngàn`, `lẻ`, `ký`).
- [x] Phiên âm thương hiệu & thiết bị theo đúng guideline cuộc thi (`AirPure`, `Xiaomi`, `Lock&Lock`, `Panasonic`,...).
- [x] Không còn ký tự số chưa được chuyển đổi sau khi qua bộ lọc (`test_no_digits_left_on_mixed_turn`).
