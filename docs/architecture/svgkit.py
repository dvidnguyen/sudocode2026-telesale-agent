"""Shared SVG helpers for architecture diagrams (DevFest style)."""
from pathlib import Path
from xml.sax.saxutils import escape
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

    def save(self, path: Path):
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
        path.write_text(svg, encoding="utf-8")


def legend(s, x, y, items):
    for i, (color, label, dash) in enumerate(items):
        yy = y + i * 34
        d = ' stroke-dasharray="6 4"' if dash else ""
        s.add(f'<rect x="{x}" y="{yy}" width="34" height="22" rx="5" fill="#fff" stroke="{color}" stroke-width="3"{d}/>')
        s.text(x + 46, yy + 11, label, size=15, anchor="start")
