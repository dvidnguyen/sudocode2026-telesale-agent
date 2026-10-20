from __future__ import annotations

import argparse
import json
import os
import sys

from telesale_sim.config.env import load_env_file
from telesale_sim.config.llm_config import ProviderName, get_provider_config, get_role_provider_sequence
from telesale_sim.llm.registry import create_llm_client
from telesale_sim.llm.types import GenerateTextRequest, LLMMessage
from telesale_sim.simulator.context_loader import journey_path, read_customer_journey, resolve_source_root
from telesale_sim.simulator.source_facts import load_mock_tools

PING_MESSAGES = [
    LLMMessage("system", "Bạn là health check. Trả về DUY NHẤT JSON, không markdown."),
    LLMMessage("user", 'Trả về đúng: {"ok": true}'),
]


def main() -> None:
    load_env_file()
    parser = argparse.ArgumentParser(description="Kiểm tra env, data và provider trước khi sinh hội thoại.")
    parser.add_argument("--ping", action="store_true", help="Gọi thử mỗi provider một request nhỏ (tốn token).")
    args = parser.parse_args()

    ok = _check_data()
    providers = _check_providers()
    ok = ok and all(providers.values())
    if args.ping and all(providers.values()):
        ok = all([_ping(provider) for provider in providers]) and ok

    print("PREFLIGHT OK" if ok else "PREFLIGHT FAILED")
    sys.exit(0 if ok else 1)


def _check_data() -> bool:
    source_root = resolve_source_root()
    path = journey_path(source_root)
    try:
        sessions = read_customer_journey(source_root)
        load_mock_tools(source_root)
    except Exception as exc:  # noqa: BLE001 — preflight chỉ báo lỗi, không dừng giữa chừng.
        print(f"[FAIL] data: {exc!r}")
        return False
    journeys = {row["journey_id"] for row in sessions}
    print(f"[OK]   data: {path} ({len(sessions)} sessions, {len(journeys)} journeys), mock_tools OK")
    return True


def _check_providers() -> dict[ProviderName, bool]:
    """Chỉ báo key có/không, không bao giờ in giá trị key."""
    sequences = {role: get_role_provider_sequence(role) for role in ("customer", "agent")}
    for role, sequence in sequences.items():
        print(f"[INFO] {role} sequence: {','.join(sequence)}")

    result: dict[ProviderName, bool] = {}
    for provider in dict.fromkeys(sequences["customer"] + sequences["agent"]):
        config = get_provider_config(provider)
        has_key = bool(os.environ.get(config.api_key_env, "").strip())
        result[provider] = has_key
        status = "[OK]  " if has_key else "[FAIL]"
        detail = "key set" if has_key else f"thiếu {config.api_key_env} trong .env"
        print(
            f"{status} {provider}: {detail}, model={config.model}, "
            f"temperature={config.temperature}, max_output_tokens={config.max_output_tokens}"
        )
    return result


def _ping(provider: ProviderName) -> bool:
    try:
        client = create_llm_client(provider)
        reply = client.generate_text(GenerateTextRequest(role="agent", messages=PING_MESSAGES)).text
        json.loads(reply.strip().removeprefix("```json").removesuffix("```").strip())
    except json.JSONDecodeError:
        print(f"[WARN] {provider}: gọi được nhưng reply không phải JSON: {reply[:200]!r}")
        return True
    except Exception as exc:  # noqa: BLE001
        print(f"[FAIL] {provider}: {_explain(exc)}")
        return False
    print(f"[OK]   {provider}: ping OK ({client.model})")
    return True


def _explain(exc: Exception) -> str:
    status = getattr(exc, "status_code", None)
    message = str(exc)[:300]
    if status == 401:
        return f"401 key sai hoặc hết hạn. {message}"
    if status == 402:
        return f"402 tài khoản hết credit. {message}"
    # Check temperature trước: lỗi này cũng chứa chữ "model ... not".
    if "temperature" in message.lower():
        return f"model không nhận temperature, để trống *_TEMPERATURE= trong .env. {message}"
    if status == 404 or ("model" in message.lower() and "not" in message.lower()):
        return f"model không tồn tại hoặc account không có quyền, sửa *_MODEL trong .env. {message}"
    if status == 429:
        return f"429 rate limit/quota. {message}"
    return f"{type(exc).__name__}: {message}"


if __name__ == "__main__":
    main()
