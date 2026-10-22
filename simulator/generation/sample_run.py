from __future__ import annotations

import argparse
import json

from simulator.config.env import load_env_file, optional_env
from simulator.generation.batch_run import transcript_record
from simulator.generation.conversation_loop import run_session
from simulator.llm.registry import create_role_llm_clients
from simulator.context_loader import load_simulation_context, resolve_source_root
from simulator.customer_state import CustomerState
from simulator.prompt_builder import build_messages_for_role
from simulator.context_loader import load_mock_tools


def main() -> None:
    load_env_file()
    args = _parse_args()
    session_id = args.session or optional_env("SIM_SAMPLE_SESSION_ID", "S001")
    context = load_simulation_context(session_id)

    if args.dry_run:
        state = CustomerState.for_session(context.persona, context.session["session_no"])
        previews = {
            role: build_messages_for_role(role, context, [], customer_state=state.snapshot())
            for role in ("customer", "agent")
        }
        print(
            json.dumps(
                {
                    "session_id": context.session["session_id"],
                    "customer_id": context.session["customer_id"],
                    "persona_id": context.session["persona_id"],
                    "target_sku": context.session["target_sku"],
                    "dry_run_prompt_preview": {
                        role: [{"role": m.role, "content": m.content[:1500]} for m in messages]
                        for role, messages in previews.items()
                    },
                },
                ensure_ascii=False,
                indent=2,
            )
        )
        return

    # Chạy riêng một session, không có memory của session trước. Muốn chạy cả journey dùng batch_run.
    customer_llm = create_role_llm_clients("customer")[0]
    agent_llm = create_role_llm_clients("agent")[0]
    result = run_session(context, customer_llm, agent_llm, load_mock_tools(resolve_source_root()), [])
    record = {**transcript_record(context, result), "providers": {"customer": customer_llm.model, "agent": agent_llm.model}}
    print(json.dumps(record, ensure_ascii=False, indent=2))


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Run a sample C/A simulator session.")
    parser.add_argument("--session", default=None, help="Session id from customer_journey_final.csv")
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Only load context and render a prompt preview. Does not call provider APIs.",
    )
    return parser.parse_args()


if __name__ == "__main__":
    main()
