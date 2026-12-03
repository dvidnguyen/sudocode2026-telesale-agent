"""C.5: which recorded questions are one question, which came back after being answered, and what to do first.

A health question is never merged into another or hidden behind one: a wrong link would take a safety question off
the screen. It keeps its link to an added document only, so that it can still come back as a repeat.

The gap judge only says that a question asks the same fact as an earlier one (`same_as` on its verdict). Everything
else is decided here, in code, so the same links always give the same queue.
"""
from __future__ import annotations

TEAMGAP = "TEAMGAP-"
# A document taken out again is not a decision about the question: it must not swallow a new ask.
REMOVED = "Đã gỡ"
PRIORITIES = ("P0", "P1", "P2")
REPEATED = 2  # calls asking the same thing before it moves ahead of one-off questions
# Call outcome, a feedback source of C.5: a question from a call that ended like this moves ahead. It says how the
# call ended, not that the question caused it.
BAD_OUTCOMES = {"tu_choi": "khách từ chối", "chuyen_may": "phải chuyển người"}


def _short(text: str | None) -> str:
    text = " ".join((text or "").split())
    return text if len(text) <= 80 else text[:79] + "…"


def _same_words(a: str | None, b: str | None) -> bool:
    def words(text):
        return "".join(c if c.isalnum() else " " for c in (text or "").casefold()).split()

    return bool(words(a)) and words(a) == words(b)


def same_turn_reports(items: list[dict], reports: dict[str, dict]) -> dict[str, str]:
    """A question a person raised with 👎 -> the recorded question it repeats. No model: the link holds only when the
    staff member kept the customer's words (an edited question may be another concern) and exactly one recorded
    question of that call points at that turn.

    `items`: as for `group_queue`, plus `session` and `turns`. `reports`: case id -> {session, turn, said}."""
    found = {}
    asked = {i["id"]: i for i in items}
    for case_id, report in reports.items():
        mine = asked.get(case_id)
        if mine is None or mine["approved"] or not _same_words(mine.get("question"), report.get("said")):
            continue
        there = [i for i in items
                 if i["id"] not in reports and not i.get("excluded")
                 and i.get("session") == report["session"] and report["turn"] in (i.get("turns") or ())]
        if len(there) == 1:
            found[case_id] = there[0]["id"]
    return found


def _clusters(items: dict[str, dict], published: dict) -> list[list[str]]:
    parent: dict[str, str] = {}

    def root(x: str) -> str:
        while parent.setdefault(x, x) != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    for cid, item in items.items():
        root(cid)
        verdict = item.get("verdict") or {}
        targets = [verdict.get("same_as")]
        source = str(verdict.get("source_ref") or "")
        # The data answering it is a document the team added for an earlier question.
        if verdict.get("verdict") == "in_data" and source.startswith(TEAMGAP):
            targets.append(source[len(TEAMGAP):])
        for target in targets:
            health = item.get("health") or (items.get(target) or {}).get("health")
            if target and target != cid and (target in published or (target in items and not health)):
                parent[root(cid)] = root(target)
    groups: dict[str, list[str]] = {}
    for cid in list(parent):
        groups.setdefault(root(cid), []).append(cid)
    return list(groups.values())


def _entry(asks: list[dict], calls: int, recurrence: str | None) -> dict:
    """One queue line standing for `asks` (the leader first): its priority and why."""
    leader = asks[0]
    outcomes = [m["outcome"] for m in asks if m.get("outcome")]
    reasons = []
    if recurrence:
        reasons.append("tái phạm sau khi đã bổ sung")
    if leader.get("health"):
        reasons.append("câu y tế")
    if calls >= REPEATED:
        reasons.append(f"{calls} cuộc cùng hỏi")
    reasons += [f"có cuộc gọi kết thúc: {label}" for key, label in BAD_OUTCOMES.items() if key in outcomes]
    priority = "P0" if recurrence or leader.get("health") else "P1" if reasons else "P2"
    return {"members": [m["id"] for m in asks[1:]], "ask_count": calls, "recurrence_of": recurrence,
            "priority": priority, "reasons": reasons, "outcomes": outcomes}


def group_queue(items: list[dict], published: dict, reported: dict[str, str] | None = None) -> dict:
    """`items`: {id, question, call, started_at, approved, category, rationale, verdict, excluded, health, outcome}
    for every recorded question; `excluded` is the code that already leaves it out, or None. `published`: case id -> when its
    document was last written (it may belong to a case this database does not hold).

    `reported`: `same_turn_reports`; each such question joins the line of the one it repeats.

    Returns {"hide": {id: (code, reason)}, "show": ids to put back, "groups": {leader id: {members, ask_count,
    recurrence_of, priority, reasons, outcomes}}}."""
    reported = reported or {}
    by_id = {}
    for item in items:
        if item["id"] in reported:
            continue
        cid = item["id"]
        open_ = not item["approved"] and cid not in published
        # An unreviewed question the rules or the AI left out takes no part, unless its answer was there and missed.
        if not open_ or item.get("excluded") in (None, "ai_in_data"):
            by_id[cid] = item
    hide, show, groups = {}, set(), {}
    for cluster in _clusters(by_id, published):
        members = [by_id[c] for c in cluster if c in by_id]
        docs = sorted((published[c], c) for c in cluster if c in published)
        decided = [m for m in members if m["approved"] and m["id"] not in published
                   and not str(m.get("rationale") or "").startswith(REMOVED)]
        live, again = [], {}
        for m in members:
            if m["approved"] or m["id"] in published:
                continue
            if docs:
                written, doc_id = docs[-1]
                if m.get("started_at") and m["started_at"] > written:
                    again[m["id"]] = doc_id  # asked after the document existed, and still not answered from it
                    live.append(m)
                elif not m.get("excluded") and m.get("health"):
                    live.append(m)
                elif not m.get("excluded"):
                    asked = by_id.get(doc_id, {}).get("question")
                    hide[m["id"]] = ("covered", f"Đã bổ sung tài liệu cho câu cùng nội dung: “{_short(asked)}”."
                                     if asked else "Đã bổ sung tài liệu cho câu cùng nội dung.")
            elif decided and not m.get("health"):
                if not m.get("excluded"):
                    hide[m["id"]] = ("covered", "Trùng câu đã được người duyệt quyết định: "
                                                f"“{_short(decided[0].get('question'))}”.")
            elif not m.get("excluded"):
                live.append(m)
        if not live:
            continue
        # A repeat of an answered question leads; otherwise the first time it was asked.
        live.sort(key=lambda m: (m["id"] not in again, m.get("started_at") is None,
                                 str(m.get("started_at") or ""), m["id"]))
        leader = live[0]
        rest = [m for m in live[1:] if not (m.get("health") or leader.get("health"))]
        for alone in [m for m in live[1:] if m not in rest]:
            if alone.get("excluded"):
                show.add(alone["id"])
            groups[alone["id"]] = _entry([alone], 1, again.get(alone["id"]))
        for m in rest:
            hide[m["id"]] = ("merged", f"Gộp vào câu cùng nội dung: “{_short(leader.get('question'))}”.")
        if leader.get("excluded"):
            show.add(leader["id"])
        counted = [leader] if leader.get("health") else [m for m in members if not m.get("health")]
        calls = {m.get("call") or m["id"] for m in counted}
        groups[leader["id"]] = _entry([leader, *rest], len(calls), again.get(leader["id"]))
    for case_id, target in reported.items():
        leader = next((i for i, g in groups.items() if target == i or target in g["members"]), None)
        if leader:
            groups[leader].setdefault("reported", []).append(case_id)
            hide[case_id] = ("merged", "Nhân viên bấm 👎 đúng câu máy đã ghi: gộp vào dòng đó.")
        else:  # the recorded question was answered or decided: the report goes with it
            hide[case_id] = ("covered", "Nhân viên bấm 👎 đúng câu đã được xử lý.")
    return {"hide": hide, "show": show, "groups": groups}
