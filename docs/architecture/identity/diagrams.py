"""Generate identity diagrams (DevFest style) as SVG. Usage: python diagrams.py OUT_DIR"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "overview"))
from svgkit import BLUE, CYAN, GRAY, PEACH, RED, TEAL, Svg, legend  # noqa: E402

OUT = Path(sys.argv[1])
OUT.mkdir(parents=True, exist_ok=True)

# 1. Architecture ---------------------------------------------------------------------------
s = Svg(1640, 900, "01 · Nhận diện khách — Toàn cảnh")
s.frame(40, 150, 210, 600, "Khách liên hệ")
for i, lab in enumerate(["Gọi hotline\nbiết SĐT người gọi", "Nhắn Zalo\nbiết Zalo ID", "Nhắn Facebook\nbiết FB ID", "Web chat\nđăng nhập (sau)"]):
    y = 210 + i * 130
    s.box(62, y, 166, 84, lab, stroke=BLUE if i < 3 else GRAY, dash="6 4" if i == 3 else None, size=15)
    s.edge([(228, y + 42), (272, y + 42)], arrow=False)
s.edge([(272, 252), (272, 642)], arrow=False)
s.frame(310, 360, 230, 190, "Gateway")
s.text(425, 430, "gateway/*", size=16, weight=600)
s.text(425, 482, "gói thông tin kênh\nthành “định danh”", size=14)
s.edge([(272, 455), (310, 455)])

s.frame(600, 120, 440, 730, "Harness")
s.block(625, 170, 390, 200, "Lúc bắt máy · start_call", ["Tra xem khách là ai", "Lưu kết quả vào state.customer", "Nạp Call Brief nếu đã biết khách"])
s.block(625, 420, 390, 200, "Mỗi lượt nói · graph", ["turn: hỏi Jev, cùng lúc agent soạn nháp", "agent: trả lời sau khi có kết quả tool", "tools: CRM, đơn hàng (lọc theo trạng thái)"], color=CYAN)
s.block(625, 670, 390, 160, "core/identity", ["Luật đổi trạng thái (một chỗ duy nhất)", "Regex SĐT · che thông tin · bộ câu hỏi"], color=TEAL)
s.edge([(540, 455), (570, 455), (570, 270), (625, 270)])
s.edge([(820, 370), (820, 420)], label="mỗi lượt", at=(870, 395), ldy=0)
s.edge([(820, 620), (820, 670)])
s.edge([(1015, 345), (1030, 345), (1030, 690), (1015, 690)])

s.frame(1100, 150, 500, 470, "Dữ liệu")
data = [
    ("Postgres · state của cuộc gọi\nstate.customer: đang nói với ai", BLUE),
    ("CRM của BTC\n50 khách: SĐT, Zalo, FB, đơn hàng", BLUE),
    ("Postgres · customer_identities\nliên kết đã học: FB/Zalo/SĐT → khách", BLUE),
    ("Long-term memory\nhồ sơ + lịch sử cuộc gọi của khách", BLUE),
]
for i, (lab, c) in enumerate(data):
    s.box(1125, 200 + i * 100, 450, 76, lab, stroke=c, size=15)
s.edge([(1015, 238), (1125, 238)])
s.edge([(1015, 760), (1075, 760), (1075, 338)], arrow=False)
for y in (338, 438, 538):
    s.edge([(1075, y), (1125, y)])
s.frame(1100, 670, 500, 160, "Bên ngoài")
s.text(1350, 750, "Jev (TypeSafe): phân loại câu khách mỗi lượt\nchỉ nhận dữ liệu đã che thông tin cá nhân", size=15)
s.edge([(1015, 805), (1100, 805)])
s.save(OUT / "identity-architecture.svg")

# 2. start_call flow ------------------------------------------------------------------------
s = Svg(1640, 760, "02 · Lúc bắt máy")
s.pill(130, 340, 180, 56, "Khách gọi / nhắn")
s.box(270, 302, 230, 76, "Lấy định danh của kênh\nSĐT / Zalo ID / FB ID", size=15)
s.box(550, 302, 240, 76, "Tra liên kết đã học\n(FB này từng là C017?)", size=15)
s.box(840, 302, 220, 76, "Tra CRM với\nmọi định danh", size=16, weight=600)
s.edge([(220, 340), (270, 340)])
s.edge([(500, 340), (550, 340)])
s.edge([(790, 340), (840, 340)])
s.diamond(1200, 340, 110, 62, "Các nguồn\nchỉ tới ai?")
s.edge([(1060, 340), (1090, 340)])
s.box(1380, 312, 200, 56, "Đã biết khách", stroke=BLUE, size=18, weight=600)
s.edge([(1310, 340), (1380, 340)], label="1 người", at=(1345, 322), ldy=0)
s.box(1095, 130, 210, 74, "Chưa biết khách\ntạo hồ sơ tạm N-…", stroke=RED, size=15)
s.edge([(1200, 278), (1200, 204)], label="không ai", at=(1215, 245), ldy=0, lanchor="start")
s.box(1060, 480, 280, 96, "Chưa chắc là ai\nSĐT dùng chung, hoặc\ncác nguồn chỉ tới người khác nhau", stroke=PEACH, size=15)
s.edge([(1200, 402), (1200, 480)], label="nhiều người", at=(1215, 440), ldy=0, lanchor="start")
s.pill(1480, 167, 200, 56, "Nạp Call Brief")
s.edge([(1480, 312), (1480, 195)])
s.add('<path d="M270,270 L270,258 L1580,258 L1580,270" fill="none" stroke="#6B7280" stroke-width="1.5"/>')
s.text(700, 242, "⏱ tất cả bước này tính vào thời gian nạp Call Brief (≤ 5 s) · không gọi LLM", size=14, color="#374151")
s.frame(40, 640, 1560, 90)
s.text(820, 685, "Kết quả lưu vào state.customer   ·   Chưa chắc: agent hỏi “dạ cho em hỏi mình là cô Loan hay chị Dung ạ?”   ·   Chưa biết: phục vụ như khách mới", size=15)
legend(s, 60, 120, [(BLUE, "Đã biết (known)", False), (PEACH, "Chưa chắc (ambiguous)", False), (RED, "Chưa biết (unknown)", False)])
s.save(OUT / "identity-start-call.svg")

# 3. per-turn identify node ------------------------------------------------------------------
s = Svg(1800, 1230, "03 · Trong lúc nói chuyện")
s.pill(580, 120, 260, 56, "Khách vừa nói một câu")
s.edge([(580, 148), (580, 170), (140, 170), (140, 230)])
s.edge([(580, 170), (580, 200)])
s.box(20, 230, 240, 110, "Bản nháp của agent\nprompt từ trạng thái hiện tại\n(chạy cùng lúc với 1–4)", stroke=CYAN, size=14)
s.box(430, 200, 300, 64, "1 · Regex bắt số điện thoại", size=16)
s.edge([(580, 264), (580, 300)])
s.box(430, 300, 300, 72, "2 · Che tên mọi người đã xét\n(kể cả người đã loại) · SĐT → [PHONE_n]", size=14)
s.edge([(580, 372), (580, 408)])
s.box(430, 408, 300, 72, "3 · Hỏi Jev (1 request)\nbộ câu hỏi theo trạng thái", stroke=TEAL, size=16)
s.edge([(580, 480), (580, 508)])
s.diamond(580, 570, 130, 62, "4 · Xác suất rơi\nvào vùng nào?")
s.box(285, 700, 190, 84, "Code đổi state.customer\nđã biết · gạch ứng viên\nlệch hồ sơ", stroke=BLUE, size=13)
s.box(485, 700, 190, 84, "Gợi ý cho agent (hint)\nkhông đổi hồ sơ", stroke=PEACH, size=13)
s.box(685, 700, 190, 84, "Không đổi gì\n(Jev lỗi / quá thời gian)", stroke=GRAY, size=13)
s.edge([(450, 570), (380, 570), (380, 700)], label="chắc chắn", at=(415, 552), ldy=0)
s.edge([(580, 632), (580, 700)], label="lưng chừng", at=(590, 666), ldy=0, lanchor="start")
s.edge([(710, 570), (780, 570), (780, 700)], label="thấp / lỗi", at=(745, 552), ldy=0)
for x in (380, 580, 780):
    s.edge([(x, 784), (x, 820)], arrow=False)
s.edge([(380, 820), (780, 820)], arrow=False)
s.edge([(580, 820), (580, 858)])
s.diamond(580, 920, 170, 62, "Khối “Khách hàng”\ntrong prompt có đổi?")
s.edge([(140, 340), (140, 920), (410, 920)], label="bản nháp", at=(150, 640), ldy=0, lanchor="start")
s.box(480, 1010, 200, 56, "Giữ bản nháp", size=16)
s.edge([(580, 982), (580, 1010)], label="không", at=(590, 996), ldy=0, lanchor="start")
s.box(790, 1010, 220, 70, "Huỷ bản nháp\nagent sinh lại với prompt mới", stroke=PEACH, size=14)
s.edge([(750, 920), (900, 920), (900, 1010)], label="có", at=(825, 902), ldy=0)
s.edge([(580, 1066), (580, 1100)], arrow=False)
s.edge([(900, 1080), (900, 1100)], arrow=False)
s.edge([(580, 1100), (900, 1100)], arrow=False)
s.edge([(740, 1100), (740, 1132)])
s.pill(740, 1160, 260, 56, "Agent trả lời khách")
s.frame(960, 130, 800, 600, "Bộ câu hỏi gửi Jev theo trạng thái")
rows = [
    ("Chưa chắc", PEACH, "speaker: A / B / người khác / chưa rõ\ndenied_A, denied_B: có phủ nhận không\nagent_asked_who: agent đã hỏi chưa\nphone_owner_n: mỗi SĐT trong câu"),
    ("Đã biết", BLUE, "denies_owner: có phủ nhận chủ hồ sơ không\nphone_owner_n: mỗi SĐT trong câu"),
    ("Lệch hồ sơ", RED, "speaker: chủ hồ sơ / người khác / chưa rõ\nagent_asked_who · phone_owner_n"),
    ("Chưa biết", RED, "phone_owner_n: của mình / người khác / chưa rõ\nchỉ gọi Jev khi câu có SĐT"),
]
for i, (label, color, qs) in enumerate(rows):
    y = 190 + i * 130
    s.box(985, y, 170, 100, label, stroke=color, size=17, weight=600)
    s.text(1180, y + 50, qs, size=15, anchor="start")
s.edge([(730, 444), (960, 444)], label="chọn theo trạng thái", dash=True)
s.frame(960, 770, 800, 160)
s.text(1360, 850, "Jev chỉ phán đoán, code quyết định mở hồ sơ của ai\n"
       "Câu trả lời gửi khách luôn dựa trên trạng thái sau bước 4\n"
       "Phần lớn lượt không đổi gì: TTFT ≈ max(Jev, agent)\n"
       "Không stream bản nháp: chờ Jev xong mới stream", size=15)
s.save(OUT / "identity-turn.svg")

# 4. state machine -------------------------------------------------------------------------
s = Svg(1300, 640, "04 · Trạng thái của khách")
s.box(80, 270, 230, 80, "Chưa biết", stroke=RED, size=22, weight=600)
s.box(535, 130, 230, 80, "Chưa chắc", stroke=PEACH, size=22, weight=600)
s.box(990, 270, 230, 80, "Đã biết", stroke=BLUE, size=22, weight=600)
s.box(535, 450, 230, 80, "Lệch hồ sơ", stroke=RED, size=22, weight=600, dash="8 5")
s.edge([(310, 310), (990, 310)], label="khách đưa SĐT của mình, có trong CRM", at=(650, 310))
s.edge([(765, 170), (1105, 170), (1105, 270)], label="chắc chắn là 1 ứng viên", at=(935, 170))
s.edge([(535, 170), (195, 170), (195, 270)], label="không phải ai trong số đó", at=(365, 170))
s.edge([(1060, 350), (1060, 475), (765, 475)], label="phủ nhận / tự nhận người khác", at=(912, 475))
s.edge([(765, 505), (1150, 505), (1150, 350)], label="xác nhận đúng là chủ hồ sơ", at=(958, 505), ldy=16)
s.edge([(535, 490), (195, 490), (195, 350)], label="không phải chủ hồ sơ", at=(365, 490))
s.edge([(250, 270), (250, 195), (535, 195)], label="SĐT của mình, nhiều hồ sơ", at=(392, 195), ldy=16)
s.text(650, 232, "trả lời không rõ → giữ nguyên", size=14, color="#374151")
s.text(650, 580, "Lúc bắt máy: các nguồn chỉ 1 người → Đã biết · nhiều người (dùng chung / mâu thuẫn) → Chưa chắc · không ai → Chưa biết", size=15, color="#374151")
s.text(650, 610, "Sau đó chỉ đổi khi Jev trả về vùng chắc chắn · người đã loại được giữ trong ruled_out qua mọi lần đổi", size=15, color="#374151")
s.save(OUT / "identity-states.svg")
print("ok", sorted(p.name for p in OUT.iterdir()))
