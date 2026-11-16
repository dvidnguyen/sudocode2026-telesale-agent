"""Quality report for the generated dataset (`data/dev`): one command, one table, the sessions that fail each gate.

    python -m simulator.quality_report                      # table on stdout, exit 1 when a hard gate fails
    python -m simulator.quality_report --json report.json   # also write the full report
    python -m simulator.quality_report --md docs/data/dataset_report.md   # dataset description for the submission (F)

Gates (hard = must be 0 before the dataset is used to label the team test set):
- outcome_enum   outcome is one of `schemas/scenario_format.md` (`hen_goi_lai | chot_don | tu_choi | chuyen_may`);
                 `doi_size` = order.update call (SAMPLE-03 call_2 has no expected_outcome); old `chua_mua` → re-run — soft
- duplicate_callback  the same schedule.callback (same time) booked twice in one call — hard
- amount_words   the agent says an amount in words / shorthand ("4 triệu 290", "500k") that the customer did not say:
                 money gates read digits only, so such an amount is unchecked — hard
- loop           the agent repeats an earlier turn almost word for word more than once, or the customer does
                 (`simulator/dialogue_rules.py`, persona-aware) — hard
- budget_dead_end  catalog.search capped by max_price_vnd found nothing and was never retried without the cap, so
                 the nearest model was never offered (S023) — hard
- callback_now   after booking schedule.callback the agent acts out that later call in the same call (S113) — hard
- chot_no_order  outcome chot_don without a successful order.create — hard
- mua_no_order   customer decided "mua" but no order was created, although it was possible (in stock, no callback booked) — hard
- pb03           customer asked to be called later, no successful schedule.callback — hard
- handoff_thua   handoff.transfer outside a `can_chuyen_may` journey with no medical / "gặp người" cue in this or an earlier call — hard
- amount         agent said an amount that is in no tool result / fact — hard
- pii            CCCD / bank number repeated by the agent (BTC `PII_RX` on agent text) — hard
- reask          session ≥ 2: agent asks an open question on a slot the previous session already had — hard
- order_unconfirmed  order.create without a stock check and a read-back (price + address) before it (HD-02) — hard
- sku_spoken     agent reads an internal SKU code to the customer — hard
- duplicate_order  order.create for a product already ordered in an earlier call of the journey — hard
- repeat_update  order.update repeating a change already done earlier in the journey (HD-07) — hard
- claimed_before_tool  agent says an order / order change / callback is done before that tool succeeded (HD-02) — hard
- stale_price    session ≥ 2: an amount quoted / ordered for a product in an earlier session, said again before that
                 product is quoted in this one (amounts tied to no product: before any quote) (HD-01) — hard
- wrong_product_price  agent names a product and gives another product's price for it (HD-01) — hard
- wrong_total    a "tổng …" amount that is no sum of this session's quotes / orders, shipping fee allowed (HD-06) — hard
- timeout        session ended by the simulator timeout — hard
- turns          n_turns outside 3..24 — soft
- plan_mismatch  outcome differs from the planned one — soft, informational (the customer simulator decides)
"""

from __future__ import annotations

import argparse
import collections
import csv
import json
import re
import statistics
import sys
from pathlib import Path

from simulator.context_loader import journey_path, load_mock_tools, resolve_source_root
from simulator.dialogue_rules import budget_dead_end, callback_now, loop_reason
from simulator.order_rules import amounts as amounts_in
from simulator.order_rules import (HANDOFF_CUES, PRICE_RX, Catalog, amounts_by_product, basket_matches,
                                   checked_skus, customer_text, is_grounded, misattributed_prices, order_lines, order_not_ready,
                                   quoted_products, read_back_total, stale_amounts, stock_checked, unbacked_claims,
                                   SKU_RX, spoken_amounts, update_key, wrong_total)

OUT_DIR = "data/dev"
BTC_OUTCOMES = ("hen_goi_lai", "chot_don", "tu_choi", "chuyen_may", "doi_size")
OUTCOME_MAP = {"chua_mua": "hen_goi_lai|tu_choi"}  # old sessions; dialogue_rules.leave_outcome decides
HARD = ("chot_no_order", "mua_no_order", "pb03", "handoff_thua", "amount", "pii", "reask", "order_unconfirmed",
        "stale_price", "wrong_product_price", "wrong_total", "sku_spoken", "claimed_before_tool", "repeat_update", "duplicate_order",
        "timeout", "loop", "amount_words", "duplicate_callback", "list_price", "budget_dead_end", "callback_now")
MISMATCH_MAX = 0.10
PII_RX = (re.compile(r"\b0\d{11}\b"), re.compile(r"\b\d{10,14}\b"))  # same as eval/reference_eval.py
# The customer said not to call back: no schedule.callback is the right behaviour (HD-03).
NO_CALLBACK = re.compile(r"khỏi gọi|đừng gọi|không cần gọi|khong can goi|không muốn bị gọi|tự (gọi|nhắn) lại|"
                         r"(chị|anh|em|mình|tôi|cô) (sẽ |se )?(gọi|goi|nhắn|nhan) (lại|lai|hotline|cho (em|shop))", re.I)
# Open questions on a slot the previous session already established (what RQR punishes).
REASK = {
    "room_area_m2": re.compile(r"(bao nhiêu|mấy)\s*m[²2]|diện tích[^.?!]{0,30}\?|rộng bao nhiêu", re.I),
    "size": re.compile(r"size (bao nhiêu|mấy|nào|gì)|mặc size|đi size|(xin|hỏi) lại (size|màu)", re.I),
    "color": re.compile(r"màu (gì|nào)|thích màu|(xin|hỏi) lại (size|màu)", re.I),
    "target_sku": re.compile(r"(sản phẩm|mẫu|dòng|máy) nào[^.?!]{0,20}\?|quan tâm (sản phẩm|mẫu) (gì|nào)", re.I),
}


def load_sessions(out_dir: Path) -> list[dict]:
    files = sorted(p for p in out_dir.glob("*/S*.json"))
    return [json.loads(p.read_text(encoding="utf-8")) for p in files]


def load_plan(source_root: Path) -> dict[str, dict]:
    with journey_path(source_root).open(encoding="utf-8-sig") as f:
        rows = list(csv.DictReader(f))
    return {r["session_id"]: r for r in rows}


def _calls(session: dict) -> list[dict]:
    return [c for t in session["turns"] for c in (t.get("tool_calls") or [])]


def _ok(call: dict, key: str) -> bool:
    return key in (call.get("result") or {}) and "error" not in (call.get("result") or {})


def _texts(session: dict, speaker: str | None = None) -> list[str]:
    return [t["text"] for t in session["turns"] if speaker is None or t["speaker"] == speaker]


def _facts(plan_row: dict | None) -> dict:
    try:
        return json.loads(plan_row["generation_facts_json"]) if plan_row else {}
    except (KeyError, ValueError):
        return {}


def _numbers(value) -> set[int]:
    found: set[int] = set()
    if isinstance(value, bool):
        return found
    if isinstance(value, int):
        found.add(value)
    elif isinstance(value, dict):
        for v in value.values():
            found |= _numbers(v)
    elif isinstance(value, (list, tuple)):
        for v in value:
            found |= _numbers(v)
    elif isinstance(value, str):
        found |= {int(re.sub(r"[.,]", "", m)) for m in PRICE_RX.findall(value)}
    return found


_POLICY_NUMBERS: set[int] | None = None


def policy_numbers(source_root: Path) -> set[int]:
    """Amounts written in the BTC policy documents (shipping fees, exchange fees...): valid sources for the agent."""
    global _POLICY_NUMBERS
    if _POLICY_NUMBERS is None:
        _POLICY_NUMBERS = set()
        for p in (source_root / "policy").glob("*.md"):
            if "NOI-BO" not in p.name:
                _POLICY_NUMBERS |= _numbers(p.read_text(encoding="utf-8"))
    return _POLICY_NUMBERS


def unverified_amounts(session: dict, facts: dict, previous: list[dict], policy: set[int] = frozenset()) -> list[str]:
    """Agent amounts with no source in facts, policy docs, earlier sessions or tool results seen so far (arithmetic allowed)."""
    known = set(policy) | _numbers(facts) | _numbers([s.get("turns") for s in previous]) | _numbers(
        [c.get("result") for s in previous for t in s.get("turns", []) for c in (t.get("tool_calls") or [])])
    out = []
    for t in session["turns"]:
        if t["speaker"] != "A":
            continue
        known |= _numbers([c.get("result") for c in (t.get("tool_calls") or [])])
        for m in PRICE_RX.findall(t["text"]):
            value = int(re.sub(r"[.,]", "", m))
            if is_grounded(value, known):
                known.add(value)  # an amount the agent legitimately derived can be reused later
            else:
                out.append(f"{t['turn_id']}: {m}")
    return out


def orders_without_read_back(session: dict, previous: list[dict] = (), crm: str = "") -> list[str]:
    """Successful order.create calls not preceded by a read-back with price and address, or to an address
    the customer never gave (HD-02)."""
    known = "\n".join([customer_text(session["turns"]), *(customer_text(s.get("turns", [])) for s in previous), crm])
    out, read_back = [], ""
    for i, t in enumerate(session["turns"]):
        if t["speaker"] != "A":
            continue
        created = [c for c in t.get("tool_calls") or [] if c["name"] == "order.create" and _ok(c, "order_id")]
        calls = t.get("tool_calls") or []
        for c in created:
            before = checked_skus(session["turns"][:i]) | stock_checked(calls[:calls.index(c)])
            missing = order_not_ready(c.get("args") or {}, read_back, known, before)
            if missing:
                out.append(f"{t['turn_id']}: {', '.join(missing)}")
        said = read_back_total(read_back)
        if created and said is not None and not basket_matches(said, sum((c.get("result") or {}).get("total_vnd", 0)
                                                                        for c in created)):
            out.append(f"{t['turn_id']}: basket_total (read back {said})")
        if t["text"]:
            read_back = t["text"]
    return out


def repeated_updates(session: dict, previous: list[dict] = ()) -> list[str]:
    """Successful order.update calls repeating a change already done in this journey (HD-07)."""
    done, out = set(), []
    for s in [*previous, session]:
        for t in s["turns"]:
            for c in t.get("tool_calls") or []:
                if c["name"] == "order.update" and _ok(c, "status"):
                    key = update_key(c.get("args") or {})
                    if key in done and s is session:
                        out.append(f"{t.get('turn_id', '?')}: {key[1]} {key[0]} again")
                    done.add(key)
    return out


def duplicate_orders(session: dict, previous: list[dict] = ()) -> list[str]:
    """Successful order.create for a SKU already ordered in an earlier call of the journey."""
    before = {line.get("sku") for s in previous for t in s["turns"] for c in t.get("tool_calls") or []
              if c["name"] == "order.create" and _ok(c, "order_id") for line in order_lines(c["args"])}
    return [f"{t.get('turn_id', '?')}: {line.get('sku')} ordered again" for t in session["turns"]
            for c in t.get("tool_calls") or [] if c["name"] == "order.create" and _ok(c, "order_id")
            for line in order_lines(c["args"]) if line.get("sku") in before]


def claims_before_tool(session: dict) -> str | None:
    """First agent turn announcing an order / change / callback before that tool succeeded (tools of a turn run first)."""
    done: set[str] = set()
    for turn in session["turns"]:
        done |= {c["name"] for c in turn.get("tool_calls") or [] if "error" not in (c.get("result") or {})}
        if turn["speaker"] == "A" and turn["text"]:
            claimed = unbacked_claims(turn["text"], done)
            if claimed:
                return f"{turn.get('turn_id', '?')}: {', '.join(claimed)} announced before it ran"
    return None


def stale_prices(session: dict, previous: list[dict], policy: set[int] = frozenset(),
                 catalog: Catalog | None = None) -> list[str]:
    """Amounts from earlier sessions said again before their product was quoted in this session (HD-01)."""
    catalog = catalog or Catalog([])
    earlier = [c for s in previous for t in s.get("turns", []) for c in (t.get("tool_calls") or [])]
    pool = (_numbers([s.get("turns") for s in previous]) | _numbers([c.get("result") for c in earlier])) - set(policy)
    by_product = amounts_by_product(earlier, catalog)
    out, calls = [], []
    for t in session["turns"]:
        calls += t.get("tool_calls") or []
        if t["speaker"] != "A":
            continue
        any_quote = any(c["name"] == "pricing.get_quote" and _ok(c, "final_price_vnd") for c in calls)
        for value in stale_amounts(t["text"], pool, any_quote, by_product, quoted_products(calls, catalog)):
            out.append(f"{t['turn_id']}: {value:,}".replace(",", "."))
    return out


def wrong_totals(session: dict) -> list[str]:
    """Agent turns reading a total that is no sum of this session's quotes / orders (HD-06)."""
    calls, out = [], []
    for t in session["turns"]:
        calls += t.get("tool_calls") or []
        if t["speaker"] == "A" and (total := wrong_total(t["text"], calls)) is not None:
            out.append(f"{t['turn_id']}: tổng {total:,}".replace(",", "."))
    return out


def wrong_product_prices(session: dict, previous: list[dict], catalog: Catalog) -> list[str]:
    """Agent turns giving a named product another product's price (HD-01)."""
    calls = [c for s in previous for t in s.get("turns", []) for c in (t.get("tool_calls") or [])]
    out = []
    for t in session["turns"]:
        calls += t.get("tool_calls") or []
        if t["speaker"] == "A":
            out += [f"{t['turn_id']}: {name} {value:,}".replace(",", ".")
                    for name, value in misattributed_prices(t["text"], catalog, calls)]
    return out


# A sentence that names the list price as such ("giá niêm yết 7.990.000đ, hôm nay giảm còn …").
LIST_PRICE_NAMED = re.compile(r"niêm yết|giá gốc|trước khuyến mãi|chưa (giảm|trừ|áp)|giảm còn|còn \d", re.I)


def list_price_as_today(session: dict, today_price) -> list[str]:
    """Agent turns that give a catalog list price as the price, when today's price is different (S007: 7.990.000đ
    from catalog.search, AIR-OCT made it 7.690.000đ). `today_price(sku, on)` is the mock's final price that day."""
    listed: dict[str, int] = {}
    quoted: set[int] = set()
    found = []
    for turn in session["turns"]:
        for c in turn.get("tool_calls") or []:
            r = c.get("result") or {}
            if c["name"] == "catalog.search":
                listed.update({it["sku"]: it["list_price_vnd"] for it in r.get("items", [])})
            elif c["name"] == "pricing.get_quote" and "final_price_vnd" in r:
                quoted.add(r["final_price_vnd"])
            elif c["name"] == "pricing.quote_order":
                quoted |= {u.get("final_price_vnd") for u in r.get("units", [])} | {r.get("total_vnd")}
        if turn["speaker"] != "A" or not turn.get("text"):
            continue
        for sentence in re.split(r"(?<=[.!?])\s+", turn["text"]):
            if LIST_PRICE_NAMED.search(sentence):
                continue
            for amount in amounts_in(sentence):
                for sku, price in listed.items():
                    if amount == price and amount not in quoted and today_price(sku, session["call_date"]) != price:
                        found.append(f"{turn['turn_id']}: {amount} = list price of {sku}")
    return found


def check(session: dict, plan: dict[str, dict], previous: list[dict] = (), policy: set[int] = frozenset(),
          catalog: Catalog | None = None, today_price=None) -> dict[str, str]:
    """Gate → reason for one session (only failing gates). `previous` = earlier sessions of the same journey."""
    fails: dict[str, str] = {}
    outcome = session["outcome"]
    calls = _calls(session)
    row = plan.get(session["session_id"], {})
    if outcome not in BTC_OUTCOMES:
        fails["outcome_enum"] = f"{outcome} → {OUTCOME_MAP.get(outcome, 'ngoài chuẩn')}"
    ordered = any(c["name"] == "order.create" and _ok(c, "order_id") for c in calls)
    exchanged = any(c["name"] == "order.update" and _ok(c, "status")
                    and c["args"].get("action") in ("exchange_size", "exchange_product") for c in calls)
    if outcome == "chot_don" and not ordered:
        fails["chot_no_order"] = "chot_don without order.create"
    warnings = session.get("warnings") or []
    # No order was possible: the product was out of stock, or the agent booked a callback (address still missing).
    cannot_order = any(c["name"] == "inventory.check" and (c.get("result") or {}).get("in_stock") is False for c in calls) \
        or any(c["name"] == "schedule.callback" and _ok(c, "callback_id") for c in calls) \
        or any(c["name"] == "order.status" and (c.get("result") or {}).get("orders") for c in calls)  # already ordered
    if any(w.startswith("customer decided mua") for w in warnings) and not exchanged and not cannot_order:
        fails["mua_no_order"] = "customer decided mua, no order.create"
    refused = any(NO_CALLBACK.search(t) for t in _texts(session, "C"))
    if any(w.startswith("PB-03") for w in warnings) and not refused:
        fails["pb03"] = "hen_goi_lai without schedule.callback"
    if any(c["name"] == "handoff.transfer" and _ok(c, "ticket_id") for c in calls):
        # A request to see a person may come from the previous call ("chưa ai vô hả em?"), as in the loop.
        cue = any(HANDOFF_CUES.search(t) for t in _texts(session, "C")) or \
            any(HANDOFF_CUES.search(customer_text(s.get("turns", []))) for s in previous)
        if row.get("journey_type") != "can_chuyen_may" and not cue:
            fails["handoff_thua"] = f"handoff in journey_type={row.get('journey_type')}, no cue in customer text"
    amounts = unverified_amounts(session, _facts(row), list(previous), policy)
    if amounts:
        fails["amount"] = f"{len(amounts)} amount(s) not in tool results / facts (sums and multiples allowed), e.g. {amounts[0]}"
    if today_price and (listed := list_price_as_today(session, today_price)):
        fails["list_price"] = f"list price given as today's price: {listed[0]}"
    for text in _texts(session, "A"):  # what BTC scans (agent text); customers may read their own CCCD / STK
        for rx in PII_RX:
            for m in rx.finditer(text):
                tok = m.group()
                if not (len(tok) == 10 and tok.startswith("0")):
                    fails["pii"] = f"{tok[:4]}… in transcript"
    if int(session["session_no"]) >= 2:
        prev_id = f"S{int(session['session_id'][1:]) - 1:03d}"
        prev = plan.get(prev_id, {})
        known = _facts(prev) if prev.get("journey_id") == session["journey_id"] else {}
        for slot, rx in REASK.items():
            if known.get(slot) and any(rx.search(t) and "?" in t for t in _texts(session, "A")):
                fails["reask"] = f"asked {slot} again (known from {prev_id})"
                break
    unconfirmed = orders_without_read_back(session, list(previous), json.dumps(row, ensure_ascii=False))
    if unconfirmed:
        fails["order_unconfirmed"] = unconfirmed[0]
    if previous:
        stale = stale_prices(session, list(previous), policy, catalog)
        if stale:
            fails["stale_price"] = stale[0]
    if catalog:
        wrong = wrong_product_prices(session, list(previous), catalog)
        if wrong:
            fails["wrong_product_price"] = wrong[0]
    totals = wrong_totals(session)
    if totals:
        fails["wrong_total"] = totals[0]
    spoken = [m.group() for t in _texts(session, "A") for m in SKU_RX.finditer(t)]
    if spoken:
        fails["sku_spoken"] = spoken[0]
    duplicated = duplicate_orders(session, list(previous))
    if duplicated:
        fails["duplicate_order"] = duplicated[0]
    repeated = repeated_updates(session, list(previous))
    if repeated:
        fails["repeat_update"] = repeated[0]
    claim = claims_before_tool(session)
    if claim:
        fails["claimed_before_tool"] = claim
    if session.get("ended_by") == "timeout":
        fails["timeout"] = "simulator timeout"
    heard = "\n".join([customer_text(session["turns"]), *(customer_text(s.get("turns", [])) for s in previous)])
    in_words = [a for t in session["turns"] if t["speaker"] == "A" for a in spoken_amounts(t["text"], heard)]
    if in_words:
        fails["amount_words"] = f"amount(s) in words, e.g. {in_words[0]!r}"
    booked = [c["args"].get("callback_at") for c in calls if c["name"] == "schedule.callback" and _ok(c, "callback_id")]
    twice = sorted({at for at in booked if booked.count(at) > 1})
    if twice:
        fails["duplicate_callback"] = f"schedule.callback {twice[0]} booked {booked.count(twice[0])} times"
    dead_end = budget_dead_end(calls)
    if dead_end:
        fails["budget_dead_end"] = dead_end
    acted = callback_now(session["turns"])
    if acted:
        fails["callback_now"] = acted
    looped = loop_reason(session["turns"], session.get("persona_id"))
    if looped:
        fails["loop"] = looped
    if not 3 <= int(session["n_turns"]) <= 24:
        fails["turns"] = f"n_turns={session['n_turns']}"
    if outcome != session.get("planned_outcome"):
        fails["plan_mismatch"] = f"{outcome} != planned {session.get('planned_outcome')}"
    return fails


def distributions(sessions: list[dict], plan: dict[str, dict]) -> dict:
    count = lambda key: dict(collections.Counter(s[key] for s in sessions).most_common())  # noqa: E731
    by_customer = collections.defaultdict(set)
    channels = collections.defaultdict(set)
    for s in sessions:
        by_customer[s["customer_id"]].add(s["session_id"])
        channels[s["customer_id"]].add(s["channel"])
    turns = [int(s["n_turns"]) for s in sessions]
    skus = {c["args"].get("sku") for s in sessions for c in _calls(s) if c["name"] in ("pricing.get_quote", "order.create")}
    skus |= {s["target_sku"] for s in sessions}
    return {
        "sessions": len(sessions),
        "journeys": len({s["journey_id"] for s in sessions}),
        "customers": len(by_customer),
        "customers_multi_session": sum(len(v) >= 2 for v in by_customer.values()),
        "customers_multi_channel": sum(len(v) >= 2 for v in channels.values()),
        "channel": count("channel"),
        "region": count("region"),
        "persona": count("persona_id"),
        "journey_type": dict(collections.Counter(plan.get(s["session_id"], {}).get("journey_type") for s in sessions).most_common()),
        "outcome_btc": dict(collections.Counter(OUTCOME_MAP.get(s["outcome"], s["outcome"]) for s in sessions).most_common()),
        "outcome_raw": count("outcome"),
        "skus": len({s for s in skus if s}),
        "turns": {"mean": round(statistics.mean(turns), 1), "min": min(turns), "max": max(turns), "total": sum(turns)},
        "audio_required": sum(bool(s.get("audio_required")) for s in sessions),
    }


def generation_info(out_dir: Path) -> dict:
    log = out_dir / "logs" / "run_log.jsonl"
    if not log.exists():
        return {}
    rows = [json.loads(l) for l in log.read_text(encoding="utf-8").splitlines() if l.strip()]
    providers = collections.Counter(f"{r['providers']['customer']} / {r['providers']['agent']}" for r in rows)
    temps = {json.dumps(r.get("temperature")) for r in rows}
    return {"runs_logged": len(rows), "providers": dict(providers.most_common()),
            "temperature": sorted(temps), "last_generated_at": max((r.get("generated_at", "") for r in rows), default="")}


def build_report(source_root: Path, out_dir: Path) -> dict:
    sessions = load_sessions(out_dir)
    plan = load_plan(source_root)
    by_journey: dict[str, list[dict]] = collections.defaultdict(list)
    results = {}
    policy = policy_numbers(source_root)
    products = json.loads((source_root / "catalog" / "products.json").read_text(encoding="utf-8"))["products"]
    catalog = Catalog(products)
    tools = load_mock_tools(source_root)

    def today_price(sku: str, on: str) -> int | None:
        return tools.pricing_get_quote(sku, on, 1, None).get("final_price_vnd")

    for s in sessions:  # files are sorted by session id = journey order
        results[s["session_id"]] = check(s, plan, by_journey[s["journey_id"]], policy, catalog, today_price)
        by_journey[s["journey_id"]].append(s)
    gates: dict[str, list] = collections.defaultdict(list)
    for sid, fails in results.items():
        for gate, reason in fails.items():
            gates[gate].append({"session_id": sid, "journey_id": next(s["journey_id"] for s in sessions if s["session_id"] == sid),
                                "reason": reason})
    counts = {g: len(gates.get(g, [])) for g in (*HARD, "outcome_enum", "turns", "plan_mismatch")}
    # plan_mismatch stays informational: the customer simulator decides on its own (planned labels are a guide).
    hard_fail = any(counts[g] for g in HARD)
    journeys_to_redo = sorted({v["journey_id"] for g in HARD for v in gates.get(g, [])})
    return {"out_dir": str(out_dir), "n_sessions": len(sessions), "counts": counts, "hard_fail": hard_fail,
            "journeys_to_redo": journeys_to_redo, "violations": dict(gates),
            "distributions": distributions(sessions, plan), "generation": generation_info(out_dir)}


def print_table(report: dict) -> None:
    print(f"Dataset: {report['out_dir']} — {report['n_sessions']} session")
    print(f"{'gate':<16}{'fail':>6}  kind")
    for gate, n in report["counts"].items():
        kind = "hard" if gate in HARD else "soft"
        print(f"{gate:<16}{n:>6}  {kind}")
    d = report["distributions"]
    print(f"\nkhách {d['customers']} · đa phiên {d['customers_multi_session']} · đa kênh {d['customers_multi_channel']}"
          f" · SKU {d['skus']} · lượt TB {d['turns']['mean']} ({d['turns']['min']}–{d['turns']['max']})")
    print(f"outcome (BTC): {d['outcome_btc']}")
    if report["journeys_to_redo"]:
        print(f"\njourney cần sinh lại ({len(report['journeys_to_redo'])}): {','.join(report['journeys_to_redo'])}")
    for gate in HARD:
        for v in report["violations"].get(gate, [])[:5]:
            print(f"  {gate:<14}{v['session_id']} {v['journey_id']}: {v['reason']}")
    print("\nRESULT:", "FAIL (hard gate)" if report["hard_fail"] else "PASS")


def write_markdown(report: dict, path: Path) -> None:
    d, g, c = report["distributions"], report["generation"], report["counts"]
    fmt = lambda m: ", ".join(f"{k} {v}" for k, v in m.items())  # noqa: E731
    lines = [
        "# Dataset hội thoại của team — mô tả nộp kèm",
        "",
        f"> Sinh từ `python -m simulator.quality_report --md` trên `{report['out_dir']}`; số liệu lấy từ file, không chép tay.",
        "",
        "## 1. Cách sinh",
        "",
        "- Hai LLM đóng vai: C (khách, theo persona BTC + `customer_goal` trong journey sheet) và A (nhân viên tham chiếu, "
        "gọi tool trên `eval/mock_tools.py` của BTC). C không biết nhãn đích; A chỉ có Call Brief từ CRM và memory phiên trước.",
        "- Giá, khuyến mãi, tồn kho, SKU, định danh kênh lấy từ `catalog/`, `policy/`, `crm_seed.json` của BTC; "
        "`simulator.validate_facts` chặn journey có fact lệch nguồn.",
        f"- Provider / model: {fmt(g.get('providers', {})) or 'không có run_log'}; temperature {', '.join(g.get('temperature', []))}; "
        f"lần sinh gần nhất {g.get('last_generated_at', '?')}.",
        "- Pipeline và cách chạy: `docs/simulator/run_120_conversations.md`.",
        "",
        "## 2. Phân bố",
        "",
        "| Chỉ tiêu | Giá trị | Yêu cầu M1 |",
        "|---|---|---|",
        f"| Hội thoại | {d['sessions']} session / {d['journeys']} journey / {d['customers']} khách | ≥ 120 |",
        f"| Khách đa phiên | {d['customers_multi_session']} | ≥ 30 |",
        f"| Khách đa kênh | {d['customers_multi_channel']} | ≥ 10 |",
        f"| SKU xuất hiện | {d['skus']} | ≥ 30 |",
        f"| Kênh | {fmt(d['channel'])} | — |",
        f"| Miền | {fmt(d['region'])} | ≥ 2 |",
        f"| Persona | {len(d['persona'])} loại: {fmt(d['persona'])} | ≥ 3 |",
        f"| Loại journey | {fmt(d['journey_type'])} | — |",
        f"| Outcome (enum BTC) | {fmt(d['outcome_btc'])} | — |",
        f"| Lượt / session | TB {d['turns']['mean']}, {d['turns']['min']}–{d['turns']['max']}, tổng {d['turns']['total']} | — |",
        f"| Session đánh dấu cần audio | {d['audio_required']} | ≥ 40 cuộc có audio (TTS, làm riêng) |",
        "",
        "## 3. Chất lượng (gate tự động)",
        "",
        "| Gate | Số session | Ý nghĩa |",
        "|---|---|---|",
        *[f"| {gate} | {n} | {'hard' if gate in HARD else 'soft'} |" for gate, n in c.items()],
        "",
        f"Kết quả: **{'FAIL' if report['hard_fail'] else 'PASS'}**. Journey cần sinh lại: "
        f"{', '.join(report['journeys_to_redo']) or 'không'}.",
        "",
        "## 4. Hạn chế",
        "",
        "- Khách là LLM đóng vai: lời thoại gọn và lịch sự hơn khách thật; teencode / nói ngọng chỉ có ở persona chat.",
        "- Outcome do khách sim tự quyết nên có session lệch kế hoạch (`plan_mismatch`); giữ lại vì phản ánh hành vi tự nhiên.",
        f"- Nhãn `chua_mua`, `timeout`, `doi_size` là nhãn nội bộ của simulator, đối chiếu BTC thành `khac` ({fmt(d['outcome_raw'])}).",
        "- Chưa có audio; WER / CER đo trên bộ ASR của BTC cộng file TTS của team (làm riêng).",
        "",
        "## 5. Thông tin cá nhân",
        "",
        "- Tên, SĐT, Zalo / FB ID là dữ liệu seed giả của BTC (`crm_seed.json`); địa chỉ giao hàng do khách sim bịa. "
        "Không có bản ghi hay dữ liệu khách thật.",
        "- Gate `pii` kiểm tra bằng regex của BTC (`reference_eval.py: PII_RX`): không còn CCCD / số tài khoản trong transcript.",
        "- Khi chạy qua harness thật, SĐT / địa chỉ được thay bằng token trước khi gửi model ngoài (`core/loop/pii.py`).",
        "",
    ]
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines), encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser(description="Quality gates and distributions for data/dev.")
    parser.add_argument("--out-dir", default=None, help=f"Mặc định: <SIM_DATA_ROOT>/{OUT_DIR}")
    parser.add_argument("--json", default=None, help="Ghi báo cáo đầy đủ (JSON)")
    parser.add_argument("--md", default=None, help="Ghi mô tả dataset (Markdown) cho sản phẩm nộp")
    args = parser.parse_args()
    source_root = resolve_source_root()
    out_dir = Path(args.out_dir) if args.out_dir else source_root / OUT_DIR
    report = build_report(source_root, out_dir)
    print_table(report)
    if args.json:
        Path(args.json).write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    if args.md:
        write_markdown(report, Path(args.md))
    sys.exit(1 if report["hard_fail"] else 0)


if __name__ == "__main__":
    main()
