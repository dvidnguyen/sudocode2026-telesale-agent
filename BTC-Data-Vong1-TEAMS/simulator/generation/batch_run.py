from __future__ import annotations

import argparse
import json
import sys
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path

from config.env import load_env_file
from simulator.generation.conversation_loop import GenerationError, run_session, session_memory
from simulator.llm.registry import create_role_llm_clients
from simulator.llm.types import LLMClient
from simulator.agent_tools import reset_tool_state
from simulator.context_loader import (
    build_simulation_context,
    journey_path,
    load_mock_tools,
    read_customer_journey,
    resolve_source_root,
)
from simulator.types import SessionPlan, SessionResult, SimulationContext

DEFAULT_OUT_DIR = "data/dev"  # tương đối với SIM_DATA_ROOT
CHUNK_SIZE = 20
INDEX_FILE = "index.json"
# Log để làm proof (provider/model sinh từng session) và lỗi; tách khỏi file session.
RUN_LOG_FILE = "logs/run_log.jsonl"
ERRORS_FILE = "logs/errors.jsonl"
# --redo moves the old sessions here (one folder per run) instead of deleting them, to diagnose them later.
ARCHIVE_DIR = "logs/archive"


def check_call_brief(brief: dict[str, object], tools: object, memory: list[dict[str, object]]) -> None:
    """Raise GenerationError when the Call Brief shows an order that is neither in `crm_seed` nor created by an
    earlier session of this journey (`memory`): state left over from another journey or a failed attempt."""
    seed = {o["order_id"] for c in getattr(tools, "CRM", []) for o in c.get("orders", [])}
    own = {f["result"]["order_id"] for s in memory for f in s.get("tool_facts", [])  # type: ignore[union-attr]
           if f["name"] == "order.create" and "order_id" in f["result"]}
    people = [brief, *(brief.get("candidates") or [])]  # type: ignore[list-item]
    extra = {o["order_id"] for p in people for o in p.get("orders", [])} - seed - own  # type: ignore[union-attr]
    if extra:
        raise GenerationError(f"call_brief shows orders from outside this journey: {sorted(extra)}")


def plan_chunks(sessions: list[SessionPlan], size: int = CHUNK_SIZE) -> list[dict[str, object]]:
    """Gom journey theo thứ tự thành chunk ~`size` session; journey không bị cắt, phần dư dồn vào chunk trước."""
    chunks: list[dict[str, object]] = []
    journey_ids: list[str] = []
    session_ids: list[str] = []
    for journey_id, journey_sessions in _group_journeys(sessions, None).items():
        journey_ids.append(journey_id)
        session_ids.extend(row["session_id"] for row in journey_sessions)
        if len(session_ids) >= size:
            chunks.append(_chunk(journey_ids, session_ids))
            journey_ids, session_ids = [], []
    if session_ids:
        chunks.append(_chunk(journey_ids, session_ids))
    return chunks


def run_batch(
    source_root: Path,
    out_dir: Path,
    pools: dict[str, list[LLMClient]],
    *,
    seed: int,
    chunk_names: list[str] | None = None,
    journey_ids: list[str] | None = None,
    redo: bool = False,
) -> dict[str, object]:
    """Sinh hội thoại theo journey, ghi vào file của chunk chứa journey đó. Journey đã có output được bỏ qua,
    trừ khi `redo` (chỉ với `journey_ids`): output cũ của các journey đó được chuyển vào `logs/archive/<run>/` rồi sinh lại."""
    sessions = read_customer_journey(source_root)
    chunks = plan_chunks(sessions)
    order = {row["session_id"]: index for index, row in enumerate(sessions)}
    journeys = _group_journeys(sessions, journey_ids)

    (out_dir / "logs").mkdir(parents=True, exist_ok=True)
    done = _done_journeys(out_dir, chunks)
    if redo and journey_ids:
        done -= set(journey_ids)  # old output is dropped only after the journey was generated again
    tools = load_mock_tools(source_root)
    archive = out_dir / ARCHIVE_DIR / datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    counts = {"journeys_done": 0, "journeys_skipped": 0, "journeys_failed": 0, "sessions_written": 0}
    failed: dict[str, str] = {}  # journey -> error; its old output (if any) stays on disk and must not count as passed

    for chunk in chunks:
        if chunk_names and chunk["name"] not in chunk_names:
            continue
        for journey_id in chunk["journey_ids"]:  # type: ignore[union-attr]
            if journey_id not in journeys:
                continue
            if journey_id in done:
                counts["journeys_skipped"] += 1
                continue

            reset_tool_state(tools)
            memory: list[dict[str, object]] = []
            records: list[tuple[dict[str, object], dict[str, object]]] = []
            try:
                for session in journeys[journey_id]:
                    context = build_simulation_context(session, source_root)
                    check_call_brief(context.role_facts.agent["call_brief"], tools, memory)
                    index = order[session["session_id"]]
                    customer_llm = provider_for_session(pools["customer"], index)
                    agent_llm = provider_for_session(pools["agent"], index)
                    result = run_session(context, customer_llm, agent_llm, tools, memory)
                    memory.append(session_memory(context, result))
                    records.append(
                        (session_record(context, result, seed), run_log_record(context, chunk, customer_llm, agent_llm))
                    )
            except Exception as exc:  # noqa: BLE001 — ghi lỗi để chạy tiếp journey khác, chạy lại sau.
                counts["journeys_failed"] += 1
                failed[journey_id] = repr(exc)
                _append_jsonl(out_dir / ERRORS_FILE, {"journey_id": journey_id, "error": repr(exc), "at": _now()})
                print(f"[{chunk['name']}] {journey_id} FAILED: {exc!r}", file=sys.stderr, flush=True)
                continue

            # Chỉ ghi khi cả journey xong, để session sau luôn có memory của session trước.
            if redo:
                _drop_journeys(out_dir, [chunk], {journey_id}, archive)
            for record, log in records:
                _write_json(out_dir / str(chunk["dir"]) / f"{record['session_id']}.json", record)
                _append_jsonl(out_dir / str(chunk["file"]), summary_record(record, chunk))
                _append_jsonl(out_dir / RUN_LOG_FILE, log)
            counts["journeys_done"] += 1
            counts["sessions_written"] += len(records)
            outcomes = ", ".join(f"{r['session_id']}={r['outcome']}" for r, _ in records)
            print(f"[{chunk['name']}] {journey_id} done: {outcomes}", file=sys.stderr, flush=True)

    index = write_index(source_root, out_dir, chunks, seed)
    return {**counts, "failed_journeys": failed,
            "chunks": [(c["name"], c["sessions_written"], c["status"]) for c in index["chunks"]]}  # type: ignore[index]


def _shown(path: Path, root: Path) -> str:
    """`path` relative to `root` when inside it (a pilot journey file may live elsewhere)."""
    return str(path.relative_to(root)) if path.is_relative_to(root) else str(path)


def write_index(
    source_root: Path,
    out_dir: Path,
    chunks: list[dict[str, object]],
    seed: int,
) -> dict[str, object]:
    """index.json: kế hoạch chunk (scan từ journey file) + số session đã ghi của từng chunk."""
    out_dir.mkdir(parents=True, exist_ok=True)
    for chunk in chunks:
        written = len(_read_jsonl(out_dir / str(chunk["file"])))
        expected = len(chunk["session_ids"])  # type: ignore[arg-type]
        chunk["sessions_written"] = written
        chunk["status"] = "done" if written == expected else ("partial" if written else "todo")
    index = {
        "journey_file": _shown(journey_path(source_root), source_root),
        "chunk_size": CHUNK_SIZE,
        "seed": seed,
        "updated_at": _now(),
        "chunks": chunks,
    }
    (out_dir / INDEX_FILE).write_text(json.dumps(index, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return index


def session_record(context: SimulationContext, result: SessionResult, seed: int) -> dict[str, object]:
    """1 dòng = 1 session: transcript + `simulator_log` đúng field BTC (customer_simulator_spec.md mục 4)."""
    session = context.session
    return {
        **transcript_record(context, result),
        "simulator_log": {
            "scenario_id": session["journey_id"],
            "call": f"call_{session['session_no']}",
            "persona_id": session["persona_id"],
            "seed": seed,
            "patience_trace": result.patience_trace,
            "outcome": result.outcome,
            "n_turns": len(result.turns),
            "ended_by": result.ended_by,
        },
    }


def summary_record(record: dict[str, object], chunk: dict[str, object]) -> dict[str, object]:
    """1 dòng trong `<chunk>.jsonl`: tóm tắt session, chi tiết (lời thoại, tool calls) ở `<chunk>/<session_id>.json`."""
    keys = (
        "session_id", "journey_id", "session_no", "session_count", "customer_id", "persona_id", "channel",
        "call_date", "target_sku", "planned_outcome", "outcome", "outcome_source", "ended_by", "n_turns",
    )
    return {
        **{key: record[key] for key in keys},
        "n_warnings": len(record["warnings"]),  # type: ignore[arg-type]
        "file": f"{chunk['dir']}/{record['session_id']}.json",
    }


def run_log_record(
    context: SimulationContext,
    chunk: dict[str, object],
    customer_llm: LLMClient,
    agent_llm: LLMClient,
) -> dict[str, object]:
    return {
        "session_id": context.session["session_id"],
        "journey_id": context.session["journey_id"],
        "chunk": chunk["name"],
        "providers": {
            "customer": f"{customer_llm.provider}/{customer_llm.model}",
            "agent": f"{agent_llm.provider}/{agent_llm.model}",
        },
        "temperature": {"customer": _temperature(customer_llm), "agent": _temperature(agent_llm)},
        "generated_at": _now(),
    }


def transcript_record(context: SimulationContext, result: SessionResult) -> dict[str, object]:
    session = context.session
    return {
        "session_id": session["session_id"],
        "journey_id": session["journey_id"],
        "session_no": int(session["session_no"]),
        "session_count": int(session["session_count"]),
        "customer_id": session["customer_id"],
        "persona_id": session["persona_id"],
        "region": session["region"],
        "channel": session["channel"],
        "channel_identity": session["channel_identity"],
        "call_date": session["call_date"],
        "target_sku": session["target_sku"],
        "audio_required": session.get("audio_required", "").lower() == "yes",
        "planned_outcome": session["session_outcome"],
        "outcome": result.outcome,
        "outcome_source": result.outcome_source,
        "ended_by": result.ended_by,
        "n_turns": len(result.turns),
        "turns": [
            {
                "turn_id": turn.turn_id,
                "speaker": turn.speaker,
                "text": turn.text,
                **({"tool_calls": [asdict(call) for call in turn.tool_calls]} if turn.speaker == "A" else {}),
                **({"events": turn.events} if turn.speaker == "C" else {}),
            }
            for turn in result.turns
        ],
        "warnings": result.warnings,
    }


def provider_for_session(pool: list[LLMClient], session_index: int) -> LLMClient:
    """Round-robin theo thứ tự session trong journey file: chạy từng chunk hay cả lượt đều ra cùng provider."""
    if not pool:
        raise RuntimeError("Provider pool is empty.")
    return pool[session_index % len(pool)]


def _temperature(llm: LLMClient) -> float | None:
    # None = không gửi temperature, provider dùng mặc định.
    config = getattr(llm, "config", None)
    return getattr(config, "temperature", None)


def _chunk(journey_ids: list[str], session_ids: list[str]) -> dict[str, object]:
    name = f"{session_ids[0]}-{session_ids[-1]}"
    return {
        "name": name,
        "file": f"{name}.jsonl",
        "dir": name,
        "journey_ids": list(journey_ids),
        "session_ids": list(session_ids),
    }


def _group_journeys(sessions: list[SessionPlan], journey_ids: list[str] | None) -> dict[str, list[SessionPlan]]:
    journeys: dict[str, list[SessionPlan]] = {}
    for session in sessions:
        if journey_ids and session["journey_id"] not in journey_ids:
            continue
        journeys.setdefault(session["journey_id"], []).append(session)
    for journey_sessions in journeys.values():
        journey_sessions.sort(key=lambda row: int(row["session_no"]))
    return journeys


def _done_journeys(out_dir: Path, chunks: list[dict[str, object]]) -> set[str]:
    return {record["journey_id"] for chunk in chunks for record in _read_jsonl(out_dir / str(chunk["file"]))}


def _drop_journeys(out_dir: Path, chunks: list[dict[str, object]], journey_ids: set[str],
                   archive: Path | None = None) -> None:
    """Remove the session files and summary lines of `journey_ids` so they are generated again.

    archive: folder that receives the removed session files and summary lines; None deletes them.
    """
    for chunk in chunks:
        path = out_dir / str(chunk["file"])
        records = _read_jsonl(path)
        keep = [r for r in records if r["journey_id"] not in journey_ids]
        if len(keep) == len(records):
            continue
        for r in records:
            if r["journey_id"] not in journey_ids:
                continue
            session = out_dir / str(chunk["dir"]) / f"{r['session_id']}.json"
            if archive is not None:
                archive.mkdir(parents=True, exist_ok=True)
                _append_jsonl(archive / "summary.jsonl", r)
                if session.exists():
                    session.replace(archive / session.name)
            session.unlink(missing_ok=True)
        path.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in keep), encoding="utf-8")


def _read_jsonl(path: Path) -> list[dict[str, object]]:
    if not path.exists():
        return []
    with path.open(encoding="utf-8") as file:
        return [json.loads(line) for line in file if line.strip()]


def _write_json(path: Path, record: dict[str, object]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(record, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def _append_jsonl(path: Path, record: dict[str, object]) -> None:
    with path.open("a", encoding="utf-8") as file:
        file.write(json.dumps(record, ensure_ascii=False) + "\n")


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def main() -> None:
    load_env_file()
    parser = argparse.ArgumentParser(description="Sinh hội thoại C-A theo chunk ~20 session từ customer_journey_final.csv.")
    parser.add_argument("--out-dir", default=None, help=f"Mặc định: <SIM_DATA_ROOT>/{DEFAULT_OUT_DIR}")
    parser.add_argument("--chunks", default="", help="Tên chunk trong index.json, ví dụ S001-S020,S021-S040. Mặc định: tất cả")
    parser.add_argument("--journeys", default="", help="Chỉ chạy các journey này, ví dụ J007,J031")
    parser.add_argument("--redo", action="store_true", help="Cùng --journeys: chuyển output cũ của các journey đó vào logs/archive/ rồi sinh lại")
    parser.add_argument("--plan-only", action="store_true", help="Chỉ scan journey file và ghi index.json, không gọi API")
    parser.add_argument("--seed", type=int, default=0, help="Ghi vào simulator_log; provider hiện chưa nhận seed")
    args = parser.parse_args()

    source_root = resolve_source_root()
    out_dir = Path(args.out_dir) if args.out_dir else source_root / DEFAULT_OUT_DIR
    if args.plan_only:
        index = write_index(source_root, out_dir, plan_chunks(read_customer_journey(source_root)), args.seed)
        for chunk in index["chunks"]:  # type: ignore[union-attr]
            print(f"{chunk['name']}: {len(chunk['session_ids'])} sessions, {chunk['journey_ids'][0]}-{chunk['journey_ids'][-1]}, {chunk['status']}")
        print(f"wrote {out_dir / INDEX_FILE}")
        return

    pools = {"customer": create_role_llm_clients("customer"), "agent": create_role_llm_clients("agent")}
    summary = run_batch(
        source_root,
        out_dir,
        pools,
        seed=args.seed,
        chunk_names=[item.strip() for item in args.chunks.split(",") if item.strip()] or None,
        journey_ids=[item.strip() for item in args.journeys.split(",") if item.strip()] or None,
        redo=args.redo,
    )
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
