"""C.5: the agreed rules for raising a knowledge gap, kept in one file (`config/c5_raise_rules.json`).

The gap judge builds its prompt from this file and `/c5/rules` shows the same content, so what the screen says is
what the model is told. The yes/no fields and the verdict logic stay in `gap_judge`.
"""
from __future__ import annotations

import json
import os
from datetime import date
from pathlib import Path
from tempfile import NamedTemporaryFile

RULES_FILE = Path(__file__).resolve().parents[3] / "config" / "c5_raise_rules.json"
ACTIONS = ("raise", "skip")
BASIS_TYPES = ("btc", "btc_inferred", "team")  # written by BTC | the team's reading of BTC | the team's own rule


def load_rules(path: Path | None = None) -> dict:
    rules = json.loads((path or RULES_FILE).read_text(encoding="utf-8"))
    cases = rules.get("cases") or []
    ids = [c.get("id") for c in rules.get("conditions", []) + cases]
    topics = rules.get("topics") or []
    topic_ids = [topic.get("id") for topic in topics]
    if (type(rules.get("version")) is not int or not cases or len(ids) != len(set(ids))
            or any(c.get("action") not in ACTIONS or c.get("basis_type") not in BASIS_TYPES or not c.get("guidance")
                   for c in cases)):
        raise ValueError("c5_raise_rules.json: version, unique ids and action / basis_type / guidance are required")
    if (not topics or len(topic_ids) != len(set(topic_ids)) or "health" not in topic_ids
            or any(not t.get("id") or not t.get("label") or not t.get("guidance") for t in topics)
            or type(rules.get("topics_since_version")) is not int or not rules.get("topic_guidance")):
        raise ValueError("c5_raise_rules.json: topics, guidance and their starting version are required")
    return rules


def edit_rules(current: dict, edits: dict) -> dict:
    """Apply changes to editable fields while retaining ids, actions and compatibility metadata."""
    updated = {**current}
    for section in ("cases", "topics"):
        entries = edits.get(section) or []
        by_id = {entry["id"]: entry for entry in entries}
        known = {entry["id"] for entry in current[section]}
        if len(by_id) != len(entries) or not by_id.keys() <= known:
            raise ValueError("Bản nháp có mã luật hoặc chủ đề bị trùng hoặc không hợp lệ.")
        updated[section] = [{**entry, **by_id.get(entry["id"], {})} for entry in current[section]]
    if edits.get("topic_guidance") is not None:
        updated["topic_guidance"] = edits["topic_guidance"]
    if updated != current:
        updated.update(version=current["version"] + 1, updated=date.today().isoformat())
    return updated


def write_rules(rules: dict, path: Path | None = None) -> None:
    """Replace the rules atomically so an in-flight judge reads a complete revision."""
    path = path or RULES_FILE
    tmp = None
    try:
        with NamedTemporaryFile("w", encoding="utf-8", dir=path.parent, delete=False) as stream:
            tmp = Path(stream.name)
            json.dump(rules, stream, ensure_ascii=False, indent=2)
            stream.write("\n")
        os.replace(tmp, path)
    finally:
        if tmp is not None:
            tmp.unlink(missing_ok=True)


def validate_topic(topic, rules: dict) -> str | None:
    return topic if isinstance(topic, str) and any(t["id"] == topic for t in rules["topics"]) else None


def recorded_topic(verdict: dict, rules: dict) -> str | None:
    """Read a saved topic, with a compatibility mapping for pre-topic verdicts."""
    if verdict.get("verdict") != "knowledge_gap":
        return None
    if topic := validate_topic(verdict.get("topic"), rules):
        return topic
    version = verdict.get("rules_version")
    if type(version) is not int or version >= rules["topics_since_version"]:
        return None
    if "health" in (verdict.get("tags") or []):
        return "health"
    return next((t["id"] for t in rules["topics"] if verdict.get("rule") in t.get("legacy_rules", [])), None)


# What a person should do next. Code picks it from the verdict, so the same verdict always gets the same label.
NEXT_STEPS = {
    "add_doc": ("Bổ sung tài liệu", "Hỏi người phụ trách hoặc tra tài liệu của hãng, rồi bổ sung kèm nguồn."),
    "specialist": ("Chuyển người chuyên môn",
                   "Để người chuyên môn trả lời. Chỉ bổ sung nếu là thông số hãng công bố, có nguồn."),
    "system_data": ("Cần tra dữ liệu hệ thống", "Dữ liệu thay đổi liên tục: tra hệ thống, không ghi vào tài liệu."),
    "fix_agent": ("Sửa trợ lý", "Lỗi của trợ lý: sửa cách nó tìm hoặc trả lời, không viết thêm tài liệu."),
    "fix_added": ("Xem lại tài liệu đã bổ sung",
                  "Đã có tài liệu mà trợ lý vẫn chưa trả lời được: kiểm tra tài liệu đủ ý chưa, hoặc sửa trợ lý."),
    "known": ("Đã biết: chưa có", "Nhóm đã ghi nhận là chưa có thông tin. Cập nhật tài liệu đó khi có nguồn."),
    "none": ("Không cần bổ sung", "Không phải thiếu tài liệu."),
}
# Why the agent missed an answer the data has (`in_data`): it decides who fixes what.
MISS_CAUSES = {
    "rag_missed": ("Tìm kiếm bỏ sót",
                   "Tài liệu {src} có đáp án nhưng tìm kiếm (RAG) không lấy ra ở lượt đó: sửa tìm kiếm, không viết thêm tài liệu."),
    "agent_ignored": ("Trợ lý bỏ qua tài liệu",
                      "Tìm kiếm đã lấy ra {src} nhưng trợ lý không dùng: sửa cách trợ lý trả lời."),
    "not_searched": ("Trợ lý không tra tài liệu",
                     "Lượt đó trợ lý không tìm trong tài liệu, dù {src} có đáp án: sửa bước chọn có tra tài liệu hay không."),
    "tool_data": ("Đáp án ở catalog / khuyến mãi",
                  "Đáp án nằm ở {src}, lấy bằng công cụ tra cứu: sửa cách gọi công cụ."),
}


def miss_cause(source_ref: str | None, retrieval: dict | None, catalog_refs: set[str], *,
               turn_known: bool) -> str | None:
    """Where an `in_data` miss happened. `retrieval` is the asked turn's {"query", "chunk_ids"} ({} or None when the
    turn did not search); `turn_known` False when the call's turns are not at hand (then the cause is unknown)."""
    if not source_ref:
        return None
    if source_ref in catalog_refs or source_ref.startswith("SKU-"):
        return "tool_data"
    if not turn_known:
        return None
    ids = (retrieval or {}).get("chunk_ids") or []
    if not ids and not (retrieval or {}).get("query"):
        return "not_searched"
    return "agent_ignored" if source_ref in ids else "rag_missed"


_ACTION_OF = {"in_data": "fix_agent", "agent_invented": "fix_agent", "live_data": "system_data",
              "known_unknown": "known"}
HEALTH_KIND = "Y tế, an toàn"


def explain(verdict: dict, rules: dict, *, recurred: bool = False, cause: str | None = None) -> dict:
    """Why a stored judge verdict raised (or left out) a question, and what to do about it. `recurred`: a document
    was already added for it."""
    tags = verdict.get("tags") or []
    case = next((c for c in rules["cases"] if c["id"] == verdict.get("rule")), None)
    if verdict.get("verdict") == "knowledge_gap":
        action = "specialist" if "health" in tags else "add_doc"
        # A health tag wins over the rule's own kind; a rule that skips cannot name the kind of a gap.
        kind = HEALTH_KIND if "health" in tags else (case or {}).get("kind") or "Chưa phân loại"
    else:
        action, kind = _ACTION_OF.get(verdict.get("verdict"), "none"), None
        if "wrong_reply" in tags:
            action = "fix_agent"  # also when it corrected itself later in the same call
    if recurred:
        action = "fix_added"
    label, next_step = NEXT_STEPS[action]
    miss_label = None
    if cause in MISS_CAUSES and action == "fix_agent":
        miss_label, text = MISS_CAUSES[cause]
        next_step = text.format(src=verdict.get("source_ref") or "tài liệu")
    return {"kind": kind, "action": action, "action_label": label, "next_step": next_step,
            "miss_cause": cause if miss_label else None, "miss_label": miss_label,
            "missing": verdict.get("missing"), "checked": verdict.get("checked"),
            "reason": verdict.get("reason") or "", "source_ref": verdict.get("source_ref"),
            "rule_id": case["id"] if case else None, "rule_title": case["title"] if case else None,
            "rules_version": verdict.get("rules_version")}


def prompt_block(rules: dict) -> str:
    lines = [f"- {c['id']} ({'RAISE' if c['action'] == 'raise' else 'DO NOT RAISE'}) {c['title']}. {c['guidance']}"
             for c in rules["cases"]]
    lines.extend(["", "# TOPIC OF A RAISED QUESTION"])
    for topic in rules["topics"]:
        lines.append(f"- {topic['id']} ({topic['label']}): {topic['guidance']}")
        for key, label in (("raise_guidance", "RAISE WHEN"), ("skip_guidance", "SKIP WHEN")):
            if topic.get(key):
                lines.append(f"  {label}: {topic[key]}")
    lines.extend(rules["topic_guidance"])
    return (f"# RAISE RULES, version {rules['version']} (the team's agreed policy; apply them when answering)\n"
            + "\n".join(lines))
