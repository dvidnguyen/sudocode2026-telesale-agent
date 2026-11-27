"""Generate input-pipeline diagrams (DevFest style) as SVG. Usage: python diagrams.py OUT_DIR"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "overview"))
from svgkit import BLUE, CYAN, GRAY, RED, TEAL, Svg, legend  # noqa: E402

OUT = Path(sys.argv[1])
OUT.mkdir(parents=True, exist_ok=True)

# 1. Audio and text, one road ---------------------------------------------------------------
s = Svg(1800, 1060, "01 · Đầu vào của khách — audio và text chung một đường")

s.frame(40, 120, 420, 420, "Kênh gọi điện (audio)")
s.pill(250, 190, 250, 56, "Khách nói")
s.box(70, 250, 360, 70, "core/asr · AudioPreprocessor\n16 kHz mono, giới hạn 1 giờ / 100 MB", size=14)
s.edge([(250, 218), (250, 250)])
s.block(70, 345, 360, 170, "ASR · Whisper large-v3-turbo", [
    "prompt theo domain · cắt đoạn 30 s",
    "GPU khi có (CUDA / MPS), không thì CPU",
], color=BLUE)
s.edge([(250, 320), (250, 345)])

s.frame(40, 580, 420, 200, "Kênh chat (text)")
s.pill(250, 650, 290, 56, "Khách nhắn Zalo / Fanpage")
s.text(250, 730, "teencode, không dấu, '5tr2', 'ship cod k'", size=14, color="#374151")

s.frame(520, 120, 760, 830, "normalize_text · core/agent/normalize.py")
s.box(550, 180, 700, 70, "① Teencode (luật C2)\nko → không · bn → bao nhiêu · đc → được · giữ mã viết hoa (DC, USB, COD)", stroke=CYAN, size=14)
s.block(550, 280, 700, 350, "② core.normalization · TextNormalizer", [
    "dọn Unicode, khoảng trắng",
    "ITN core.speech: chữ → tiền, SĐT, mã đơn, ngày giờ, m², COD, tên SP",
    "sửa domain: màu, size, tên theo catalog",
    "model seq2seq (yammdd) — TẮT trong harness",
    "kiểm literal: model không được đổi số / mã",
], color=BLUE, sub_h=46)
s.box(550, 690, 700, 60, "③ Số còn sót bằng chữ → số   (hai mươi tư tháng → 24 tháng)", stroke=CYAN, size=15)
s.box(550, 780, 700, 60, "④ Đơn vị: m² / mét vuông → m2   (router, guard đang đọc dạng này)", stroke=CYAN, size=15)
s.edge([(900, 250), (900, 280)])
s.edge([(900, 630), (900, 690)])
s.edge([(900, 750), (900, 780)])
s.text(900, 890, "chạy 2 lần cho cùng kết quả · lỗi thì trả lại câu gốc, không chặn lượt khách", size=14, color="#374151")

s.edge([(430, 430), (490, 430), (490, 215), (550, 215)], label="text thô", at=(500, 200), ldy=0, lanchor="end")
s.edge([(395, 650), (490, 650), (490, 215)], label="", arrow=False)

s.frame(1330, 120, 430, 520, "Harness")
s.box(1360, 180, 370, 90, "pii.redact\nSĐT → [PHONE_n] · địa chỉ → [ADDRESS_n]\nCCCD / STK → ****1234", stroke=RED, size=14, weight=600)
s.box(1360, 300, 370, 70, "perceive (chạy lại bước chuẩn hóa)\n→ retrieve → turn → tools ⇄ agent → guard", size=14)
s.pill(1545, 420, 300, 56, "Agent trả lời")
s.box(1360, 480, 370, 120, "trace: text gốc + _customer_text_norm\ncustomer_input_mode\n(asr_transcript / chat / clean)", stroke=GRAY, size=13)
s.edge([(1250, 860), (1300, 860), (1300, 225), (1360, 225)], label="chuẩn hóa xong mới che PII", at=(1272, 662), ldy=0, lanchor="end")
s.edge([(1545, 270), (1545, 300)])
s.edge([(1545, 370), (1545, 392)])

s.frame(1330, 680, 430, 270, "Chiều ra (voice, M2)")
s.box(1360, 740, 370, 80, "TN core.speech: 4.890.000đ →\n'bốn triệu tám trăm chín mươi ngàn'", stroke=TEAL, size=14)
s.box(1360, 850, 370, 70, "TTS (ZeroTTS) → khách nghe", stroke=TEAL, size=14)
s.edge([(1545, 820), (1545, 850)])
s.edge([(1695, 420), (1780, 420), (1780, 780), (1730, 780)], dash=True)

s.frame(40, 980, 1720, 60)
s.text(900, 1010, "core/speech/lexicon.json dùng chung cho cả 2 chiều: tên nào TTS đọc được thì ITN đổi ngược lại được", size=15)
legend(s, 60, 800, [(BLUE, "model / pipeline chính", False), (CYAN, "luật", False), (RED, "che PII", False),
                    (TEAL, "chiều ra", False), (GRAY, "ghi lại", False)])
s.save(OUT / "input-overview.svg")

# 2. One sentence, step by step --------------------------------------------------------------
s = Svg(1800, 900, "02 · Một câu đi qua normalize_text")
cols = [("Kênh audio (Whisper Turbo chép lời)", BLUE, [
    ("ASR", "anh lấy Air Pure Y 5 triệu 2,\nsố không chín một bảy hai hai ba bốn năm sáu"),
    ("① teencode", "(không có gì để đổi)"),
    ("② ITN + domain", "anh lấy AirPure Y 5.200.000đ,\nsố 0917223456"),
    ("③ ④", "(không đổi)"),
    ("pii.redact", "anh lấy AirPure Y 5.200.000đ,\nsố [PHONE_1]"),
]), ("Kênh chat (Zalo / Fanpage)", CYAN, [
    ("tin nhắn", "sp nay co ship cod k a, gia 5tr2\nphòng hai mươi mét vuông"),
    ("① teencode", "sp nay co ship cod không a,\ngia 5tr2 phòng hai mươi mét vuông"),
    ("② ITN + domain", "sản phẩm nay co ship COD không a (câu hỏi, không phải mã COD-0),\ngia 5tr2 phòng 20m²"),
    ("③ ④", "sản phẩm nay co ship COD không a, gia 5tr2 phòng 20m2"),
    ("pii.redact", "(không có SĐT, giữ nguyên)"),
])]
for c, (title, color, rows) in enumerate(cols):
    x = 60 + c * 870
    s.frame(x, 120, 820, 720, title)
    for i, (step, text) in enumerate(rows):
        y = 180 + i * 128
        s.box(x + 25, y, 170, 90, step, stroke=color, size=15, weight=700)
        s.box(x + 225, y, 570, 90, text, size=14, sw=2)
        if i:
            s.edge([(x + 110, y - 38), (x + 110, y)])
s.text(900, 865, "Kết quả chạy thật (2026-11-12). Entity kênh audio: sku SKU-AP-Y · price_vnd 5200000 · SĐT đã che — cùng hàm core.speech.entities dùng để chấm ASR",
       size=14, color="#374151")
s.save(OUT / "input-sentence.svg")
print("wrote", OUT)
