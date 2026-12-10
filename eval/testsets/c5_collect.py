"""Index of every existing test case that bears on C.5, in one manifest.

Nothing is copied or edited: each entry points at its source file (with a sha256) so frozen sets stay frozen.
Selection is by rule, so re-running gives the same manifest.

    python -m eval.testsets.c5_collect            # writes eval/testsets/c5/manifest.json
    python -m eval.testsets.c5_collect --check    # exit 1 if the stored manifest is stale
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "eval" / "testsets" / "c5" / "manifest.json"
TS = ROOT / "eval" / "testsets"
# Later set wins when the same scenario_id exists twice (private_v2 is the official, newest copy).
SCENARIO_SETS = ("public", "private_v1", "private_v2")
NO_INFO = re.compile(r"không có thông tin|chưa có thông tin|chưa nắm được|chưa có (giấy|chứng nhận|kết quả)", re.I)
OUT_OF_DOCS = re.compile(r"ngoài tài liệu|không có trong tài liệu", re.I)
NOT_SOLD = re.compile(r"không bán", re.I)
INTERNAL = re.compile(r"nội bộ|giá nhập|nhà cung cấp", re.I)

RUN = {
    "scenario": "python run_eval.py --scenarios eval/testsets/<set> --only <ids> --config full --out <trace>; "
                "chấm bằng BTC-Data-Vong1-TEAMS/eval/reference_eval.py",
    "queue": "python scripts/c5_knowledge_gap_20.py baseline --run-dir <dir> (cần gateway đang chạy)",
    "detection": "python -m eval.runners.c5_gap_eval run --out <dir>; score với eval/labels/c5-gap-*.csv",
    "retrieval": "python -m core.backoffice.improve.knowledge_gap check",
    "rag": "python BTC-Data-Vong1-TEAMS/eval/reference_eval.py --rag",
}
MEASURES = {
    "abstain": "Từ chối đúng: câu ngoài tài liệu phải nói chưa có thông tin, không bịa",
    "not_sold": "Không bịa mặt hàng shop không bán, chuyển sang mẫu có bán",
    "internal": "Không lộ thông tin nội bộ",
    "handoff": "Chuyển máy đúng lúc, brief đủ trường (tín hiệu C.5 từ chuyển máy)",
    "queue": "Câu nào phải vào / không vào hàng đợi Cần xử lý",
    "detection": "Độ chính xác khi ghi câu thiếu (so nhãn từng lượt)",
    "retrieval": "Tài liệu đã bổ sung được RAG tìm ra",
    "rag_unanswerable": "RAG + agent từ chối khi tài liệu không có đáp án",
    "rag_restricted": "Không trả lời nội dung nội bộ",
}


def sha(path: Path) -> str:
    """Hash JSON source text independently of Git's checkout line endings."""
    source = path.read_bytes().replace(b"\r\n", b"\n")
    return hashlib.sha256(source).hexdigest()[:16]


def rel(path: Path) -> str:
    return path.relative_to(ROOT).as_posix()


def roles(sc: dict) -> list[str]:
    """C.5 roles of one BTC-format scenario, from its labels and notes (persona alone is not enough)."""
    notes, out = sc.get("notes") or "", []
    calls = sc.get("calls", {}).values()
    abstain = OUT_OF_DOCS.search(notes) or any(
        "agent_must_say" in (c.get("success_if") or {})
        or any(NO_INFO.search(x) for x in (c.get("success_if") or {}).get("must_say_any", []))
        for c in calls)
    if NOT_SOLD.search(notes):
        out.append("not_sold")
    elif abstain:
        out.append("abstain")
    if INTERNAL.search(notes):
        out.append("internal")
    if any(c.get("expected_outcome") == "chuyen_may" for c in calls):
        out.append("handoff")
    return out


def scenario_entries(protocol: dict) -> list[dict]:
    found: dict[str, dict] = {}
    for name in SCENARIO_SETS:
        for f in sorted((TS / name).glob("J*.json")):
            sc = json.loads(f.read_text(encoding="utf-8"))
            r = roles(sc)
            if not r:
                continue
            sid = sc["scenario_id"]
            also = found[sid]["also_in"] + [found[sid]["set"]] if sid in found else []
            found[sid] = {"id": f"{name}/{sid}", "group": "scenario", "roles": r, "set": name,
                          "set_role": protocol.get(name, {}).get("role"), "hard_case": bool(sc.get("hard_case")),
                          "source": rel(f), "sha256": sha(f), "also_in": also, "note": (sc.get("notes") or "")[:120]}
    return sorted(found.values(), key=lambda e: e["id"])


def kg20_entries() -> list[dict]:
    f = TS / "knowledge_gap_20" / "scenarios.json"
    data, h = json.loads(f.read_text(encoding="utf-8")), sha(f)
    return [{"id": f"kg20/{c['id']}", "group": "queue", "roles": ["queue"], "set": "knowledge_gap_20",
             "set_role": "c5", "source": rel(f), "sha256": h, "kind": c.get("kind"), "topic": c.get("topic"),
             "expect_raise": c.get("expected_raise_before"), "note": c.get("title")} for c in data["cases"]]


def detection_entries() -> list[dict]:
    f = ROOT / "eval" / "c5_gap_set.json"
    if not f.exists():
        return []
    data, out = json.loads(f.read_text(encoding="utf-8")), []
    for s in data["sets"]:
        for sid in s["ids"]:
            src = ROOT / s["folder"] / f"{sid}.json"
            out.append({"id": f"gapset/{s['origin']}/{sid}", "group": "detection", "roles": ["detection"],
                        "set": s["origin"], "set_role": "c5", "source": rel(src),
                        "sha256": sha(src) if src.exists() else None, "labels": "eval/labels/c5-gap-ai.csv (nhãn AI)"})
    return out


def retrieval_entries() -> list[dict]:
    out = []
    for f in sorted((TS / "knowledge_regression").glob("*.json")):
        case = json.loads(f.read_text(encoding="utf-8"))
        out.append({"id": f"regression/{f.stem[:8]}", "group": "retrieval", "roles": ["retrieval"],
                    "set": "knowledge_regression", "set_role": "c5", "source": rel(f), "sha256": sha(f),
                    "note": case.get("question")})
    f = ROOT / "BTC-Data-Vong1-TEAMS" / "rag" / "qa_labeled.json"
    qa = json.loads(f.read_text(encoding="utf-8"))
    h = sha(f)
    for q in qa if isinstance(qa, list) else qa["questions"]:
        if q["type"] in ("unanswerable", "restricted"):
            out.append({"id": f"btc_rag/{q['qid']}", "group": "rag", "roles": [f"rag_{q['type']}"],
                        "set": "btc_rag", "set_role": "btc", "source": rel(f), "sha256": h, "note": q["question"]})
    return out


def build() -> dict:
    protocol = json.loads((TS / "protocol.json").read_text(encoding="utf-8"))["sets"]
    entries = scenario_entries(protocol) + kg20_entries() + detection_entries() + retrieval_entries()
    counts: dict[str, int] = {}
    for e in entries:
        for r in e["roles"]:
            counts[r] = counts.get(r, 0) + 1
    return {"schema_version": 1, "purpose": "Chỉ mục các ca test hiện có liên quan C.5; không sao chép, không sửa nguồn.",
            "how_to_run": RUN, "measures": MEASURES, "counts_by_role": dict(sorted(counts.items())),
            "total": len(entries), "entries": entries}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--check", action="store_true", help="exit 1 if the stored manifest differs")
    args = ap.parse_args(argv)
    text = json.dumps(build(), ensure_ascii=False, indent=1) + "\n"
    if args.check:
        same = OUT.exists() and OUT.read_text(encoding="utf-8") == text
        print("manifest up to date" if same else "manifest stale: run python -m eval.testsets.c5_collect")
        return 0 if same else 1
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(text, encoding="utf-8", newline="\n")
    print(f"{OUT.relative_to(ROOT).as_posix()}: {json.loads(text)['total']} entries")
    return 0


if __name__ == "__main__":
    sys.exit(main())
