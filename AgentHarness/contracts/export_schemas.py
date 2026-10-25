"""Generate draft internal contracts only; never rewrites BTC AgentHarness.contracts."""

import json
from pathlib import Path

from AgentHarness.contracts.models import (
    ChatRequest,
    ChatResponse,
    GuardrailVerdict,
)
from AgentHarness.memory.models import (
    MemoryEndResult,
    MemoryRead,
    MemoryResult,
    MemoryWrite,
    MemoryWriteResult,
)
from AgentHarness.rag.models import RetrieveRequest, RetrieveResult


def main():
    root = Path(__file__).parent / "schemas"
    for name, model in {
        "call_event": ChatRequest,
        "chat_response": ChatResponse,
        "guardrail_verdict": GuardrailVerdict,
        "memory_read": MemoryRead,
        "memory_write": MemoryWrite,
        "memory_result": MemoryResult,
        "memory_write_result": MemoryWriteResult,
        "memory_end_result": MemoryEndResult,
        "retrieve_request": RetrieveRequest,
        "retrieve_result": RetrieveResult,
    }.items():
        schema = model.model_json_schema()
        schema["$schema"] = "https://json-schema.org/draft/2020-12/schema"
        schema["$comment"] = (
            "Internal v0.1 draft for team review; does not replace a BTC schema."
        )
        (root / (name + ".schema.json")).write_text(
            json.dumps(schema, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )


if __name__ == "__main__":
    main()
