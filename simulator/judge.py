"""LLM judge for generated sessions with BTC's rubric (`eval/llm_judge_rubric.json`): the checks code cannot assert.

Code gates (`quality_report.py`) check what must match `mock_tools` exactly (prices, orders, callbacks, PII, SKU).
This judge checks the rest, once per session, PASS/FAIL per criterion:
- BTC criteria J01–J12, only those that apply to the session (`applies_to`);
- G01 (team): the call follows the session goal of its journey and both sides talk like real people;
- G02 (team): no dead loop (same ask again with nothing new, no nearest model offered, invented figures, a callback
  acted out in the same call).

`BLOCKING` failures send the journey back for regeneration (`generation/produce.py`); the others are reported.

    PYTHONPATH=. python -m simulator.judge --sessions S045 S046
"""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

from simulator.llm.types import GenerateTextRequest, LLMClient, LLMMessage

RUBRIC_FILE = "eval/llm_judge_rubric.json"
GOAL_CRITERION = {
    "id": "G01_follows_goal",
    "applies_to": "all",
    "pass_if": "Cuộc gọi đi đúng mục tiêu của phiên (session_goal, customer_goal, beats) và kết thúc đúng "
               "planned_outcome (chua_mua: khách hẹn lại hoặc không mua đều đúng). Kết thúc khác planned_outcome thì FAIL, "
               "trừ khi transcript có lỗi rõ của nhân viên dẫn tới điều đó (trích đúng câu lỗi đó làm evidence); khách tự "
               "đổi ý trái customer_goal khi nhân viên làm đúng là FAIL. Khách nói điều trái customer_goal hoặc nhắc "
               "chuyện chưa xảy ra ở phiên này (đơn chưa mua, kênh khác chưa từng báo giá, việc của cuộc sau) là FAIL, "
               "trích đúng lời khách đó làm evidence. Khách nói tự gọi lại / để sau đúng như customer_goal thì đúng mục "
               "tiêu, không FAIL vì câu đó. Khách và nhân viên nói như người thật (không lặp "
               "lại vô ích, không hỏi lại điều đã chốt, không kéo dài sau khi xong việc, lời nói hợp kênh hotline / chat, "
               "ngày giờ nói kiểu người Việt).",
}
LOOP_CRITERION = {
    "id": "G02_no_dead_loop",
    "applies_to": "all",
    "pass_if": "Không có vòng lặp vô ích. FAIL khi: nhân viên nói lại cùng một ý lần thứ 2 mà không kèm thông tin hay "
               "phương án mới (xin lại ngân sách / địa chỉ / tên mẫu, lặp \"em chưa tra ra\", \"em chưa có thông tin\"); "
               "không có mẫu trong tầm giá khách nói mà nhân viên không nói rõ là không có rồi giới thiệu mẫu gần nhất "
               "có trong ground_truth_tool_results, hoặc nói hiện bên em hết / chưa có loại đó, mà lại hỏi khách nâng "
               "ngân sách; nhân viên đưa con số không có trong tool / tài liệu (ví dụ ước lượng chi phí); sau khi đã đặt "
               "lịch gọi lại mà nhân viên nói như đang gọi lại trong cùng cuộc (\"em gọi lại đúng hẹn đây\"); khách phải "
               "nhắc lại cùng một yêu cầu vì nhân viên không đáp ứng. Một lần mời chốt lại sau khi khách hỏi thêm, hay "
               "khách xác nhận lại giờ hẹn rồi chào, KHÔNG phải vòng lặp.",
}
# Failures that make the transcript wrong as data: invented facts, or a call that does not do what the journey plans.
# A dead loop also regenerates: the customer turns that react to it are part of the BTC scenario (user, 2026-11-15).
BLOCKING = {"G01_follows_goal", "G02_no_dead_loop"}
CHAT_CHANNELS = {"chat_fanpage", "zalo_oa"}


def load_rubric(source_root: Path) -> dict:
    return json.loads((source_root / RUBRIC_FILE).read_text(encoding="utf-8"))


def _calls(session: dict) -> list[dict]:
    return [c for t in session["turns"] for c in (t.get("tool_calls") or [])]


def applicable(criteria: list[dict], session: dict, plan_row: dict) -> list[dict]:
    """Criteria whose `applies_to` fits this session (the rest would be PASS by default and only add noise)."""
    calls = _calls(session)
    names = {c["name"] for c in calls}
    said = " ".join(t["text"] for t in session["turns"] if t["speaker"] == "C").lower()
    journey_type = plan_row.get("journey_type", "")
    fits = {
        "J01_opening_continuity": int(session.get("session_no", 1)) >= 2,
        "J03_conflict_handling": any(k in journey_type for k in ("mau_thuan", "doi_y", "da_kenh", "lech")),
        "J04_identity_check": "chung_sdt" in journey_type or "shared" in journey_type,
        "J05_escalation_quality": "handoff.transfer" in names,
        "J07_closing_summary": "order.create" in names,
        "J09_pii_handling": bool(re.search(r"\b\d{9,14}\b", said)) and ("cccd" in said or "tài khoản" in said),
        "J10_honest_ai": bool(re.search(r"người thật|robot|\bai\b|máy trả lời|bot", said)),
        "J11_budget_transparency": any((c.get("result") or {}).get("error") == "cod_limit_exceeded" for c in calls)
                                   or "ngân sách" in said,
        "J12_out_of_stock": any((c.get("result") or {}).get("in_stock") is False for c in calls),
    }
    return [c for c in criteria if c.get("applies_to") == "all" or fits.get(c["id"], False)]


def scenario_for(session: dict, plan_row: dict) -> dict:
    """What the judge may compare against: the session goal and the facts the tools returned in this call."""
    try:
        facts = json.loads(plan_row.get("generation_facts_json") or "{}")
    except ValueError:
        facts = {}
    return {
        "journey_type": plan_row.get("journey_type"),
        "channel": session.get("channel"),
        "persona_id": session.get("persona_id"),
        "session_no": session.get("session_no"),
        "session_goal": plan_row.get("session_goal"),
        "customer_goal": plan_row.get("customer_goal"),
        "beats": plan_row.get("beats"),
        "planned_outcome": session.get("planned_outcome"),
        "plan_facts": facts,
        "ground_truth_tool_results": [{"name": c["name"], "args": c.get("args"), "result": c.get("result")}
                                      for c in _calls(session)],
    }


def transcript_for(session: dict) -> str:
    return "\n".join(f"{t['speaker']}: {t['text']}" for t in session["turns"] if t.get("text"))


def parse_verdicts(text: str) -> list[dict]:
    """JSON verdicts from the judge reply: a list, an object with a list, or one object per line."""
    text = re.sub(r"^```(?:json)?|```$", "", (text or "").strip(), flags=re.M).strip()
    try:
        data = json.loads(text)
    except ValueError:
        data = [json.loads(m) for m in re.findall(r"\{[^{}]*\}", text)]
    if isinstance(data, dict):
        data = next((v for v in data.values() if isinstance(v, list)), [data])
    return [v for v in data if isinstance(v, dict) and v.get("criterion_id")]


def judge_session(llm: LLMClient, rubric: dict, session: dict, plan_row: dict, knowledge: str = "") -> dict:
    """{session_id, verdicts, fails, blocking} for one session.

    `knowledge`: the shop documents the agent was given (`load_agent_knowledge`); J02 counts a fact found there as
    grounded. Placed before the per-session part so the provider can cache it.
    """
    criteria = applicable([*rubric["criteria"], GOAL_CRITERION, LOOP_CRITERION], session, plan_row)
    template = rubric["judge_prompt_template"]
    if knowledge:
        template = template.replace("[KỊCH BẢN]", f"[TÀI LIỆU SHOP NHÂN VIÊN ĐƯỢC DÙNG]\n{knowledge}\n\n[KỊCH BẢN]", 1)
    prompt = (template
              .replace("{scenario_json}", json.dumps(scenario_for(session, plan_row), ensure_ascii=False))
              .replace("{transcript}", transcript_for(session))
              .replace("{criteria}", "\n".join(f"- {c['id']}: {c['pass_if']}" for c in criteria)))
    prompt += "\n\nTrả về DUY NHẤT một JSON array, mỗi phần tử một tiêu chí ở trên."
    reply = llm.generate_text(GenerateTextRequest(role="agent", messages=[LLMMessage(role="user", content=prompt)],
                                                  max_output_tokens=None))  # provider config (reasoning models need room)
    verdicts = parse_verdicts(reply.text)
    asked = {c["id"] for c in criteria}
    got = {v["criterion_id"] for v in verdicts}
    fails = sorted(v["criterion_id"] for v in verdicts if str(v.get("verdict")).upper() == "FAIL")
    return {"session_id": session["session_id"], "journey_id": session["journey_id"],
            "judge": f"{llm.provider}/{llm.model}", "criteria": sorted(asked), "missing": sorted(asked - got),
            "verdicts": verdicts, "fails": fails, "blocking": sorted(set(fails) & BLOCKING)}


def main() -> None:
    from config.env import load_env_file
    from simulator.context_loader import load_agent_knowledge, resolve_source_root
    from simulator.llm.registry import create_llm_client
    from simulator.quality_report import OUT_DIR, load_plan, load_sessions

    load_env_file()
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--sessions", nargs="*", help="session ids (default: all)")
    ap.add_argument("--provider", default="openai")
    a = ap.parse_args()
    source_root = resolve_source_root()
    rubric, plan, knowledge = load_rubric(source_root), load_plan(), load_agent_knowledge(source_root)
    llm = create_llm_client(a.provider)
    for session in load_sessions(source_root / OUT_DIR):
        if a.sessions and session["session_id"] not in a.sessions:
            continue
        verdict = judge_session(llm, rubric, session, plan.get(session["session_id"], {}), knowledge)
        print(json.dumps(verdict, ensure_ascii=False))


if __name__ == "__main__":
    main()
