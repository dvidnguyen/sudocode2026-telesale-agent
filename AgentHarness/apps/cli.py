import argparse
import asyncio
import json
import sys
from uuid import uuid4

from AgentHarness.apps.bootstrap import create_service
from AgentHarness.contracts.models import ChatRequest


async def run(args):
    async with create_service(args.provider, args.out_dir) as service:
        if args.preflight:
            from langchain_core.messages import HumanMessage
            reply = await service.llm.reply([HumanMessage(content="Chỉ trả lời: OK")], [])
            print(json.dumps({"ok": bool(reply.content), "model": service.llm.model, "tools": len(service.llm_tools), "memory": "mock", "rag": "mock"}))
            return
        while True:
            text = args.text or await asyncio.to_thread(input, "Bạn (/quit để thoát): ")
            if text == "/quit":
                break
            request = ChatRequest(session_id=args.session, channel=args.channel, channel_identity=args.identity, call_date=args.date, text=text, config=args.config)
            response = await service.chat(request)
            print(json.dumps(response.model_dump(), ensure_ascii=False, indent=2))
            if args.text:
                break
        await service.end_session(args.session)


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description="LangGraph harness with LangChain agent and local BTC tools")
    parser.add_argument("--provider", choices=["fake", "gemini", "openai", "deepseek"], default=None, help="Defaults to HARNESS_PROVIDER or fake")
    parser.add_argument("--session", default=str(uuid4()))
    parser.add_argument("--identity", default="0984726714")
    parser.add_argument("--channel", default="hotline")
    parser.add_argument("--date", default="2026-10-15")
    parser.add_argument("--config", default="full", choices=["full", "baseline_no_memory"])
    parser.add_argument("--out-dir", default="outputs/harness")
    parser.add_argument("--text")
    parser.add_argument("--preflight", action="store_true")
    args = parser.parse_args()
    try:
        asyncio.run(run(args))
    except Exception as exc:
        print(json.dumps({"ok": False, "error_type": type(exc).__name__, "hint": "Check config/provider and diagnostics; credentials are never printed."}), file=sys.stderr)
        raise SystemExit(1)


if __name__ == "__main__":
    main()
