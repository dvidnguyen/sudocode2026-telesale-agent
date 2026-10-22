from __future__ import annotations

import argparse
import json
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path

from telesale_sim.config.env import load_env_file
from telesale_sim.generation.conversation_loop import run_session, session_memory
from telesale_sim.llm.registry import create_role_llm_clients
from telesale_sim.llm.types import LLMClient
from telesale_sim.simulator.agent_tools import reset_tool_state
from telesale_sim.simulator.context_loader import (
    build_simulation_context,
    journey_path,
    read_customer_journey,
    resolve_source_root,
)
from telesale_sim.simulator.provider_rotation import RoleProviderRotator
from telesale_sim.simulator.source_facts import load_mock_tools
from telesale_sim.simulator.types import SessionPlan, SessionResult, SimulationContext

TRANSCRIPTS_FILE = "transcripts.jsonl"
SIMULATOR_LOG_FILE = "simulator_log.jsonl"
ERRORS_FILE = "errors.jsonl"
MANIFEST_FILE = "manifest.json"


def run_batch(
    source_root: Path,
    out_dir: Path,
    pools: dict[str, list[LLMClient]],
    *,
    run_id: str,
    seed: int,
    journey_ids: list[str] | None = None,
    limit: int | None = None,
) -> dict[str, object]:
    """Sinh hội thoại theo từng journey (đơn vị chạy lại). Journey đã có trong transcripts.jsonl được bỏ qua."""
    sessions = read_customer_journey(source_root)
    journeys = _group_journeys(sessions, journey_ids)
    if limit is not None:
        journeys = dict(list(journeys.items())[:limit])

    out_dir.mkdir(parents=True, exist_ok=True)
    done = _done_journeys(out_dir / TRANSCRIPTS_FILE)
    tools = load_mock_tools(source_root)
    rotator = RoleProviderRotator(pools)  # type: ignore[arg-type]
    counts = {"journeys_done": 0, "journeys_skipped": 0, "journeys_failed": 0, "sessions_written": 0}

    for journey_id, journey_sessions in journeys.items():
        if journey_id in done:
            counts["journeys_skipped"] += 1
            continue

        reset_tool_state(tools)
        memory: list[dict[str, object]] = []
        records: list[tuple[dict[str, object], dict[str, object]]] = []
        try:
            for session in journey_sessions:
                context = build_simulation_context(session, sessions, source_root)
                customer_llm, agent_llm = rotator.next("customer"), rotator.next("agent")
                result = run_session(context, customer_llm, agent_llm, tools, memory)
                memory.append(session_memory(context, result))
                records.append(
                    (
                        transcript_record(run_id, context, result, customer_llm, agent_llm),
                        simulator_log_record(context, result, seed),
                    )
                )
        except Exception as exc:  # noqa: BLE001 — ghi lỗi để chạy tiếp journey khác, chạy lại sau.
            counts["journeys_failed"] += 1
            _append_jsonl(out_dir / ERRORS_FILE, {"run_id": run_id, "journey_id": journey_id, "error": repr(exc)})
            continue

        # Chỉ ghi khi cả journey xong, để session sau luôn có memory của session trước.
        for transcript, log in records:
            _append_jsonl(out_dir / TRANSCRIPTS_FILE, transcript)
            _append_jsonl(out_dir / SIMULATOR_LOG_FILE, log)
        counts["journeys_done"] += 1
        counts["sessions_written"] += len(records)

    manifest = {
        "run_id": run_id,
        "updated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "journey_file": str(journey_path(source_root)),
        "seed": seed,
        "providers": {role: [f"{c.provider}/{c.model}" for c in pool] for role, pool in pools.items()},
        **counts,
    }
    (out_dir / MANIFEST_FILE).write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    return manifest


def transcript_record(
    run_id: str,
    context: SimulationContext,
    result: SessionResult,
    customer_llm: LLMClient,
    agent_llm: LLMClient,
) -> dict[str, object]:
    session = context.session
    return {
        "run_id": run_id,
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
        "providers": {
            "customer": f"{customer_llm.provider}/{customer_llm.model}",
            "agent": f"{agent_llm.provider}/{agent_llm.model}",
        },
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


def simulator_log_record(context: SimulationContext, result: SessionResult, seed: int) -> dict[str, object]:
    """Đúng các field log bắt buộc ở customer_simulator_spec.md mục 4."""
    return {
        "scenario_id": context.session["journey_id"],
        "call": f"call_{context.session['session_no']}",
        "persona_id": context.session["persona_id"],
        "seed": seed,
        "patience_trace": result.patience_trace,
        "outcome": result.outcome,
        "n_turns": len(result.turns),
        "ended_by": result.ended_by,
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


def _done_journeys(path: Path) -> set[str]:
    if not path.exists():
        return set()
    with path.open(encoding="utf-8") as file:
        return {json.loads(line)["journey_id"] for line in file if line.strip()}


def _append_jsonl(path: Path, record: dict[str, object]) -> None:
    with path.open("a", encoding="utf-8") as file:
        file.write(json.dumps(record, ensure_ascii=False) + "\n")


def main() -> None:
    load_env_file()
    parser = argparse.ArgumentParser(description="Sinh hội thoại C-A cho các journey trong customer_journey_final.csv.")
    parser.add_argument("--run-id", default=datetime.now().strftime("run-%Y%m%d-%H%M%S"))
    parser.add_argument("--out-dir", default="outputs/runs", help="Thư mục cha; output ghi vào <out-dir>/<run-id>/")
    parser.add_argument("--journeys", default="", help="Danh sách journey_id, ví dụ J001,J031. Mặc định: tất cả")
    parser.add_argument("--limit", type=int, default=None, help="Chỉ chạy N journey đầu (để thử)")
    parser.add_argument("--seed", type=int, default=0, help="Ghi vào simulator log; provider hiện chưa nhận seed")
    args = parser.parse_args()

    pools = {"customer": create_role_llm_clients("customer"), "agent": create_role_llm_clients("agent")}
    manifest = run_batch(
        resolve_source_root(),
        Path(args.out_dir) / args.run_id,
        pools,
        run_id=args.run_id,
        seed=args.seed,
        journey_ids=[item.strip() for item in args.journeys.split(",") if item.strip()] or None,
        limit=args.limit,
    )
    print(json.dumps(manifest, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
