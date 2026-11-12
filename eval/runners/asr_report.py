"""Write the ASR model comparison tables into docs/architecture/asr-benchmark.md.

    PYTHONPATH=.:BTC-Data-Vong1-TEAMS python -m eval.runners.asr_report

Reads data/asr_team/runs/<config>/{score.json, meta.json, timing.json} (run score_asr first) and replaces
the text between the AUTO markers; the hand-written parts of the doc stay as they are.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

from simulator.audio.ground_truth import ASR_DIR

ROOT = Path(__file__).resolve().parents[2]
DOC = ROOT / "docs" / "architecture" / "asr-benchmark.md"
BEGIN, END = "<!-- BEGIN AUTO: eval.runners.asr_report -->", "<!-- END AUTO -->"

# (config, label, device / decoding); the first two are the models compared, the rest are references.
CONFIGS = [
    ("core-fasterwhisper-small", "faster-whisper small", "CPU int8, beam 5 (core.asr mặc định)"),
    ("core-phowhisper-small-v2", "PhoWhisper-small", "device=auto, cắt đoạn 30 s (core.asr sau khi sửa)"),
    ("core-phowhisper-small", "PhoWhisper-small *(adapter cũ)*", "CPU, cả file một lần (core.asr trước khi sửa)"),
    ("phowhisper-small", "PhoWhisper-small *(tham khảo)*", "GPU Mac (MPS) fp16, greedy, chunk 30 s"),
    ("whispercpp-turbo", "whisper.cpp large-v3-turbo *(tham khảo)*", "GPU Mac (Metal), greedy"),
    ("phowhisper-medium", "PhoWhisper-medium *(tham khảo, 10 phiên)*", "GPU Mac (MPS) fp16, greedy, chunk 30 s"),
]
SUBSETS = [("select", "chọn model (10)"), ("heldout", "held-out (20)"), ("hard", "ca khó (13)")]
KEYS = ["price_vnd", "phone", "order_id", "date", "time", "room_area_m2", "payment", "sku"]
KEY_VI = {"price_vnd": "tiền", "phone": "SĐT", "order_id": "mã đơn", "date": "ngày", "time": "giờ",
          "room_area_m2": "diện tích", "payment": "COD", "sku": "tên SP (SKU)"}


def _load() -> list[tuple[str, str, str, dict]]:
    out = []
    for config, label, device in CONFIGS:
        path = ASR_DIR / "runs" / config / "score.json"
        if path.exists():
            out.append((config, label, device, json.loads(path.read_text(encoding="utf-8"))))
    return out


def _cell(subsets: dict, name: str, field: str, fmt: str = "{:.1f}") -> str:
    s = subsets.get(name)
    return fmt.format(s[field]) if s and s.get(field) is not None else "–"


def _table(rows: list[list[str]], header: list[str]) -> str:
    lines = ["| " + " | ".join(header) + " |", "|" + "---|" * len(header)]
    lines += ["| " + " | ".join(r) + " |" for r in rows]
    return "\n".join(lines)


def build() -> str:
    runs = _load()
    parts = []

    parts.append("### 3.1. Chép lời: WER / CER (%)\n")
    rows = [[label] + [f"{_cell(r['subsets'], n, 'WER')} / {_cell(r['subsets'], n, 'CER')}" for n, _ in SUBSETS]
            for _, label, _, r in runs]
    parts.append(_table(rows, ["Model"] + [f"WER / CER {t}" for _, t in SUBSETS]))

    parts.append("\n### 3.2. Entity theo cách BTC chấm (%)\n")
    parts.append("Cấp hội thoại: mỗi key, model chỉ cần đoán trúng một giá trị trong đáp án.\n")
    rows = [[label] + [_cell(r["subsets"], n, "btc_entity_accuracy") for n, _ in SUBSETS] for _, label, _, r in runs]
    parts.append(_table(rows, ["Model"] + [t for _, t in SUBSETS]))

    for name, title in (("heldout", "held-out"), ("hard", "ca khó")):
        parts.append(f"\n### 3.3{'a' if name == 'heldout' else 'b'}. Từng loại entity, nhóm {title}: "
                     "tỷ lệ bắt đúng sau ITN % (trước ITN) · số giá trị thừa\n")
        any_run = next((r for *_, r in runs if name in r["subsets"]), None)
        ns = {k: v["n"] for k, v in any_run["subsets"][name]["entity_recall"].items()} if any_run else {}
        header = ["Model"] + [f"{KEY_VI[k]} (n={ns.get(k, 0)})" for k in KEYS if ns.get(k)]
        rows = []
        for _, label, _, r in runs:
            rec = r["subsets"].get(name, {}).get("entity_recall", {})
            row = [label]
            for k in KEYS:
                if not ns.get(k):
                    continue
                v = rec.get(k)
                row.append(f"{v['after_itn']} ({v['before_itn']}) · +{v['extra']}" if v and v["n"] else "–")
            rows.append(row)
        parts.append(_table(rows, header))

    parts.append("\n### 3.4. Thời gian chạy\n")
    rows = []
    for config, label, device, r in runs:
        a = r["subsets"].get("all", {})
        rows.append([label, device, f"{a.get('audio_min', '–')}", f"{a.get('asr_sec', '–')}",
                     f"{a.get('asr_sec_per_audio_min', '–')}", f"{a.get('rtf', '–')}",
                     f"{a.get('file_sec_p50', '–')} / {a.get('file_sec_max', '–')}"])
    parts.append(_table(rows, ["Model", "Thiết bị / giải mã", "Audio (phút)", "Tổng ASR (s)",
                               "s / phút audio", "RTF", "s mỗi phiên p50 / max"]))

    parts.append("\n### 3.5. Ví dụ entity sai (nhóm held-out + ca khó)\n")
    parts.append("`đáp án` → `model nghe ra` (giá trị lấy sau ITN; rỗng = không bắt được).\n")
    for config, label, _, r in runs[:2]:
        parts.append(f"\n**{label}**\n")
        for k in KEYS:
            ex = [m for n in ("heldout", "hard") for m in r["subsets"].get(n, {}).get("misses", {}).get(k, [])][:4]
            if ex:
                shown = "; ".join(f"{m['session']}: `{m['label']}` → `{', '.join(map(str, m['heard'])) or '∅'}`"
                                  for m in ex)
                parts.append(f"- {KEY_VI[k]}: {shown}")

    parts.append("\n### 3.6. Cặp từ hay nghe nhầm (đáp án → model, cả 43 phiên)\n")
    for config, label, _, r in runs[:2]:
        subs = ", ".join(f"`{s['ref']}`→`{s['hyp']}` ×{s['count']}" for s in r["top_substitutions"][:10])
        parts.append(f"- **{label}:** {subs}")
    return "\n".join(parts) + "\n"


def main() -> None:
    doc = DOC.read_text(encoding="utf-8")
    if BEGIN not in doc or END not in doc:
        raise SystemExit(f"{DOC} has no AUTO markers")
    new = re.sub(re.escape(BEGIN) + r".*?" + re.escape(END), lambda _: f"{BEGIN}\n\n{build()}\n{END}", doc,
                 flags=re.S)
    DOC.write_text(new, encoding="utf-8")
    print(f"updated {DOC.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
