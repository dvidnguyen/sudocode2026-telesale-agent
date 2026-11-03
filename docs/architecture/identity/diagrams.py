"""Generate identity diagrams (DevFest style) as SVG."""
import sys
from pathlib import Path
from xml.sax.saxutils import escape

OUT = Path(sys.argv[1])
OUT.mkdir(parents=True, exist_ok=True)
FONT = "Inter, 'Segoe UI', Helvetica, Arial, sans-serif"
INK = "#111111"
BLUE, CYAN, TEAL, RED, PEACH, GRAY = "#4285F4", "#4FC3F7", "#12B5A6", "#EF5350", "#F6B26B", "#9CA3AF"
PEACH_FILL = "#F9CB9C"


class Svg:
    def __init__(self, w, h, title):
        self.w, self.h, self.items = w, h, []
        self.title(title)

    def add(self, s):
        self.items.append(s)

    def text(self, x, y, lines, size=16, weight=400, color=INK, anchor="middle", lh=1.25):
        if isinstance(lines, str):
            lines = lines.split("\n")
        n = len(lines)
        y0 = y - (n - 1) * size * lh / 2
        spans = "".join(
            f'<tspan x="{x}" y="{y0 + i * size * lh:.1f}">{escape(l)}</tspan>' for i, l in enumerate(lines)
        )
        self.add(
            f'<text font-family="{FONT}" font-size="{size}" font-weight="{weight}" fill="{color}" '
            f'text-anchor="{anchor}" dominant-baseline="central">{spans}</text>'
        )

    def title(self, label):
        w = 24 + len(label) * 11.5
        self.add(
            f'<rect x="40" y="24" width="{w:.0f}" height="54" rx="27" fill="url(#grad)" stroke="{INK}" stroke-width="2"/>'
        )
        self.text(40 + w / 2, 51, label, size=24, weight=500)
        self.text(self.w - 40, 51, "> $udo Code_", size=20, color="#6B7280", anchor="end")

    def frame(self, x, y, w, h, label=None, size=22):
        self.add(
            f'<rect x="{x}" y="{y}" width="{w}" height="{h}" fill="none" stroke="{INK}" stroke-width="2" stroke-dasharray="10 7"/>'
        )
        if label:
            self.text(x + w / 2, y + 30, label, size=size, weight=700)

    def block(self, x, y, w, h, label, subs, color=BLUE, sub_h=40, gap=10):
        self.add(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" fill="{color}"/>')
        self.text(x + w / 2, y + 26, label, size=21, weight=700, color="#ffffff")
        sy = y + 52
        for s in subs:
            self.add(f'<rect x="{x + 16}" y="{sy}" width="{w - 32}" height="{sub_h}" fill="#ffffff"/>')
            self.text(x + w / 2, sy + sub_h / 2, s, size=15)
            sy += sub_h + gap

    def box(self, x, y, w, h, label, stroke=INK, fill="#ffffff", size=16, weight=400, sw=3, color=INK, dash=None):
        d = f' stroke-dasharray="{dash}"' if dash else ""
        self.add(
            f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="8" fill="{fill}" stroke="{stroke}" stroke-width="{sw}"{d}/>'
        )
        self.text(x + w / 2, y + h / 2, label, size=size, weight=weight, color=color)

    def pill(self, cx, cy, w, h, label):
        self.add(f'<rect x="{cx - w / 2}" y="{cy - h / 2}" width="{w}" height="{h}" rx="8" fill="{INK}"/>')
        self.text(cx, cy, label, size=19, weight=500, color="#ffffff")

    def diamond(self, cx, cy, hw, hh, label, size=15):
        pts = f"{cx},{cy - hh} {cx + hw},{cy} {cx},{cy + hh} {cx - hw},{cy}"
        self.add(f'<polygon points="{pts}" fill="{PEACH_FILL}"/>')
        self.text(cx, cy, label, size=size)

    def edge(self, pts, label=None, at=None, dash=False, arrow=True, lsize=14, lanchor="middle", ldy=-12):
        d = " ".join(f"{'M' if i == 0 else 'L'}{x},{y}" for i, (x, y) in enumerate(pts))
        m = ' marker-end="url(#arr)"' if arrow else ""
        da = ' stroke-dasharray="8 6"' if dash else ""
        self.add(f'<path d="{d}" fill="none" stroke="{INK}" stroke-width="2.4"{da}{m}/>')
        if label:
            x, y = at if at else ((pts[0][0] + pts[1][0]) / 2, (pts[0][1] + pts[1][1]) / 2)
            self.text(x, y + ldy, label, size=lsize, color="#374151", anchor=lanchor)

    def save(self, name):
        defs = (
            '<defs><marker id="arr" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="8" markerHeight="8" '
            f'orient="auto-start-reverse"><path d="M0,0 L10,5 L0,10 z" fill="{INK}"/></marker>'
            '<linearGradient id="grad" x1="0" x2="1" y1="0" y2="0"><stop offset="0" stop-color="#3B82F6"/>'
            '<stop offset="1" stop-color="#2DD4BF"/></linearGradient></defs>'
        )
        svg = (
            f'<svg xmlns="http://www.w3.org/2000/svg" width="{self.w}" height="{self.h}" viewBox="0 0 {self.w} {self.h}">'
            f'{defs}<rect width="100%" height="100%" fill="#ffffff"/>' + "".join(self.items) + "</svg>"
        )
        (OUT / name).write_text(svg, encoding="utf-8")


def legend(s, x, y, items):
    for i, (color, label, dash) in enumerate(items):
        yy = y + i * 34
        d = ' stroke-dasharray="6 4"' if dash else ""
        s.add(f'<rect x="{x}" y="{yy}" width="34" height="22" rx="5" fill="#fff" stroke="{color}" stroke-width="3"{d}/>')
        s.text(x + 46, yy + 11, label, size=15, anchor="start")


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
s.block(625, 420, 390, 200, "Mỗi lượt nói · graph", ["identify: soi câu khách (SĐT, tên)", "agent: trả lời theo thông tin khách", "tools: tra CRM (đã che dữ liệu nhạy cảm)"], color=CYAN)
s.block(625, 670, 390, 160, "core/identity", ["Luật đổi trạng thái (một chỗ duy nhất)", "Bắt SĐT, so tên · decide() sau này"], color=TEAL)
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
s.frame(1100, 670, 500, 160, "Bên ngoài (tuỳ chọn, sau)")
s.text(1350, 750, "Jev: hỗ trợ các quyết định mơ hồ\nchạy thử song song, đã che PII", size=15)
s.edge([(1015, 805), (1100, 805)], dash=True)
s.save("identity-architecture.svg")

# 2. start_call flow ------------------------------------------------------------------------
s = Svg(1640, 760, "02 · Lúc bắt máy")
s.pill(130, 340, 180, 56, "Khách gọi / nhắn")
s.box(270, 302, 230, 76, "Lấy định danh của kênh\nSĐT / Zalo ID / FB ID", size=15)
s.box(550, 302, 240, 76, "Tra liên kết đã học\n(FB này từng là C017?)", size=15)
s.box(840, 302, 220, 76, "Tra CRM", size=16, weight=600)
s.edge([(220, 340), (270, 340)])
s.edge([(500, 340), (550, 340)])
s.edge([(790, 340), (840, 340)])
s.diamond(1200, 340, 100, 58, "Tìm được\nmấy hồ sơ?")
s.edge([(1060, 340), (1100, 340)])
s.box(1380, 312, 200, 56, "Đã biết khách", stroke=BLUE, size=18, weight=600)
s.edge([(1300, 340), (1380, 340)], label="1")
s.box(1095, 130, 210, 74, "Chưa biết khách\ntạo hồ sơ tạm N-…", stroke=RED, size=15)
s.edge([(1200, 282), (1200, 204)], label="0", at=(1215, 245), ldy=0, lanchor="start")
s.diamond(1200, 540, 110, 62, "Kênh nhắn (Zalo/FB)\nchỉ ra 1 người?")
s.edge([(1200, 398), (1200, 478)], label="≥ 2", at=(1215, 438), ldy=0, lanchor="start")
s.edge([(1310, 540), (1480, 540), (1480, 368)], label="có", at=(1395, 540))
s.box(800, 506, 220, 68, "Chưa chắc là ai\n(SĐT dùng chung)", stroke=PEACH, size=15)
s.edge([(1090, 540), (1020, 540)], label="không", at=(1055, 522), ldy=0)
s.pill(1480, 167, 200, 56, "Nạp Call Brief")
s.edge([(1480, 312), (1480, 195)])
s.add('<path d="M270,270 L270,258 L1580,258 L1580,270" fill="none" stroke="#6B7280" stroke-width="1.5"/>')
s.text(700, 242, "⏱ tất cả bước này tính vào thời gian nạp Call Brief (≤ 5 s) · không gọi LLM", size=14, color="#374151")
s.frame(40, 640, 1560, 90)
s.text(820, 685, "Kết quả lưu vào state.customer   ·   Chưa chắc: agent hỏi “dạ cho em hỏi mình là cô Loan hay chị Dung ạ?”   ·   Chưa biết: phục vụ như khách mới", size=15)
legend(s, 60, 120, [(BLUE, "Đã biết (known)", False), (PEACH, "Chưa chắc (ambiguous)", False), (RED, "Chưa biết (unknown)", False)])
s.save("identity-start-call.svg")

# 3. per-turn identify node ------------------------------------------------------------------
s = Svg(1500, 1040, "03 · Trong lúc nói chuyện")
s.pill(380, 140, 230, 56, "Khách vừa nói một câu")
s.diamond(380, 260, 100, 56, "Đang biết\nkhách chưa?", size=15)
s.edge([(380, 168), (380, 204)])
# known branch
s.diamond(720, 260, 125, 62, "Khách xưng tên\nkhác hồ sơ?")
s.edge([(480, 260), (595, 260)], label="đã biết")
s.box(900, 230, 250, 60, "Không làm gì\n(hầu hết các lượt)", stroke=GRAY, size=15)
s.edge([(845, 260), (900, 260)], label="không", at=(872, 240), ldy=0)
s.box(580, 360, 280, 70, "Lệch hồ sơ\nngừng dùng hồ sơ cũ · hỏi lại khách", stroke=RED, size=15)
s.edge([(720, 322), (720, 360)], label="có", at=(735, 341), ldy=0, lanchor="start")
# unknown branch
s.diamond(380, 530, 105, 58, "Trong câu\ncó SĐT không?")
s.edge([(380, 316), (380, 472)], label="chưa biết", at=(395, 400), ldy=0, lanchor="start")
s.box(280, 650, 200, 60, "Không làm gì", stroke=GRAY, size=15)
s.edge([(380, 588), (380, 650)], label="không", at=(395, 619), ldy=0, lanchor="start")
s.diamond(720, 530, 110, 58, "SĐT này là\ncủa người gọi?")
s.edge([(485, 530), (610, 530)], label="có")
s.diamond(1020, 530, 95, 55, "Có trong\nCRM không?")
s.edge([(830, 530), (925, 530)], label="có")
s.box(1170, 482, 290, 96, "Đã biết khách\nnhớ liên kết · gộp hồ sơ tạm\nnạp Call Brief ngay lượt này", stroke=BLUE, size=15)
s.edge([(1115, 530), (1170, 530)], label="có", at=(1142, 510), ldy=0)
s.box(920, 650, 200, 64, "Ghi SĐT vào hồ sơ tạm\nvẫn là khách mới", stroke=GRAY, size=15)
s.edge([(1020, 585), (1020, 650)], label="không", at=(1035, 617), ldy=0, lanchor="start")
s.box(610, 650, 220, 70, "Là SĐT người nhận hàng\nlưu để giao hàng\nkhông đổi người gọi", stroke=TEAL, size=14)
s.edge([(720, 588), (720, 650)], label="không", at=(735, 619), ldy=0, lanchor="start")
# ambiguous branch
s.edge([(280, 260), (130, 260), (130, 830), (270, 830)], label="chưa chắc", at=(140, 545), ldy=0, lanchor="start")
s.diamond(380, 830, 110, 62, "Tên khách nói\nkhớp 1 người?")
s.box(280, 950, 200, 64, "Đã biết khách\nnạp Call Brief ngay", stroke=BLUE, size=15)
s.edge([(380, 892), (380, 950)], label="có", at=(395, 921), ldy=0, lanchor="start")
s.diamond(720, 830, 100, 56, "Đã hỏi\n2 lần chưa?")
s.edge([(490, 830), (620, 830)], label="không")
s.box(920, 798, 240, 64, "Coi như khách mới\nkhông dùng hồ sơ của ai", stroke=RED, size=15)
s.edge([(820, 830), (920, 830)], label="có")
s.box(620, 950, 200, 64, "Hỏi lại 1 câu", stroke=PEACH, size=15)
s.edge([(720, 886), (720, 950)], label="không", at=(735, 918), ldy=0, lanchor="start")
legend(s, 1190, 140, [(BLUE, "Thành đã biết", False), (PEACH, "Vẫn chưa chắc", False), (RED, "An toàn: bỏ hồ sơ cũ", False),
                      (TEAL, "Lưu thông tin, giữ người", False), (GRAY, "Không đổi gì", False)])
s.frame(1180, 330, 290, 110)
s.text(1325, 385, "Xong bước này mới tới agent\ntrả lời, nên câu trả lời\nluôn dùng thông tin mới nhất", size=14)
s.save("identity-turn.svg")

# 4. state machine -------------------------------------------------------------------------
s = Svg(1300, 640, "04 · Trạng thái của khách")
s.box(80, 270, 230, 80, "Chưa biết", stroke=RED, size=22, weight=600)
s.box(535, 130, 230, 80, "Chưa chắc", stroke=PEACH, size=22, weight=600)
s.box(990, 270, 230, 80, "Đã biết", stroke=BLUE, size=22, weight=600)
s.box(535, 450, 230, 80, "Lệch hồ sơ", stroke=RED, size=22, weight=600, dash="8 5")
s.edge([(310, 310), (990, 310)], label="khách đưa SĐT của mình, có trong CRM", at=(650, 310))
s.edge([(765, 170), (1105, 170), (1105, 270)], label="khách xác nhận tên", at=(935, 170))
s.edge([(535, 170), (195, 170), (195, 270)], label="hỏi 2 lần vẫn không rõ", at=(365, 170))
s.edge([(1060, 350), (1060, 475), (765, 475)], label="khách xưng tên khác hồ sơ", at=(912, 475))
s.edge([(765, 505), (1150, 505), (1150, 350)], label="xác nhận đúng là chủ hồ sơ", at=(958, 505), ldy=16)
s.edge([(535, 490), (195, 490), (195, 350)], label="không phải chủ hồ sơ", at=(365, 490))
s.text(650, 590, "Lúc bắt máy: tìm được 1 hồ sơ → Đã biết · 2 hồ sơ → Chưa chắc · không có → Chưa biết", size=15, color="#374151")
s.save("identity-states.svg")
print("ok", sorted(p.name for p in OUT.iterdir()))
