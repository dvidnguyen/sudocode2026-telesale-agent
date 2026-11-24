"""The whole-system diagram: channels → gateway → harness (brief, processing, loop with tools / MCP, guard) →
response, with long-term memory read by the Call Brief and written by consolidate.
Brand logos come from `logos/` (simple-icons, CC0); the other icons are drawn here.
Usage: python diagram_system.py OUT_DIR"""
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from svgkit import BLUE, CYAN, INK, PEACH, RED, TEAL, Svg  # noqa: E402

OUT = Path(sys.argv[1])
OUT.mkdir(parents=True, exist_ok=True)
FB, ZALO, PG, VIOLET = "#1877F2", "#0068FF", "#336791", "#7C3AED"
LOGOS = Path(__file__).resolve().parent / "logos"
# slug → brand colour (simple-icons hex)
BRANDS = {"facebook": "#0866FF", "zalo": "#0068FF", "fastapi": "#009688", "openai": "#412991",
          "postgresql": "#4169E1", "qdrant": "#DC244C", "modelcontextprotocol": "#000000"}


def logo(s, slug, cx, cy, size=30):
    """A simple-icons logo (24×24 viewBox) in its brand colour, centred on (cx, cy), on a light disc."""
    d = re.search(r'<path d="([^"]+)"', (LOGOS / f"{slug}.svg").read_text(encoding="utf-8")).group(1)
    s.add(f'<circle cx="{cx}" cy="{cy}" r="22" fill="#F3F4F6"/>')
    k = size / 24
    s.add(f'<path d="{d}" fill="{BRANDS[slug]}" transform="translate({cx - size / 2},{cy - size / 2}) scale({k:.4f})"/>')


def circle(s, cx, cy, r, fill):
    s.add(f'<circle cx="{cx}" cy="{cy}" r="{r}" fill="{fill}"/>')


def icon(s, kind, cx, cy):
    """A 44 px icon centred on (cx, cy): a brand logo when `kind` is in BRANDS, else a drawn glyph."""
    if kind in BRANDS:
        return logo(s, kind, cx, cy)
    w = 'stroke="#fff" stroke-width="3" fill="none" stroke-linecap="round" stroke-linejoin="round"'
    if kind == "phone":
        circle(s, cx, cy, 22, TEAL)
        s.add(f'<rect x="{cx - 8}" y="{cy - 13}" width="16" height="26" rx="3" {w}/>')
        s.add(f'<circle cx="{cx}" cy="{cy + 8}" r="1.6" fill="#fff"/>')
    elif kind == "facebook":
        circle(s, cx, cy, 22, FB)
        s.text(cx + 1, cy + 3, "f", size=30, weight=800, color="#fff")
    elif kind == "zalo":
        s.add(f'<rect x="{cx - 22}" y="{cy - 22}" width="44" height="44" rx="12" fill="{ZALO}"/>')
        s.text(cx, cy, "Zalo", size=13, weight=800, color="#fff")
    elif kind == "gateway":
        circle(s, cx, cy, 22, INK)
        for dy in (-8, 0, 8):
            s.add(f'<rect x="{cx - 11}" y="{cy + dy - 3}" width="22" height="6" rx="2" fill="#fff"/>')
    elif kind == "user":
        circle(s, cx, cy, 22, BLUE)
        s.add(f'<circle cx="{cx}" cy="{cy - 6}" r="6" {w}/>')
        s.add(f'<path d="M{cx - 11},{cy + 13} Q{cx},{cy - 2} {cx + 11},{cy + 13}" {w}/>')
    elif kind == "doc":
        circle(s, cx, cy, 22, PEACH)
        s.add(f'<rect x="{cx - 9}" y="{cy - 12}" width="18" height="24" rx="2" {w}/>')
        for dy in (-5, 0, 5):
            s.add(f'<line x1="{cx - 5}" y1="{cy + dy}" x2="{cx + 5}" y2="{cy + dy}" {w}/>')
    elif kind == "filter":
        circle(s, cx, cy, 22, CYAN)
        s.add(f'<path d="M{cx - 11},{cy - 9} L{cx + 11},{cy - 9} L{cx + 3},{cy + 1} L{cx + 3},{cy + 11} '
              f'L{cx - 3},{cy + 8} L{cx - 3},{cy + 1} Z" {w}/>')
    elif kind == "search":
        circle(s, cx, cy, 22, "#DC244C")
        s.add(f'<circle cx="{cx - 3}" cy="{cy - 3}" r="8" {w}/>')
        s.add(f'<line x1="{cx + 3}" y1="{cy + 3}" x2="{cx + 10}" y2="{cy + 10}" {w}/>')
    elif kind == "llm":
        circle(s, cx, cy, 22, VIOLET)
        s.add(f'<path d="M{cx},{cy - 13} Q{cx + 2},{cy - 2} {cx + 13},{cy} Q{cx + 2},{cy + 2} {cx},{cy + 13} '
              f'Q{cx - 2},{cy + 2} {cx - 13},{cy} Q{cx - 2},{cy - 2} {cx},{cy - 13} Z" fill="#fff"/>')
    elif kind == "mcp":
        circle(s, cx, cy, 22, TEAL)
        s.add(f'<rect x="{cx - 9}" y="{cy - 4}" width="18" height="12" rx="3" {w}/>')
        s.add(f'<line x1="{cx - 4}" y1="{cy - 4}" x2="{cx - 4}" y2="{cy - 11}" {w}/>')
        s.add(f'<line x1="{cx + 4}" y1="{cy - 4}" x2="{cx + 4}" y2="{cy - 11}" {w}/>')
        s.add(f'<line x1="{cx}" y1="{cy + 8}" x2="{cx}" y2="{cy + 13}" {w}/>')
    elif kind == "shield":
        circle(s, cx, cy, 22, RED)
        s.add(f'<path d="M{cx},{cy - 13} L{cx + 10},{cy - 8} L{cx + 10},{cy + 1} Q{cx + 10},{cy + 10} {cx},{cy + 14} '
              f'Q{cx - 10},{cy + 10} {cx - 10},{cy + 1} L{cx - 10},{cy - 8} Z" {w}/>')
        s.add(f'<path d="M{cx - 5},{cy} L{cx - 1},{cy + 4} L{cx + 5},{cy - 4}" {w}/>')
    elif kind == "db":
        circle(s, cx, cy, 22, PG)
        s.add(f'<ellipse cx="{cx}" cy="{cy - 8}" rx="10" ry="4" {w}/>')
        s.add(f'<path d="M{cx - 10},{cy - 8} L{cx - 10},{cy + 8} Q{cx},{cy + 14} {cx + 10},{cy + 8} L{cx + 10},{cy - 8}" {w}/>')
        s.add(f'<path d="M{cx - 10},{cy} Q{cx},{cy + 6} {cx + 10},{cy}" {w}/>')
    elif kind == "save":
        circle(s, cx, cy, 22, PG)
        s.add(f'<path d="M{cx},{cy - 11} L{cx},{cy + 6} M{cx - 7},{cy - 1} L{cx},{cy + 6} L{cx + 7},{cy - 1}" {w}/>')
        s.add(f'<line x1="{cx - 10}" y1="{cy + 12}" x2="{cx + 10}" y2="{cy + 12}" {w}/>')
    elif kind == "reply":
        circle(s, cx, cy, 22, BLUE)
        s.add(f'<path d="M{cx - 12},{cy - 9} L{cx + 12},{cy - 9} L{cx + 12},{cy + 6} L{cx - 2},{cy + 6} '
              f'L{cx - 8},{cy + 12} L{cx - 8},{cy + 6} L{cx - 12},{cy + 6} Z" {w}/>')


def card(s, x, y, w, h, kind, title, sub=None, stroke=INK, sw=2.5):
    """Box with an icon on the left, a bold title and an optional short subtitle."""
    s.add(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="12" fill="#fff" stroke="{stroke}" stroke-width="{sw}"/>')
    icon(s, kind, x + 38, y + h / 2)
    tx = x + 72
    if sub:
        s.text(tx, y + h / 2 - 11, title, size=19, weight=700, anchor="start")
        s.text(tx, y + h / 2 + 13, sub, size=14, color="#4B5563", anchor="start")
    else:
        s.text(tx, y + h / 2, title, size=19, weight=700, anchor="start")


s = Svg(1880, 900, "Agent telesale: một cuộc gọi đi qua đâu")

# channels
s.text(100, 150, "Khách liên hệ", size=17, weight=700, color="#4B5563")
card(s, 40, 175, 220, 76, "phone", "Hotline", "giọng nói → ASR")
card(s, 40, 275, 220, 76, "facebook", "Fanpage", "Messenger")
card(s, 40, 375, 220, 76, "zalo", "Zalo OA", "chat")

# gateway
card(s, 320, 270, 200, 86, "fastapi", "Gateway", "FastAPI · SSE")
for y in (213, 313, 413):
    s.edge([(260, y), (290, y), (290, 313), (320, 313)], arrow=y == 313)

# harness
s.frame(580, 120, 960, 560, "Harness", size=24)
card(s, 610, 180, 220, 80, "user", "Nhận diện", "SĐT · Zalo · FB ID")
card(s, 880, 180, 230, 80, "doc", "Call Brief", "khách đã nói gì", stroke=PEACH, sw=3)
s.edge([(830, 220), (880, 220)])

card(s, 610, 330, 220, 80, "filter", "Xử lý đầu vào", "chuẩn hóa · che PII")
card(s, 610, 450, 220, 80, "qdrant", "RAG", "Qdrant · chính sách")
s.edge([(520, 313), (550, 313), (550, 370), (610, 370)])
s.edge([(720, 410), (720, 450)])

# agent loop
s.add('<rect x="880" y="310" width="380" height="330" rx="16" fill="#F5F3FF" stroke="#7C3AED" stroke-width="2.5" '
      'stroke-dasharray="9 6"/>')
s.text(1070, 336, "Vòng lặp agent", size=18, weight=700, color=VIOLET)
card(s, 905, 360, 330, 80, "openai", "LLM", "trả lời hoặc gọi tool", stroke=VIOLET, sw=3)
card(s, 905, 530, 330, 80, "modelcontextprotocol", "Tools · MCP", "giá · kho · đơn · bộ nhớ", stroke=TEAL, sw=3)
s.edge([(1030, 440), (1030, 530)], label="gọi", at=(1005, 485), ldy=0)
s.edge([(1110, 530), (1110, 440)], label="kết quả", at=(1150, 485), ldy=0)
s.edge([(830, 490), (868, 490), (868, 415), (905, 415)])
s.edge([(940, 260), (940, 360)])

card(s, 1300, 360, 210, 80, "shield", "Guard", "Jev · luật", stroke=RED, sw=3)
s.edge([(1235, 400), (1300, 400)])
s.edge([(1405, 360), (1405, 300), (1180, 300), (1180, 360)], label="sai → viết lại", at=(1292, 282), ldy=0)

# response
card(s, 1600, 360, 240, 80, "reply", "Trả lời khách", "chữ · TTS")
s.edge([(1510, 400), (1600, 400)])
s.edge([(1720, 360), (1720, 90), (225, 90), (225, 175)], dash=True)
s.text(935, 72, "từng câu, ngay khi qua guard", size=15, color="#4B5563")

# memory
card(s, 770, 760, 300, 90, "postgresql", "Bộ nhớ dài hạn", "Postgres · mcp-memory", stroke=PG, sw=3)
card(s, 1180, 760, 300, 90, "save", "Consolidate", "lưu khi cúp máy", stroke=PG, sw=3)
s.edge([(1180, 805), (1070, 805)], label="ghi", ldy=-14)
s.edge([(850, 760), (850, 245), (880, 245)], label="đọc", at=(825, 700), ldy=0)
s.edge([(1405, 440), (1405, 720), (1330, 720), (1330, 760)], label="kết thúc cuộc gọi", at=(1500, 700), ldy=0)

s.save(OUT / "overview-system.svg")
print(f"wrote {OUT / 'overview-system.svg'}")
