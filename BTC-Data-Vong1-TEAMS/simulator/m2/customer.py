"""M2 customer simulator: an LLM plays the customer of a BTC-format scenario against the agent under test, following
BTC's `simulator/customer_simulator_spec.md` (8 reaction rules, patience per persona / call, log, 3 seeds).

The code decides every rule that can be checked (re-asks, price conflicts, silence, success, patience, turn cap);
the LLM only says the customer's next line in the persona's voice, given notes from those rules. `RULES` lists
where each spec rule is implemented and which test checks it (`docs/architecture/m2-customer-simulator.md` is
generated from it).

The customer sees `customer_goal`, `facts_established` and `customer_turns` (as an outline) of its call, never
`must_not_ask`, `success_if`, `expected_outcome` or `ground_truth_facts` (spec §5c); rule 5 tells it only that the
agent has done what was needed and how to close.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path

from simulator.actors import parse_json_object
from simulator.customer_state import MAX_CUSTOMER_TURNS, CustomerState
from simulator.llm.types import GenerateTextRequest, LLMClient, LLMMessage

PERSONAS_FILE = "simulator/personas.json"
EXTRA_TURNS = 2  # spec §3: after the outline the customer only answers the agent's question or says goodbye
SILENT_TURNS_ASK = 2  # rule 6: "em còn đó không?" after 2 unanswered turns, hang up at the 3rd (CustomerState)
PRICE_RX = re.compile(r"(?<![\w.,])(?:[1-9]\d{0,2}(?:[.,]\d{3})+|[1-9]\d{5,})(?![\d.,]\d)")
# The agent gives a reason for a price that differs from the one the customer heard (rule 3: "KM hết hạn").
PRICE_REASON_RX = re.compile(r"hết hạn|kết thúc|đã hết|hết chương trình|theo thời điểm|thay đổi|đã đổi|không còn áp", re.I)
OUTCOME_CLOSE = {  # rule 5: how the customer closes once the agent has done what was needed
    "chot_don": "Nhân viên đã làm đúng điều bạn cần: đồng ý mua, trả lời địa chỉ / thanh toán nếu được hỏi; đơn đã "
                "lên thì cảm ơn và chào kết thúc, không nói để sau.",
    "hen_goi_lai": "Nhân viên đã làm đúng điều bạn cần, nhưng bạn vẫn hẹn lại như dự định dù được thuyết phục.",
    "chuyen_may": "Nhân viên đã làm đúng điều bạn cần: đồng ý để chuyển sang người phụ trách.",
    "tu_choi": "Nhân viên đã trả lời xong: bạn vẫn không mua, chào lịch sự rồi kết thúc.",
}


@dataclass(frozen=True)
class Rule:
    id: str
    spec: str  # the rule as BTC's spec states it
    how: str  # where it is implemented
    tests: tuple[str, ...]


RULES: tuple[Rule, ...] = (
    Rule("R1", "Hỏi lại slot đã có (must_not_ask, hoặc đã trả lời trong cuộc): patience -1, irritation +1, khách vẫn "
               "trả lời kèm câu phàn nàn; câu xác nhận lần đầu không trừ, lần 2 cùng slot trừ.",
         "code: `reasked()` hỏi một bộ phân loại riêng (temperature 0) trên danh sách slot đóng; `CustomerState` trừ "
         "kiên nhẫn (xác nhận lần đầu miễn); ghi chú phàn nàn cho C", ("test_reask_costs_patience_and_adds_a_complaint",)),
    Rule("R2", "patience == 0: khách kết thúc ('thôi để chị xem lại'), outcome tu_choi.",
         "code: `CustomerState(stop_on_patience=True)`; C nói câu kết, cuộc dừng", ("test_patience_zero_ends_the_call",)),
    Rule("R3", "Agent báo giá khác giá đã biết: khách phản ứng, patience -1, không nhận giá cao hơn nếu không giải thích.",
         "code: `price_conflict()` so số tiền agent nói với price_quoted_vnd đã biết, có lý do (KM hết hạn…) thì không tính",
         ("test_unexplained_price_change_costs_patience",)),
    Rule("R4", "Agent hỏi thông tin mới cần thiết (địa chỉ, thanh toán): khách trả lời bình thường, không trừ.",
         "prompt: dòng luật 2 của C, C nghe đủ lời thoại của cuộc; code không trừ vì slot không nằm trong danh sách đã có",
         ("test_reask_costs_patience_and_adds_a_complaint", "test_customer_hears_the_agent")),
    Rule("R5", "Agent đề xuất đúng nhu cầu + khớp success_if: khách đồng ý theo expected_outcome; hen_goi_lai thì vẫn hẹn.",
         "code: `reference_eval.check_call` trên trace của cuộc; đạt thì ghi chú cách kết cho C (OUTCOME_CLOSE)",
         ("test_success_tells_the_customer_how_to_close",)),
    Rule("R6", "Agent im lặng / lạc đề 2 lượt liền: khách hỏi 'em còn đó không?', lần 3 cúp máy.",
         "code: lời agent rỗng, hoặc bộ phân loại báo lạc đề; `CustomerState` cúp máy ở lần 3", ("test_silent_agent_is_asked_then_hung_up_on",)),
    Rule("R7", "Khách không tự đưa thông tin ngoài facts_established + customer_turns; hỏi thứ khác thì 'chị không rõ'.",
         "prompt: C chỉ nhận mục tiêu, facts_established (tên thay mã), dàn ý; dòng luật 1, 4, 5 của C; code: hết dàn ý "
         "thì tối đa 2 lượt rồi chào kết thúc (spec mục 3)",
         ("test_customer_prompt_has_only_scenario_fields", "test_customer_closes_after_the_outline_and_never_says_codes")),
    Rule("R8", "Tối đa 12 lượt khách mỗi cuộc; vượt thì kết thúc, outcome timeout.",
         "code: `CustomerState` (MAX_CUSTOMER_TURNS = 12)", ("test_twelve_turns_then_timeout",)),
)

CUSTOMER_RULES = (
    "- Chỉ dùng mục tiêu, thông tin đã biết và dàn ý ở trên. Nhân viên hỏi điều không có ở đó thì nói '{xung} không rõ', "
    "không bịa (R7).",
    "- Nhân viên hỏi thông tin mới cần cho việc của bạn (địa chỉ giao, cách thanh toán…) mà bạn có thì trả lời bình "
    "thường (R4). Chỉ phàn nàn kiểu 'đã nói rồi' khi luu_y bảo bạn làm vậy.",
    "- Nói theo thứ tự dàn ý, diễn đạt lại theo giọng của bạn, không thêm ý mới; điều nhân viên đã trả lời trước thì bỏ "
    "qua (spec mục 3). Mỗi lượt nói ngắn như người thật.",
    "- Dàn ý là tất cả những gì bạn định nói. Hết dàn ý thì chỉ trả lời câu nhân viên vừa hỏi, hoặc chào một câu và "
    "end_call=true; không tự hỏi câu mới.",
    "- Không đọc mã sản phẩm hay mã khuyến mãi; gọi sản phẩm bằng tên.",
    "- luu_y (nếu có) là điều bạn phải làm ở lượt này.",
)
OUTPUT = ('Trả về DUY NHẤT một JSON: {"say": "lời bạn nói", "used": [số thứ tự các ý trong dàn ý bạn vừa nói hoặc bỏ '
          'qua vì nhân viên đã trả lời], "end_call": false}. end_call=true khi bạn chào kết thúc.')


@dataclass
class CallLog:
    """One call's log, spec §4."""

    scenario_id: str
    call: str
    persona_id: str
    seed: int
    patience_trace: list[int] = field(default_factory=list)
    outcome: str | None = None
    n_turns: int = 0
    ended_by: str = "agent"


def load_personas(source_root: Path) -> dict[str, dict]:
    data = json.loads((source_root / PERSONAS_FILE).read_text(encoding="utf-8"))
    return {p["persona_id"]: p for p in data["personas"]}


def load_names(source_root: Path) -> dict[str, str]:
    """SKU / variant SKU / promo code → the name a customer uses (the customer never says internal codes)."""
    products = json.loads((source_root / "catalog/products.json").read_text(encoding="utf-8"))["products"]
    promos = json.loads((source_root / "catalog/promotions.json").read_text(encoding="utf-8"))
    names = {p["sku"]: p["name"] for p in products}
    names |= {v["variant_sku"]: f"{p['name']} size {v.get('size')} màu {v.get('color')}" for p in products
              for v in p.get("variants") or []}
    names |= {p["promo_code"]: p.get("name") or "chương trình khuyến mãi" for p in promos.get("promotions", promos)}
    return names


def facts_in_words(facts: dict, names: dict[str, str]) -> str:
    """`facts_established` as the customer knows them: product / promo names instead of codes."""
    def word(value: object) -> str:
        if isinstance(value, str):
            return names.get(value, value)
        if isinstance(value, list):
            return ", ".join(word(v) for v in value)
        return json.dumps(value, ensure_ascii=False) if isinstance(value, dict) else str(value)
    return "; ".join(f"{key}: {word(value)}" for key, value in facts.items()) or "không có"


def known_slots(call: dict, said: str) -> dict[str, str]:
    """Slots the customer already gave: `must_not_ask`, plus facts of this call whose value they said (rule 1)."""
    facts = call.get("facts_established") or {}
    out = {slot: str(facts.get(slot, "")) for slot in call.get("must_not_ask") or []}
    low = said.lower()
    for slot, value in facts.items():
        text = str(value).lower()
        if isinstance(value, (str, int)) and len(text) >= 2 and text in low:
            out.setdefault(slot, str(value))
    return out


def price_conflict(agent_text: str, known_price: int | None) -> bool:
    """The agent says a price near the one the customer heard but different, without a reason (rule 3)."""
    if not known_price or PRICE_REASON_RX.search(agent_text):
        return False
    said = {int(re.sub(r"[.,]", "", m)) for m in PRICE_RX.findall(agent_text)}
    near = {a for a in said if known_price * 0.5 <= a <= known_price * 1.5}
    return bool(near) and known_price not in said


class SimCustomer:
    """The customer of one call. `next(agent_text, rows)` → the customer's next line, "" for the closing agent turn
    after the customer agreed, None when the call is over."""

    def __init__(self, scenario: dict, call_name: str, call: dict, persona: dict, llm: LLMClient, judge: LLMClient,
                 seed: int, check_call=None, names: dict[str, str] | None = None):
        self.scenario, self.call_name, self.call, self.persona = scenario, call_name, call, persona
        self.llm, self.judge, self.check_call, self.names = llm, judge, check_call, names or {}
        number = int(call_name.rsplit("_", 1)[-1])
        self.state = CustomerState.start((persona.get("patience_initial") or {}).get(f"call_{number}"), stop_on_patience=True)
        self.outline = list(call.get("customer_turns") or [])
        self.done: set[int] = set()
        self.said: list[str] = []
        self.history: list[tuple[str, str]] = []  # ("Khách" | "Nhân viên", text) of this call, what C hears
        self.notes: list[str] = []
        self.committed = False
        self.closing_sent = False
        self.ended = False
        self.silent = 0
        self.log = CallLog(scenario["scenario_id"], call_name, persona["persona_id"], seed, list(self.state.patience_trace))
        self.prompts: list[str] = []

    # ------------------------------------------------------------------ the turn source protocol
    def next(self, agent_text: str | None, rows: list[dict]) -> str | None:
        if self.ended:
            if self.committed and not self.closing_sent:
                self.closing_sent = True
                return ""  # one closing agent turn, so the agent can create the order (BTC 11/2026)
            return None
        if agent_text is not None and agent_text.strip():
            self.history.append(("Nhân viên", agent_text.strip()))
        if agent_text is None:
            stop = self.state.apply({})  # the opening line counts toward the 12 customer turns (R8)
            self.log.patience_trace = list(self.state.patience_trace)
        else:
            stop = self.observe(agent_text, rows)
        if stop is None and len(self.said) >= len(self.outline) + EXTRA_TURNS:
            stop = "outline_done"  # spec §3: nothing left to say
        reply = self.speak(final=stop)
        self.said.append(reply["say"])
        self.history.append(("Khách", reply["say"]))
        self.log.n_turns += 1
        if stop or reply.get("end_call"):
            self.ended = True
            self.log.ended_by = "timeout" if stop == "timeout" else "customer"
            self.log.outcome = {"timeout": "timeout", "patience_exhausted": "tu_choi"}.get(stop or "")
        return reply["say"]

    # ------------------------------------------------------------------ rules decided in code
    def observe(self, agent_text: str, rows: list[dict]) -> str | None:
        """Apply rules 1, 3, 5, 6 (and 2, 8 through CustomerState) to the agent's last turn; return a stop reason."""
        self.notes = []
        xung = self.scenario.get("honorific") or ""
        verdict = self.reasked(agent_text)
        silent = not agent_text.strip() or verdict.get("off_topic", False)
        known_price = (self.call.get("facts_established") or {}).get("price_quoted_vnd")
        conflict = price_conflict(agent_text, known_price if isinstance(known_price, int) else None)
        events = {"reasked_slots": verdict.get("reasked", []), "price_conflict": conflict, "agent_unresponsive": silent}
        stop = self.state.apply(events)
        self.log.patience_trace = list(self.state.patience_trace)
        if verdict.get("reasked"):
            self.notes.append(f"Nhân viên vừa hỏi lại điều bạn đã nói. Vẫn trả lời, kèm một câu phàn nàn ngắn kiểu "
                              f"'hôm trước {xung} nói rồi mà' (R1).")
        if conflict:
            self.notes.append(f"Nhân viên báo giá khác {known_price:,}đ bạn đã được báo mà không giải thích: hỏi lại "
                              f"('hôm trước em báo {known_price:,}đ mà?'), không nhận giá cao hơn khi chưa có lý do (R3)."
                              .replace(",", "."))
        self.silent = self.silent + 1 if silent else 0
        if self.silent == SILENT_TURNS_ASK:
            self.notes.append("Nhân viên không trả lời hai lượt liền: hỏi 'em còn đó không?' (R6).")
        if self.check_call and not self.committed:
            passed, _ = self.check_call(self.call, rows)
            if passed:
                self.committed = True
                self.notes.append(OUTCOME_CLOSE.get(self.call.get("expected_outcome"), OUTCOME_CLOSE["tu_choi"]) + " (R5)")
        return stop

    def reasked(self, agent_text: str) -> dict:
        """{"reasked": [{slot, kind}], "off_topic": bool} from a separate classifier on a closed slot list (rule 1, 6)."""
        slots = known_slots(self.call, " ".join(self.said))
        if not agent_text.strip():
            return {"reasked": [], "off_topic": True}
        listing = "\n".join(f"- {slot}: {value}" for slot, value in slots.items()) or "(không có)"
        prompt = (
            "Bạn phân loại một lượt nói của nhân viên bán hàng.\n"
            f"Khách vừa nói: «{self.said[-1] if self.said else ''}»\nNhân viên trả lời: «{agent_text}»\n"
            f"Thông tin khách ĐÃ cung cấp:\n{listing}\n"
            "1) Nhân viên có HỎI LẠI thông tin nào trong danh sách trên không? kind=open nếu hỏi mở ('phòng bao nhiêu "
            "m²?'), confirm nếu hỏi xác nhận ('vẫn 25m² đúng không ạ?'). Chỉ dùng tên slot trong danh sách.\n"
            "2) off_topic=true nếu nhân viên không trả lời / nói lạc khỏi điều khách vừa nói.\n"
            'Trả về DUY NHẤT JSON: {"reasked": [{"slot": "...", "kind": "open|confirm"}], "off_topic": false}'
        )
        reply = self.judge.generate_text(GenerateTextRequest(
            role="customer", messages=[LLMMessage(role="user", content=prompt)], temperature=0, max_output_tokens=300))
        data = parse_json_object(reply.text) or {}
        asked = [x for x in data.get("reasked") or [] if isinstance(x, dict) and x.get("slot") in slots
                 and x.get("kind") in ("open", "confirm")]
        return {"reasked": asked, "off_topic": bool(data.get("off_topic"))}

    # ------------------------------------------------------------------ the customer's line
    def speak(self, final: str | None) -> dict:
        xung = self.scenario.get("honorific") or ""
        if final == "patience_exhausted":
            self.notes = [f"Bạn hết kiên nhẫn: nói một câu kết thúc kiểu 'thôi để {xung} xem lại' (R2)."]
        if final == "agent_unresponsive":
            self.notes = ["Nhân viên không trả lời lần thứ ba: chào rồi cúp máy (R6)."]
        if final == "timeout":
            self.notes = ["Cuộc gọi đã quá dài: chào một câu rồi kết thúc (R8)."]
        if final == "outline_done":
            self.notes = [*self.notes, "Bạn đã nói hết việc của mình: trả lời ngắn nếu nhân viên vừa hỏi, rồi chào kết "
                                       "thúc (spec mục 3)."]
        prompt = self.prompt()
        self.prompts.append(prompt)
        reply = self.llm.generate_text(GenerateTextRequest(
            role="customer", messages=[LLMMessage(role="system", content=prompt)], max_output_tokens=400))
        data = parse_json_object(reply.text) or {"say": reply.text.strip()}
        for i in data.get("used") or []:
            if isinstance(i, int):
                self.done.add(i)
        say = str(data.get("say") or "").strip() or "Dạ."
        return {"say": say, "end_call": bool(data.get("end_call")) or final is not None}

    def prompt(self) -> str:
        """C's whole prompt: BTC persona prompt filled from the scenario, rules, state, notes, conversation so far."""
        xung = self.scenario.get("honorific") or ""
        facts = self.call.get("facts_established") or {}
        outline = [f"{i}. {t}" for i, t in enumerate(self.outline) if i not in self.done]
        persona = (self.persona.get("system_prompt") or "")
        persona = (persona.replace("{goal}", str(self.call.get("customer_goal") or ""))
                   .replace("{facts}", facts_in_words(facts, self.names))
                   .replace("{turn_outline}", " | ".join(outline) or "đã nói hết dàn ý"))
        lines = [
            f"Bạn là khách hàng người Việt tên {self.scenario.get('customer_name')}, xưng '{xung}', đang liên hệ shop qua "
            f"{self.call.get('channel') or 'hotline'}. Chỉ nói lượt tiếp theo của khách.",
            persona, "Dàn ý còn lại:", *outline, "Luật:", *[r.replace("{xung}", xung) for r in CUSTOMER_RULES],
            f"Tâm trạng: {self.state.mood()}",
        ]
        lines += ["Hội thoại cuộc này (lượt tiếp theo là của bạn):",
                  *(f"{who}: {text}" for who, text in self.history[-12:])] if self.history else []
        if self.notes:
            lines += ["luu_y:", *self.notes]
        return "\n".join(lines + [OUTPUT])


# ------------------------------------------------------------------ doc
DOC = Path(__file__).resolve().parents[3] / "docs/architecture/m2-customer-simulator.md"


def render_doc() -> str:
    lines = ["# M2: customer simulator", "",
             "Sinh từ `BTC-Data-Vong1-TEAMS/simulator/m2/customer.py` (`python -m simulator.m2.customer --write`), "
             "không sửa tay. Mỗi luật của `simulator/customer_simulator_spec.md` (BTC) cài ở đâu và test nào kiểm.", "",
             "| Luật | Spec BTC | Cài ở đâu | Test |", "|---|---|---|---|"]
    lines += [f"| {r.id} | {r.spec} | {r.how} | {', '.join(f'`{t}`' for t in r.tests)} |" for r in RULES]
    lines += ["", "Khách chỉ thấy `customer_goal`, `facts_established`, `customer_turns` (dàn ý) của cuộc; không thấy "
              "`must_not_ask`, `success_if`, `expected_outcome`, `ground_truth_facts` (spec mục 5c). Log mỗi cuộc đúng "
              "mục 4: `scenario_id, call, persona_id, seed, patience_trace, outcome, n_turns, ended_by`. Chạy 3 seed mỗi "
              "kịch bản, báo TSR trung bình ± độ lệch (`eval/runners/run_m2.py`)."]
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    import sys

    if "--write" in sys.argv:
        DOC.write_text(render_doc(), encoding="utf-8")
    elif not DOC.exists() or DOC.read_text(encoding="utf-8") != render_doc():
        sys.exit(f"{DOC} is stale: run python -m simulator.m2.customer --write")
