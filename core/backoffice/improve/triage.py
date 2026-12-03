"""Cause suggestions for the C.5 review screens: rules only, no model call. A person always decides.

`suggest_gap` reads one knowledge-gap question and the turns it was raised on and suggests TH1 (`knowledge_gap`,
optionally as a human handoff), TH3 (`tool`) or TH4 (`unclear`). Telling TH1 from TH2 (`retrieval`) needs a search
of the knowledge base and a judgement on what it finds; rules do not do that, so those cases get no category.

`queue_exclusions` leaves out of the priority queue what needs no model to rule out (mis-heard text, staff-only
numbers, repeats); whether the shop data holds an answer is for `gap_judge`. It only filters what is listed: nothing is deleted, and the "all data" view still shows every candidate with the reason.

`is_false_reask` spots the guard `reask` rule removing a question that asks for a NEW value (the item to exchange
to), which is not asking again for something already known.
"""
from __future__ import annotations

import re
import unicodedata

from core.agent.observe import ABSTAIN_RX

HIGH, MEDIUM, LOW = "high", "medium", "low"

# Accented Vietnamese on purpose: folded, "thuộc" (belongs) reads like "thuốc" (medicine).
MEDICAL_RX = re.compile(
    r"dị ứng|\bbệnh\b|\bthuốc\b|bác sĩ|dược sĩ|y tế|sức khỏe|sức khoẻ|mang thai|cho con bú|sinh non|hen suyễn|"
    r"bị hen|tiểu đường|chàm sữa|hô hấp", re.I)
HUMAN_RX = re.compile(
    r"(gặp|nói chuyện với)[^.?!]{0,20}(nhân viên|người thật|quản lý)|hotline|tổng đài viên|khiếu nại", re.I)
HAGGLE_RX = re.compile(
    r"\bbớt\b|giảm thêm|rẻ hơn|đắt (quá|thế|vậy)|(bên|chỗ|shop) (kia|khác)|giá (nhập|vốn|sàn)|giữ giá", re.I)
SMALL_TALK_RX = re.compile(r"^(alo|a lô|hello|hi|xin chào|chào|ok(e)?|cảm ơn|cám ơn|thanks?)\b[^?]{0,25}$", re.I)
ORDER_RX = re.compile(
    r"đơn hàng|vận đơn|mã đơn|đơn (của )?(anh|chị|em|tôi|mình|đó|này|đã|hôm)|đơn[^.?!]{0,40}(ở đâu|đến đâu|tới đâu|"
    r"trạng thái|sao rồi)", re.I)
PRICE_STOCK_RX = re.compile(
    r"\bgiá\b|bao nhiêu tiền|còn hàng|hết hàng|có hàng|tồn kho|khuyến mãi|giảm giá|còn (size|màu|cỡ)", re.I)
# A question about the replacement ("đổi sang mẫu nào", "mẫu mới") asks for a value nobody has given yet.
NEW_VALUE_RX = re.compile(
    r"đổi (sang|qua|lấy|thành)|muốn đổi|(mẫu|size|màu|sản phẩm|địa chỉ|loại) mới", re.I)
WRITE_TOOLS = ("order.create", "order.update", "privacy.delete_data")
# What `_observed` (core/backoffice/improve) takes as the agent not knowing.
UNSURE_RX = re.compile(ABSTAIN_RX.pattern + r"|chưa thể xác nhận", re.I)
# The same words when the agent could not make out the customer, or apologises for an unclear earlier answer.
NOT_UNDERSTOOD_RX = re.compile(
    r"nghe[^.?!,]{0,25}chưa rõ|chưa rõ ý\b|chưa rõ lắm\b(?!\s+(về|phần))|"
    r"chưa rõ (anh|chị)(/(anh|chị))? (muốn )?hỏi|thông tin trước[^.?!]{0,15}chưa rõ", re.I)
# Words that only ever mean staff-only numbers (KM-06, the internal purchasing notes). "giá nhập khẩu" is not one.
INTERNAL_RX = re.compile(r"giá (nhập(?!\s*khẩu)|vốn|sàn)|biên (lợi nhuận|lãi)|tiền lãi của shop", re.I)
# Words that do not tell two questions apart.
FILLER_WORDS = frozenset("khách hỏi bên em anh chị mình có không còn nào thì vậy thế gì ạ á nha nhé à ơi".split())
EXCLUSION_REASONS = {
    "noise": "Chữ nghe sai: một từ lặp lại nhiều lần.",
    "not_understood": "Agent chưa nghe hoặc chưa hiểu khách, hoặc đang xin lỗi: không phải thiếu kiến thức.",
    "internal": "Hỏi thông tin nội bộ: không được đưa vào tài liệu cho trợ lý.",
    "duplicate": "Trùng với câu hỏi đã ghi theo lượt trong cùng cuộc gọi.",
}
# Left out by the rules above: judging them again would only cost money.
RULE_CODES = frozenset(EXCLUSION_REASONS)


# The checks that run in code, for the rules page: what the AI judge does not decide.
CODE_RULES = [
    {"id": "CODE-NOISE", "when": "Trước AI", "title": "Một từ lặp lại nhiều lần (chữ nghe sai) thì không vào hàng đợi"},
    {"id": "CODE-HEARD", "when": "Trước AI",
     "title": "Chỉ vì trợ lý nói chưa nghe rõ hoặc xin lỗi thì không vào hàng đợi"},
    {"id": "CODE-INTERNAL", "when": "Trước AI", "title": "Câu hỏi giá nhập, giá vốn, giá sàn, lợi nhuận không vào hàng đợi"},
    {"id": "CODE-DUP", "when": "Trước AI", "title": "Bản tóm tắt cuối cuộc trùng câu đã ghi theo lượt thì gộp"},
    {"id": "CODE-QUOTE", "when": "Sau AI",
     "title": "AI nói dữ liệu đã có thì phải chỉ đúng mã tài liệu và trích câu có thật, nếu không vẫn giữ câu"},
    {"id": "CODE-KNOWN", "when": "Sau AI",
     "title": "AI nói nhóm đã xác nhận chưa có thì phải đúng tài liệu đã bổ sung và đúng câu trong đó"},
    {"id": "CODE-CONFLICT", "when": "Sau AI",
     "title": "AI báo thiếu dữ kiện nhưng lại dẫn luật “không rõ” thì loại là không rõ (trừ câu y tế)"},
    {"id": "CODE-MERGE", "when": "Gộp câu",
     "title": "Các câu AI xác định cùng một dữ kiện hiện thành một dòng, đếm số cuộc đã hỏi; người duyệt tách được. "
              "Câu y tế không bao giờ bị gộp hay ẩn"},
    {"id": "CODE-THUMBS", "when": "Gộp câu",
     "title": "👎 bấm đúng lượt máy đã ghi (giữ nguyên câu của khách, lượt đó chỉ có 1 câu) thì gộp vào dòng đó"},
    {"id": "CODE-REPEAT", "when": "Gộp câu",
     "title": "Câu đã bổ sung tài liệu mà cuộc gọi sau đó vẫn không được trả lời thì quay lại, gắn nhãn Tái phạm"},
    {"id": "CODE-PRIORITY", "when": "Xếp thứ tự",
     "title": "P0: tái phạm hoặc y tế · P1: từ 2 cuộc cùng hỏi, hoặc có cuộc gọi kết thúc bằng khách từ chối / "
              "phải chuyển người · P2: còn lại"},
    {"id": "CODE-PUBLISH", "when": "Khi xuất bản", "title": "Chặn nội dung có giá nhập, giá sàn, lợi nhuận"},
    {"id": "CODE-HEALTH", "when": "Khi xuất bản",
     "title": "Câu y tế: người duyệt phải xác nhận đó là thông tin hãng công bố, không phải lời tư vấn"},
]


def needs_official_fact(question: str | None, tags: list | None = None) -> bool:
    """A health question may only become a document as a published fact, never as advice."""
    return "health" in (tags or []) or bool(MEDICAL_RX.search(_nfc(question)))


def _nfc(text: str | None) -> str:
    return unicodedata.normalize("NFC", text or "").strip()


def _noise(text: str) -> str | None:
    """Why the text looks like mis-heard speech; only the obvious case (one word over and over)."""
    words = re.findall(r"\w+", text.lower())
    if len(words) >= 5:
        top = max(set(words), key=words.count)
        if words.count(top) / len(words) >= 0.6:
            return f"từ “{top}” lặp {words.count(top)}/{len(words)} lần"
    return None


def _result(category: str | None, confidence: str | None, reason: str, check: str, *,
            evidence: list[str] | None = None, handoff: bool = False) -> dict:
    return {"category": category, "handoff": handoff, "confidence": confidence, "reason": reason,
            "check": check, "evidence": evidence or []}


def _tool_evidence(turns: list[dict], status: str) -> list[str]:
    return [f"Lượt {t.get('turn')}: {c.get('name')} {status} — {str(c.get('summary') or '')[:120]}"
            for t in turns for c in t.get("tool_calls") or [] if c.get("status") == status]


def suggest_gap(question: str | None, turns: list[dict] | None = None, highlight_turns: list[int] | None = None) -> dict:
    """Suggested cause of one knowledge-gap candidate. `turns`: the call as `format_ui_turns` shapes it;
    only the turns the candidate was raised on count as evidence."""
    q = _nfc(question)
    if not q:
        return _result(None, None, "Không có nội dung câu hỏi.", "Mở cuộc gọi để xem khách hỏi gì.")
    marked = set(highlight_turns or [])
    raised = [t for t in turns or [] if t.get("turn") in marked]

    if noise := _noise(q):
        return _result("unclear", HIGH, "Câu có vẻ là chữ nghe sai, không phải câu hỏi.",
                       "Nghe lại hoặc xem lượt trước và sau.", evidence=[noise])
    if m := MEDICAL_RX.search(q) or HUMAN_RX.search(q):
        return _result("knowledge_gap", HIGH, "Câu hỏi y tế hoặc cần người thật: không đưa câu trả lời vào sổ tay.",
                       "Agent có chuyển máy ở cuộc này không?", handoff=True, evidence=[f"cụm “{m.group(0)}”"])
    if m := HAGGLE_RX.search(q):
        return _result("unclear", MEDIUM, "Mặc cả, so giá hoặc hỏi thông tin nội bộ: ngoài phạm vi bổ sung tài liệu.",
                       "Agent có từ chối đúng chính sách không?", evidence=[f"cụm “{m.group(0)}”"])
    if SMALL_TALK_RX.search(q):
        return _result("unclear", MEDIUM, "Câu chào hoặc xã giao.", "Xác nhận khách không hỏi gì thêm.")

    topic = ORDER_RX.search(q) or PRICE_STOCK_RX.search(q)
    errors, empties = _tool_evidence(raised, "error"), _tool_evidence(raised, "empty")
    if errors:
        return _result("tool", HIGH if topic else MEDIUM, "Có công cụ báo lỗi ở lượt được ghi nhận.",
                       "Tham số truyền vào đúng chưa? Lỗi có làm agent thiếu dữ liệu không?", evidence=errors)
    if topic:
        source = "order.status" if ORDER_RX.search(q) else "công cụ giá và tồn kho"
        return _result("tool", MEDIUM, f"Thông tin này phải lấy từ {source}, không viết cứng vào sổ tay.",
                       "Agent có gọi công cụ không, tham số và kết quả ra sao?",
                       evidence=[f"cụm “{topic.group(0)}”", *empties])
    if empties:
        return _result("tool", LOW, "Công cụ tìm kiếm trả về rỗng ở lượt được ghi nhận.",
                       "Gõ sai tên hoặc mã, hay shop không bán mặt hàng này?", evidence=empties)

    docs = sorted({d.get("chunk_id") for t in raised for d in t.get("retrieved_docs") or [] if d.get("chunk_id")})
    return _result(None, None, "Chưa đủ cơ sở: cần phân biệt thiếu tài liệu (TH1) với tìm chưa trúng (TH2).",
                   "Tìm trong kho tri thức: có đoạn trả lời được thì TH2, không có thì TH1.",
                   evidence=[f"Tài liệu đã lấy: {', '.join(docs)}"] if docs else [])


def _only_not_understood(occurrences: list[dict]) -> bool:
    """True when the reply text is the only signal and every "unsure" phrase in it is about not following the
    customer. A reply with no such phrase in its stored 240 characters is kept."""
    if any(o.get("source_type") != "agent_uncertainty" for o in occurrences):
        return False
    for reply in (_nfc(o.get("evidence")) for o in occurrences):
        if not NOT_UNDERSTOOD_RX.search(reply) or UNSURE_RX.search(NOT_UNDERSTOOD_RX.sub(" ", reply)):
            return False
    return True


def _content_words(question: str | None) -> set[str]:
    return set(re.findall(r"\w+", _nfc(question).lower())) - FILLER_WORDS


def queue_exclusions(items: list[dict]) -> dict[str, dict]:
    """`items`: candidates as {id, call_ref, question, approved, occurrences}. Returns id -> {code, reason} for the
    candidates to leave out. Reviewed candidates and manual proposals (no occurrences) are never left out."""
    codes: dict[str, str] = {}
    open_items = [i for i in items if not i.get("approved") and i.get("occurrences")]
    for item in open_items:
        if _noise(_nfc(item.get("question"))):
            codes[item["id"]] = "noise"
        elif _only_not_understood(item["occurrences"]):
            codes[item["id"]] = "not_understood"
        elif INTERNAL_RX.search(_nfc(item.get("question"))):
            codes[item["id"]] = "internal"
    # The end-of-call summary rewrites a question already raised on its turn; keep the one that points at the turn.
    for item in open_items:
        summary_only = all(o.get("source_type") == "consolidate" and o.get("turn") is None for o in item["occurrences"])
        if item["id"] in codes or not summary_only or not item.get("call_ref"):
            continue
        words = _content_words(item.get("question"))
        for other in items:
            if (other["id"] in codes or other.get("call_ref") != item["call_ref"]
                    or not any(o.get("turn") is not None for o in other.get("occurrences") or [])):
                continue
            asked = _content_words(other.get("question"))
            if len(asked) >= 3 and asked <= words:
                codes[item["id"]] = "duplicate"
                break
    return {cid: {"code": code, "reason": EXCLUSION_REASONS[code]} for cid, code in codes.items()}


def publish_blocker(question: str | None, answer: str | None) -> str | None:
    """Why this text must not become a document the agent reads, or None. A code gate: it holds even when the AI
    judge or the reviewer misses it."""
    if INTERNAL_RX.search(_nfc(question)) or INTERNAL_RX.search(_nfc(answer)):
        return "Không được đưa giá nhập, giá sàn hay lợi nhuận (thông tin nội bộ) vào tài liệu cho trợ lý."
    return None


def is_false_reask(guard_events: list[dict] | None) -> bool:
    """True when every `reask` removal in the turn dropped a question about a new value, and no other guard rule
    fired: the guard blocked a question the agent had to ask."""
    events = [e for e in guard_events or [] if e.get("kinds")]
    if not events or any(set(e["kinds"]) != {"reask"} for e in events):
        return False
    removed = [_nfc(e.get("removed")) for e in events]
    return all(
        any(NEW_VALUE_RX.search(s) for s in re.split(r"(?<=[.!?])\s+", text) if s.endswith("?")) for text in removed)


def written_without_error(tool_calls: list[dict] | None) -> list[str]:
    """Names of the tools in the turn that changed something and succeeded."""
    return [c["name"] for c in tool_calls or []
            if c.get("name") in WRITE_TOOLS and c.get("status") not in ("error", "empty")]
