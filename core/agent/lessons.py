"""Approved lessons in the prompt (C.5 M2, Reflection). Off unless a lessons file is configured.

The file is written by `core/backoffice/improve/reflection.py` after a person approved a lesson; this module only reads
it. `HARNESS_LESSONS=<path>` turns it on. A turn whose customer voices an objection gets at most `MAX_LESSONS` active
lessons of that objection, at the end of the prompt (the cached head does not change). No file, no objection or no
active lesson → the prompt is exactly what it was.
"""

from __future__ import annotations

from contextvars import ContextVar
import json
import re
from pathlib import Path

from langchain_core.messages import BaseMessage, HumanMessage

from config.env import optional_env
from core.agent.normalize import fold

MAX_LESSONS = 2
OBJECTION_LABELS = {"dat_qua": "chê đắt", "so_gia": "so giá nơi khác", "can_hoi_nguoi_nha": "cần hỏi người nhà",
                    "chua_can": "chưa cần ngay", "khong_tin": "chưa tin hàng / shop",
                    "needs": "nhu cầu và chọn sản phẩm", "care": "chăm sóc và chuyển tiếp"}
# Same labels as the `objection` fact of the observe step; rules, so the model call does not wait for anything.
OBJECTIONS: dict[str, re.Pattern] = {
    "care": re.compile(r"hoi lai|da noi|cho lau|mat kien nhan|goi lai|chuyen (may|nhan vien)"),
    "dat_qua": re.compile(r"\b(dat qua|mac qua|hoi dat|dat the|dat vay|dat ghe|gia cao|chat qua|khong du tien|vuot ngan sach|qua tam tien)\b"),
    "so_gia": re.compile(r"(ben kia|shopee|lazada|tiki|tiktok|cho khac|shop khac|cua hang khac|tren mang|dien may xanh)"
                         r"[^.?!]{0,40}(re hon|thap hon|gia|ban|co)|re hon ben|ben kia re"),
    "can_hoi_nguoi_nha": re.compile(r"hoi (y kien )?(vo|chong|ong xa|ba xa|nguoi nha|me|ba|bo|con|gia dinh|nha|anh ay|chi ay)\b"
                                    r"|ban (lai )?voi (vo|chong|nha|gia dinh|ong xa|ba xa)|de (chi|anh|em|co|chu|minh|toi) (ban|hoi)"),
    "chua_can": re.compile(r"chua can|de sau|tinh sau|chua co nhu cau|chua gap|thang sau|cuoi nam|khi nao can|de (chi|anh|em|minh|toi) (xem|suy nghi|tinh)( them)?"),
    "khong_tin": re.compile(r"hang (gia|nhai|dom)|khong tin|lua dao|co chinh hang (khong|ko)|that (khong|ko)\b|uy tin (khong|ko)"),
    # Generic product-selection words must not hide a specific price/family concern.
    "needs": re.compile(r"phan van|tu van|chon (mau|san pham)|nhu cau|phu hop|khac nhau"),
}
LESSON_OVERRIDE: ContextVar[list[dict] | None] = ContextVar("lesson_experiment", default=None)

_cache: dict[str, tuple[float, list[dict]]] = {}


def objection_of(text: str) -> str | None:
    """The objection a customer turn voices, or None."""
    folded = fold(text)
    return next((label for label, rx in OBJECTIONS.items() if rx.search(folded)), None)


def active_lessons() -> list[dict]:
    """Active lessons of the configured file; [] when off or unreadable. Re-read when the file changes."""
    override = LESSON_OVERRIDE.get()
    if override is not None:
        return override
    if optional_env("HARNESS_LESSON_LIBRARY", "false").lower() == "true":
        import psycopg
        from core.memory.config import MemoryConfig
        try:
            with psycopg.connect(MemoryConfig().postgres_uri, connect_timeout=3) as conn:
                rows = conn.execute("SELECT document FROM public.sales_lessons").fetchall()
            active = []
            for (row,) in rows:
                snapshot = row.get("active_snapshot")
                if snapshot:
                    active.append(snapshot)
                elif row.get("status") == "active":
                    active.append(row)
            return sorted(active, key=lambda row: row["id"])
        except psycopg.Error:
            return []
    path = optional_env("HARNESS_LESSONS", "")
    if not path:
        return []
    try:
        mtime = Path(path).stat().st_mtime
        if path not in _cache or _cache[path][0] != mtime:
            data = json.loads(Path(path).read_text(encoding="utf-8"))
            _cache[path] = (mtime, [x for x in data.get("lessons", []) if x.get("status") == "active"])
    except (OSError, ValueError):
        return []
    return _cache[path][1]


def lessons_block(messages: list[BaseMessage]) -> str:
    """Prompt block for the last customer turn; "" when there is nothing to say."""
    lessons = active_lessons()
    last = messages[-1] if messages else None
    text = next((m.text for m in reversed(messages) if isinstance(m, HumanMessage)), "") if last is not None else ""
    objection = objection_of(text) if lessons else None
    mine = [x for x in lessons if x.get("objection") == objection][:MAX_LESSONS] if objection else []
    if not mine:
        return ""
    lines = [f"## Bài học đã duyệt (khách {OBJECTION_LABELS[objection]})"]
    for x in mine:
        lines.append(f"- [{x['id']} v{x.get('version', 1)}] {x['lesson']}" + (f" Tránh: {x['avoid']}." if x.get("avoid") else ""))
    lines.append("Dùng khi hợp với câu khách vừa nói; playbook và chính sách của shop luôn được ưu tiên.")
    return "\n".join(lines)
