from __future__ import annotations

import argparse
import json

from telesale_agent.config.env import load_env_file, optional_env
from telesale_agent.llm.registry import create_role_llm_clients
from telesale_agent.simulator.actors import LLMSimulatorActor
from telesale_agent.simulator.context_loader import load_simulation_context
from telesale_agent.simulator.prompt_builder import build_messages_for_role
from telesale_agent.simulator.provider_rotation import RoleProviderRotator
from telesale_agent.simulator.types import ConversationTurn


def main() -> None:
    load_env_file()
    args = _parse_args()
    session_id = args.session or optional_env("SIM_SAMPLE_SESSION_ID", "S001")
    context = load_simulation_context(session_id)

    if args.dry_run:
        messages = build_messages_for_role("customer", context, [])
        print(
            json.dumps(
                {
                    "session_id": context.session["session_id"],
                    "customer_id": context.session["customer_id"],
                    "persona_id": context.session["persona_id"],
                    "target_sku": context.session["target_sku"],
                    "dry_run_prompt_preview": [
                        {"role": message.role, "content": message.content[:1200]}
                        for message in messages
                    ],
                },
                ensure_ascii=False,
                indent=2,
            )
        )
        return

    rotator = RoleProviderRotator(
        {
            "customer": create_role_llm_clients("customer"),
            "agent": create_role_llm_clients("agent"),
        }
    )

    turns: list[ConversationTurn] = []

    customer = LLMSimulatorActor("customer", rotator.next("customer"))
    turns.append(customer.next_turn(context, turns))

    agent = LLMSimulatorActor("agent", rotator.next("agent"))
    turns.append(agent.next_turn(context, turns))

    print(
        json.dumps(
            {
                "session_id": context.session["session_id"],
                "customer_id": context.session["customer_id"],
                "persona_id": context.session["persona_id"],
                "target_sku": context.session["target_sku"],
                "turns": [turn.__dict__ for turn in turns],
            },
            ensure_ascii=False,
            indent=2,
        )
    )


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Run a sample C/A simulator session.")
    parser.add_argument("--session", default=None, help="Session id from customer_journey.csv")
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Only load context and render a prompt preview. Does not call provider APIs.",
    )
    return parser.parse_args()


if __name__ == "__main__":
    main()
