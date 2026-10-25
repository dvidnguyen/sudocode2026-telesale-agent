from datetime import datetime, timezone

from langchain_core.messages import AIMessage, HumanMessage


def now():
    return datetime.now(timezone.utc).isoformat()


def text_content(content):
    if isinstance(content, str):
        return content
    return "".join(part.get("text", "") for part in content if isinstance(part, dict))


def conversation(messages):
    """Export approved user/assistant history for memory, excluding tool traffic."""
    return [
        {
            "role": "user" if isinstance(msg, HumanMessage) else "assistant",
            "content": text_content(msg.content),
        }
        for msg in messages
        if isinstance(msg, (HumanMessage, AIMessage))
        and not getattr(msg, "tool_calls", [])
    ]
