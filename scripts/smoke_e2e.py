"""End-to-end smoke test through the web UI's own path (browser → Next.js /api/gw/* → harness-api → CallAgent).

Opens a call, streams two customer turns, ends the call and reads the trace. Costs a few LLM calls.

    .venv/bin/python scripts/smoke_e2e.py                         # UI at http://localhost:3000, gate off
    .venv/bin/python scripts/smoke_e2e.py --login an               # gate on: asks the password (not echoed)
    .venv/bin/python scripts/smoke_e2e.py --phone 0900000123       # a phone not in the CRM: new-customer path

Default customer: C045 (Lâm, BTC crm_seed). Each run writes one episode to C045's long-term memory, so from the
second run the call opens with a Call Brief. A new customer gets nothing written (by design: no memory poisoning).
Exit code 1 on the first failed step.
"""

from __future__ import annotations

import argparse
import getpass
import json
import sys
import time

import httpx

TURNS = ("alo em ơi, chị đang tìm máy lọc không khí cho phòng ngủ 20m2, tầm 4 triệu", "ok cảm ơn em, để chị suy nghĩ thêm nhé")


def fail(step: str, detail: str) -> None:
    print(f"✗ {step}: {detail}")
    sys.exit(1)


def check(r: httpx.Response, step: str) -> dict:
    if r.status_code >= 400:
        fail(step, f"HTTP {r.status_code} {r.text[:300]}")
    return r.json()


def stream_turn(client: httpx.Client, session_id: str, text: str) -> tuple[str, dict]:
    """POST /calls/{id}/turns and read the SSE until `done` → (reply text, trace row)."""
    chunks: list[str] = []
    with client.stream("POST", f"/api/gw/calls/{session_id}/turns", json={"text": text}, timeout=120) as r:
        if r.status_code >= 400:
            fail("turn", f"HTTP {r.status_code} {r.read().decode()[:300]}")
        for line in r.iter_lines():
            if not line.startswith("data:"):
                continue
            event = json.loads(line[5:].strip())
            if "error" in event:
                fail("turn", str(event["error"]))
            if "chunk" in event:
                chunks.append(event["chunk"])
            if event.get("done"):
                return "".join(chunks), event.get("turn") or {}
    fail("turn", "stream closed without a done event")
    raise AssertionError  # unreachable


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--ui", default="http://localhost:3000", help="UI base URL (default %(default)s)")
    parser.add_argument("--phone", default="0932568855", help="customer phone (default: C045 of the BTC CRM)")
    parser.add_argument("--login", help="username or email when AUTH_REQUIRED=true; the password is prompted")
    args = parser.parse_args()

    with httpx.Client(base_url=args.ui, timeout=30, follow_redirects=False) as client:
        try:
            health = client.get("/api/gw/health")
        except httpx.ConnectError:
            fail("ui", f"không kết nối được {args.ui} (UI chưa chạy?)")
        if health.status_code != 200:
            fail("gateway", f"/api/gw/health → HTTP {health.status_code} (harness-api chưa chạy hoặc API_URL sai)")
        print(f"✓ UI {args.ui} → gateway OK")

        if args.login:
            r = client.post("/api/auth/login", json={"login": args.login, "password": getpass.getpass("Mật khẩu: ")})
            check(r, "login")
            # `next start` marks the cookies Secure; httpx would not send them back over http://localhost.
            client.cookies.clear()
            client.headers["Cookie"] = "; ".join(f"{c.name}={c.value}" for c in r.cookies.jar)
            print(f"✓ đăng nhập {args.login}")

        started = time.perf_counter()
        call = check(client.post("/api/gw/calls", json={"identity": {"phone": args.phone}}), "start_call")
        sid = call["session_id"]
        status = (call.get("customer") or {}).get("status", "?")
        print(f"✓ start_call {sid} khách={status} brief={'có' if call.get('brief') else 'không'} "
              f"({(time.perf_counter() - started) * 1000:.0f} ms)")

        for text in TURNS:
            reply, row = stream_turn(client, sid, text)
            if not reply.strip():
                fail("turn", "agent trả lời rỗng")
            tools = [t.get("name") for t in row.get("tool_calls") or []]
            print(f"✓ lượt: TTFT {row.get('ttft_ms')} ms, tổng {row.get('total_ms')} ms, tool {tools or '-'}, "
                  f"route {row.get('route')}\n    agent: {reply[:160]}")

        end = check(client.post(f"/api/gw/calls/{sid}/end", timeout=120), "end_call")
        print(f"✓ end_call outcome={end.get('outcome')} writes={len(end.get('writes') or [])} summary_ok={end.get('summary_ok')}")
        if status == "known" and not end.get("summary_ok"):
            fail("end_call", "summary_ok=false: ghi memory cuối cuộc lỗi (kiểm key của HARNESS_PROVIDER, scripts/check_env.py)")
        if status != "known":
            print("    khách mới / chưa xác định: không ghi memory (đúng thiết kế)")

        trace = check(client.get(f"/api/gw/calls/{sid}/trace", timeout=60), "trace")
        print(f"✓ trace {len(trace.get('turns') or [])} lượt")
        print(f"\nOK. Mở {args.ui}/conversations?session={sid} để xem cuộc vừa chạy.")


if __name__ == "__main__":
    main()
