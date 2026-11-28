"""Quality report for the generated dataset (`data/dev`): one command, one table, the sessions that fail each gate.

    python -m simulator.quality_report                      # table on stdout, exit 1 when a hard gate fails
    python -m simulator.quality_report --json report.json   # also write the full report
    python -m simulator.quality_report --md docs/data-simulator/dataset-report.md   # dataset description for the submission (F)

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

from simulator.context_loader import REPO_ROOT, TEAM_CUSTOMERS_FILE, journey_path, load_mock_tools, resolve_source_root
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


def load_plan() -> dict[str, dict]:
    with journey_path().open(encoding="utf-8-sig") as f:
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
    plan = load_plan()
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
            "distributions": distributions(sessions, plan), "generation": generation_info(out_dir),
            "submission": submission_stats(source_root, sessions, products) | coverage_of_records(out_dir, sessions)}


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


# One line per gate for the submission document (Vietnamese, plain wording).
GATE_NOTES = {
    "chot_no_order": "ghi chốt đơn nhưng không tạo đơn",
    "mua_no_order": "khách quyết mua mà không có đơn",
    "pb03": "khách hẹn gọi lại mà không đặt lịch",
    "handoff_thua": "chuyển máy không có lý do",
    "amount": "agent nói số tiền không có trong kết quả tool hay dữ liệu",
    "pii": "agent đọc lại CCCD / số tài khoản",
    "reask": "cuộc sau hỏi lại điều đã biết",
    "order_unconfirmed": "tạo đơn khi chưa kiểm kho và đọc lại đơn",
    "stale_price": "đọc giá của cuộc trước khi chưa tra lại",
    "wrong_product_price": "lấy giá sản phẩm này gán cho sản phẩm khác",
    "wrong_total": "tổng tiền không khớp",
    "sku_spoken": "đọc mã SKU nội bộ cho khách",
    "claimed_before_tool": "nói đã làm xong trước khi tool chạy",
    "repeat_update": "sửa đơn lặp lại",
    "duplicate_order": "đặt trùng đơn",
    "timeout": "hội thoại bị cắt vì quá lâu",
    "loop": "lặp lại câu đã nói",
    "amount_words": "đọc số tiền bằng chữ",
    "duplicate_callback": "đặt cùng một lịch gọi lại hai lần",
    "list_price": "nói giá niêm yết như giá hôm nay",
    "budget_dead_end": "không có mẫu trong ngân sách mà không tìm lại khi bỏ trần giá",
    "callback_now": "diễn luôn cuộc gọi lại ngay trong cuộc hiện tại",
    "outcome_enum": "kết quả cuộc gọi ngoài danh sách của BTC",
    "turns": "số lượt ngoài khoảng 3–24",
    "plan_mismatch": "kết quả khác kế hoạch (khách sim tự quyết)",
}
INDUSTRY_NAMES = {"gia-dung": "gia dụng", "thoi-trang": "thời trang", "me-be": "mẹ & bé"}


def coverage_of_records(out_dir: Path, sessions: list[dict]) -> dict:
    """How many sessions the chunk index and the generation log actually list."""
    ids = {s["session_id"] for s in sessions}
    index, log = out_dir / "index.json", out_dir / "logs" / "run_log.jsonl"
    indexed = {i for c in json.loads(index.read_text(encoding="utf-8"))["chunks"] for i in c["session_ids"]} \
        if index.exists() else set()
    logged = {json.loads(l)["session_id"] for l in log.read_text(encoding="utf-8").splitlines() if l.strip()} \
        if log.exists() else set()
    return {"not_indexed": len(ids - indexed), "logged": len(ids & logged)}


AUDIO_REPO = "https://huggingface.co/datasets/dvidnguyen/sudocode2026-asr-audio"  # scripts/download_asr_audio.sh
TEST_SETS = (("public", "đọc từng ca để sửa agent"), ("private_v1", "mốc cũ, đã dùng để sửa"),
             ("private_v2", "tập của bảng chỉ số, đã dùng để sửa"))


def test_set_rows(root: Path) -> tuple[list[str], int]:
    """Markdown rows of the scenario sets built from the conversations, and how many journeys sit in two or more."""
    rows, seen = [], collections.Counter()
    for name, role in TEST_SETS:
        files = sorted((root / name).glob("J*.json"))
        if files:
            calls = sum(len(json.loads(f.read_text(encoding="utf-8"))["calls"]) for f in files)
            seen.update(f.stem for f in files)
            rows.append(f"| `eval/testsets/{name}/` | {len(files)} | {calls} | {role} |")
    return rows, sum(n > 1 for n in seen.values())


def submission_stats(source_root: Path, sessions: list[dict], products: list[dict]) -> dict:
    """Counts the brief asks for that need more than the transcripts: audio, noise, industry, PII, catalog."""
    industry = {sku: p["category"].split("/")[0] for p in products
                for sku in (p["sku"], *(v["variant_sku"] for v in p.get("variants") or []))}
    channels, per_customer = collections.defaultdict(set), collections.Counter()
    for s in sessions:
        channels[s["customer_id"]].add(s["channel"])
        per_customer[s["customer_id"]] += 1
    pii_customer = sorted(
        s["session_id"] for s in sessions
        if any(not (len(m) == 10 and m.startswith("0"))
               for t in _texts(s, "C") for rx in PII_RX for m in rx.findall(re.sub(r"(?<=\d)[ .\-](?=\d)", "", t))))
    new_file = REPO_ROOT / TEAM_CUSTOMERS_FILE
    new_ids = set()
    if new_file.exists():
        data = json.loads(new_file.read_text(encoding="utf-8"))
        new_ids = {c["customer_id"] for c in (data.get("customers", []) if isinstance(data, dict) else data)}
    stats = {
        "customers_three_sessions": sum(n >= 3 for n in per_customer.values()),
        "customers_call_and_chat": sum("hotline" in c and len(c) > 1 for c in channels.values()),
        "team_customers": len(new_ids & set(per_customer)),
        "industry": dict(collections.Counter(
            INDUSTRY_NAMES.get(industry.get(s["target_sku"]), "khác") for s in sessions).most_common()),
        "catalog_products": len(products),
        "catalog_skus": sum(len(p.get("variants") or []) or 1 for p in products),
        "pii_customer_sessions": pii_customer,
    }
    asr = REPO_ROOT / "data" / "asr_team"
    if (asr / "manifest.jsonl").exists():
        def rows(name: str) -> list[dict]:
            return [json.loads(l) for l in (asr / name).read_text(encoding="utf-8").splitlines() if l.strip()]

        manifest, noise = rows("manifest.jsonl"), rows("noise.jsonl") if (asr / "noise.jsonl").exists() else []
        truth = json.loads((asr / "ground_truth.json").read_text(encoding="utf-8"))["dialogues"]
        stats["audio"] = {
            "sessions": len(manifest),
            "hours": sum(r["duration_sec"] for r in manifest) / 3600,
            "region": dict(collections.Counter(r["region"] for r in manifest).most_common()),
            "voices": len({r[side]["voice"] for r in manifest for side in ("agent", "customer")}),
            "agent_voices": sorted({r["agent"]["voice"] for r in manifest}),
            "engine": sorted({f"{r['tts']['engine']} {r['tts']['version']}" for r in manifest}),
            "noisy": len(noise),
            "noise_kind": dict(collections.Counter(r["kind"] for r in noise).most_common()),
            "phone_entities": sum("phone" in (t.get("entities") or {}) for d in truth for t in d["turns"]),
        }
    return stats


def write_markdown(report: dict, path: Path) -> None:
    d, g, c = report["distributions"], report["generation"], report["counts"]
    x = report["submission"]
    a = x.get("audio")
    n = d["sessions"]
    num = lambda v, digits=1: f"{v:.{digits}f}".replace(".", ",")  # noqa: E731
    fmt = lambda m: ", ".join(f"{k} {v}" for k, v in m.items())  # noqa: E731
    out_dir = Path(report["out_dir"])
    shown = out_dir.relative_to(REPO_ROOT).as_posix() if out_dir.is_relative_to(REPO_ROOT) else out_dir.as_posix()
    regions = {"bac": "Bắc", "trung": "Trung", "nam": "Nam"}
    by_region = lambda m: ", ".join(f"{regions.get(k, k)} {v}" for k, v in m.items())  # noqa: E731
    failing = {v["session_id"] for gate in HARD for v in report["violations"].get(gate, [])}
    kinds = list(d["journey_type"].items())
    models = sorted({m.split("/", 1)[1] for pair in g.get("providers", {}) for m in pair.split(" / ")})
    audio_rows = [] if not a else [
        f"| Cuộc có audio | {a['sessions']} cuộc, {num(a['hours'], 2)} giờ | ≥ 40, ≥ 1 giờ | ≥ 100, ≥ 3 giờ |",
        f"| Audio có nhiễu | {a['noisy']}/{a['sessions']} ({num(100 * a['noisy'] / a['sessions'])}%) | — | ≥ 20% |",
    ]
    audio_how = [] if not a else [
        f"- **Audio:** TTS chạy local ({', '.join(a['engine'])}), {a['voices']} giọng mẫu, giọng khách theo miền; "
        f"agent dùng một giọng ({', '.join(a['agent_voices'])}). Trước khi đọc, mỗi lượt được viết lại thành văn nói "
        "(số, tên sản phẩm đọc thành chữ); bản văn nói đó cũng là đáp án ASR. Cách làm: "
        "[`docs/architecture/voice/audio.md`](../architecture/voice/audio.md).",
        f"- **Nhiễu:** tổng hợp bằng code (`simulator/audio/noise.py`), không dùng ghi âm người: "
        f"{a['noise_kind'].get('duong_pho', 0)} cuộc tiếng đường phố, {a['noise_kind'].get('song_yeu', 0)} cuộc sóng yếu.",
    ]
    audio_limits = [] if not a else [
        f"- Audio chỉ có ở {a['sessions']}/{n} phiên và hoàn toàn là TTS, không có người thật. Miền Trung đọc số như "
        "miền Nam (giả định của đội, chưa kiểm chứng). Nhiễu là tổng hợp.",
        f"- Đáp án audio của đội có {a['phone_entities']} lượt chứa số điện thoại, nên bộ này gần như không đo được "
        "độ chính xác số điện thoại của ASR.",
    ]
    lines = [
        "# Dataset hội thoại của team — mô tả nộp kèm",
        "",
        f"> Sinh từ `python -m simulator.quality_report --md docs/data-simulator/dataset-report.md` trên `{shown}`; "
        "số liệu lấy từ file, không chép tay.",
        "",
        "## 1. Cách sinh",
        "",
        "- **Kịch bản:** mỗi journey là chuỗi phiên của một khách, lên trước trong `data/customer_journey_final.csv`.",
        "- **Hội thoại:** hai LLM đóng vai. C là khách (persona BTC + mục tiêu trong journey), không biết nhãn đích. "
        "A là nhân viên tham chiếu, chỉ có Call Brief từ CRM và bộ nhớ phiên trước, gọi tool trên "
        "`eval/mock_tools.py` của BTC.",
        "- **Nguồn sự thật:** giá, khuyến mãi, tồn kho, SKU lấy từ `catalog/` và `policy/` của BTC; "
        "`simulator.validate_facts` chặn journey có dữ kiện lệch nguồn.",
        f"- **Model sinh:** {', '.join(models) or 'không có log'}, đổi vai khách / agent xen kẽ.",
        *audio_how,
        "- Cách chạy: [`generation-plan.md`](generation-plan.md).",
        "",
        "## 2. Phân bố",
        "",
        "| Chỉ tiêu (đề C.1) | Giá trị | M1 | M2 |",
        "|---|---|---|---|",
        f"| Hội thoại | {n} phiên, {d['journeys']} journey, {d['customers']} khách | ≥ 120 | ≥ 250 |",
        *audio_rows,
        f"| Khách đa phiên | {d['customers_multi_session']} ({x['customers_three_sessions']} khách ≥ 3 phiên) "
        "| ≥ 30 | ≥ 60, có khách ≥ 3 phiên |",
        f"| Khách có cả cuộc gọi và chat | {x['customers_call_and_chat']} | ≥ 10 | ≥ 30 |",
        f"| Ngành hàng (số phiên) | {fmt(x['industry'])} | 1 | 3 |",
        f"| Miền của khách (số phiên) | {by_region(d['region'])} | 2 | 3 |",
        f"| Catalog (của BTC) | {x['catalog_products']} sản phẩm, {x['catalog_skus']} SKU tính cả biến thể "
        "| ≥ 30 SKU | ≥ 100 SKU |",
        f"| Persona | {len(d['persona'])} loại | ≥ 3 | thêm 2 persona M2 |",
        "",
        f"- **Kênh:** {fmt(d['channel'])}.",
        f"- **Persona:** {fmt(d['persona'])}.",
        f"- **Kết quả cuộc gọi:** {fmt(d['outcome_btc'])}.",
        f"- **Độ dài:** trung bình {num(d['turns']['mean'])} lượt một phiên "
        f"({d['turns']['min']}–{d['turns']['max']}), tổng {d['turns']['total']} lượt.",
        f"- **SKU xuất hiện trong hội thoại:** {d['skus']}.",
        f"- **Loại journey:** {len(kinds)} loại; nhiều nhất: {fmt(dict(kinds[:8]))} (số phiên).",
        *([f"- **Audio theo miền khách:** {by_region(a['region'])} cuộc."] if a else []),
        "",
        "## 3. Chất lượng (kiểm tra tự động bằng code)",
        "",
        f"**{len(failing)}/{n} phiên ({num(100 * len(failing) / n)}%) vi phạm ít nhất một kiểm tra bắt buộc**, thuộc "
        f"{len(report['journeys_to_redo'])} journey. Các phiên này chưa được sinh lại.",
        "",
        "| Kiểm tra | Bắt lỗi gì | Loại | Số phiên |",
        "|---|---|---|---|",
        *[f"| `{gate}` | {GATE_NOTES.get(gate, '')} | {'bắt buộc' if gate in HARD else 'tham khảo'} | {count} |"
          for gate, count in c.items()],
        "",
        f"Journey còn lỗi: {', '.join(report['journeys_to_redo']) or 'không'}. Xem từng phiên: "
        "`python -m simulator.quality_report --json <file>`.",
        "",
        "## 4. Hạn chế",
        "",
        "- Khách và agent đều là LLM đóng vai: lời gọn và lịch sự hơn người thật; teencode chỉ có ở phiên chat.",
        f"- Kết quả cuộc gọi do khách sim tự quyết, {c.get('plan_mismatch', 0)} phiên khác kế hoạch; giữ lại.",
        f"- Phân bố lệch: kênh hotline chiếm {d['channel'].get('hotline', 0)}/{n} phiên; số phiên giữa các ngành "
        "và persona không đều.",
        *audio_limits,
        f"- Log sinh (model, nhiệt độ) chỉ còn cho {x['logged']}/{n} phiên, nên danh sách model ở mục 1 có thể thiếu.",
        f"- Các phiên còn lỗi ở mục 3 ({len(failing)} phiên) không nên dùng làm mẫu trả lời đúng.",
        "",
        "## 5. Thông tin cá nhân",
        "",
        f"- Không có bản ghi hay dữ liệu khách thật. Khách lấy từ `crm_seed.json` của BTC (dữ liệu giả) và "
        f"{x['team_customers']} khách giả đội tạo thêm (`{TEAM_CUSTOMERS_FILE}`); địa chỉ giao hàng do khách sim bịa.",
        f"- {len(x['pii_customer_sessions'])} phiên có khách đọc CCCD / số tài khoản **giả** để thử việc che dữ liệu "
        f"({', '.join(x['pii_customer_sessions']) or 'không có'}). Lời agent đọc lại số này: {c.get('pii', 0)} phiên "
        "(kiểm bằng regex `PII_RX` như script chấm của BTC).",
        "- Khi chạy qua harness, SĐT và địa chỉ được thay bằng token, CCCD / số tài khoản chỉ giữ 4 số cuối, "
        "trước khi gửi model ngoài (`core/agent/pii.py`).",
        "",
        "## 6. File và cách lấy",
        "",
        "| Nội dung | Ở đâu |",
        "|---|---|",
        f"| Hội thoại | `{shown}/<chunk>/Sxxx.json` |",
        "| Kế hoạch journey | `data/customer_journey_final.csv` |",
        "| Đáp án ASR, danh sách audio, nhiễu | `data/asr_team/ground_truth.json`, `manifest.jsonl`, `noise.jsonl` |",
        f"| File WAV (không nằm trong git) | `bash scripts/download_asr_audio.sh`, từ [Hugging Face]({AUDIO_REPO}) (công khai) |",
        "| Dựng lại audio nhiễu | `PYTHONPATH=. python -m simulator.audio.noise` |",
        "",
        f"Số liệu trên chỉ tính `{shown}/`. `data/sim_2026-11-21/` là thư mục làm việc của đợt sinh ngày 21/11, "
        "không cộng thêm.",
        *([f"`{shown}/index.json` chưa liệt kê {x['not_indexed']} phiên sinh bổ sung (chúng có file phiên và đã dùng "
           "trong `eval/testsets/public`); đếm theo file phiên."] if x["not_indexed"] else []),
        "",
    ]
    rows, shared = test_set_rows(REPO_ROOT / "eval" / "testsets")
    if rows:
        lines += [
            "## 7. Tập test dựng từ các hội thoại",
            "",
            "| Thư mục | Kịch bản | Cuộc | Vai trò |",
            "|---|---|---|---|",
            *rows,
            "",
            f"Kịch bản theo định dạng BTC, nhãn dựng bằng `python -m eval.testsets.build_from_dev`. {shared} journey nằm ở "
            "hơn một tập; vai trò từng tập ghi ở `eval/testsets/protocol.json`.",
            "",
        ]
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines), encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser(description="Quality gates and distributions for data/dev.")
    parser.add_argument("--out-dir", default=None, help=f"Mặc định: {OUT_DIR}")
    parser.add_argument("--json", default=None, help="Ghi báo cáo đầy đủ (JSON)")
    parser.add_argument("--md", default=None, help="Ghi mô tả dataset (Markdown) cho sản phẩm nộp")
    args = parser.parse_args()
    source_root = resolve_source_root()
    out_dir = Path(args.out_dir) if args.out_dir else REPO_ROOT / OUT_DIR
    report = build_report(source_root, out_dir)
    print_table(report)
    if args.json:
        Path(args.json).write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    if args.md:
        write_markdown(report, Path(args.md))
    sys.exit(1 if report["hard_fail"] else 0)


if __name__ == "__main__":
    main()
