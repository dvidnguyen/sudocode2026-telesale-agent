"""Re-apply the fixed rule-based labelling to recorded traces (same agent replies, no API)."""
import json, sys
from core.agent.observe import asked_by_agent, OFFER_RX, ORDER_CONFIRM_RX

NEW_OUT = ("chưa còn hàng", "chưa còn sẵn", "không còn sẵn")
src, dst = sys.argv[1], sys.argv[2]
dropped = remapped = stock = 0
with open(dst, "w") as out:
    for line in open(src):
        r = json.loads(line)
        qs = []
        for q in r.get("questions") or []:
            text = str(q.get("text", ""))
            if not asked_by_agent(text, r["agent_text"]):
                dropped += 1
                continue
            before = (q["slot"], q["type"])
            if OFFER_RX.search(text):
                q = {**q, "slot": "khac", "type": "open"}
            elif ORDER_CONFIRM_RX.search(text):
                q = {**q, "slot": "khac"}
            remapped += before != (q["slot"], q["type"])
            qs.append(q)
        r["questions"] = qs
        if any(w in r["agent_text"].lower() for w in NEW_OUT):
            for c in r.get("claims") or []:
                if c["field"].startswith("in_stock") and c["value"] is True:
                    c["value"] = False
                    stock += 1
        out.write(json.dumps(r, ensure_ascii=False) + "\n")
print(f"{src}: dropped_questions={dropped} remapped={remapped} stock_flipped={stock}")
