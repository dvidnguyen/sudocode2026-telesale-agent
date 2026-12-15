"""Pre-flight check before running the project (README sections 2 and 3).

Checks tools, `.env`, provider keys for the models the system will actually use, Postgres,
Qdrant + the RAG index, and accounts when the login gate is on. Never prints a secret value.

    .venv/bin/python scripts/check_env.py           # presence only, no network call to providers
    .venv/bin/python scripts/check_env.py --ping    # also call each provider once (a models listing, no tokens)

Exit code 1 when something required is missing.
"""

from __future__ import annotations

import argparse
import asyncio
import importlib.util
import json
import os
import shutil
import socket
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.chdir(ROOT)

from config.env import load_env_file  # noqa: E402

RAG_COLLECTION = "telesale_policy_sparse_colbert"  # core/knowledge/sparse_colbert/config.py
RAG_LIBS = ("FlagEmbedding", "fastembed", "pyvi", "qdrant_client")

failed = 0


def ok(msg: str) -> None:
    print(f"  ✓ {msg}")


def warn(msg: str) -> None:
    print(f"  ! {msg}")


def bad(msg: str, fix: str = "") -> None:
    global failed
    failed += 1
    print(f"  ✗ {msg}" + (f"\n      → {fix}" if fix else ""))


def read_env_file(path: Path) -> dict[str, str]:
    """KEY=VALUE pairs of a dotenv file, same parsing as config.env.load_env_file (first occurrence wins, no inline
    comments). Warns about the two traps of that parser, by name only."""
    out: dict[str, str] = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            k, v = line.split("=", 1)
            k, v = k.strip(), v.strip().strip('"').strip("'")
            if k in out:
                warn(f"{path.name}: {k} xuất hiện nhiều lần, dòng đầu tiên được dùng; xoá dòng thừa")
                continue
            if " #" in v or "\t#" in v:
                warn(f"{path.name}: giá trị của {k} có comment cùng dòng, comment sẽ bị đọc thành giá trị; chuyển comment lên dòng riêng")
            out[k] = v
    return out


def port_busy(port: int) -> bool:
    with socket.socket() as s:
        s.settimeout(0.3)
        return s.connect_ex(("127.0.0.1", port)) == 0


def tools() -> None:
    print("Công cụ")
    v = sys.version_info
    (ok if v >= (3, 11) else bad)(f"Python {v.major}.{v.minor} ({sys.executable})")
    if not shutil.which("docker"):
        bad("chưa cài Docker", "cài Docker Desktop")
    elif subprocess.run(["docker", "info"], capture_output=True).returncode != 0:
        bad("Docker daemon chưa chạy", "mở Docker Desktop")
    else:
        ok("Docker đang chạy")
    node = shutil.which("node")
    if not node:
        bad("chưa cài Node", "cài Node ≥ 20 (máy dev dùng 26)")
    else:
        major = int(subprocess.run([node, "--version"], capture_output=True, text=True).stdout.strip().lstrip("v").split(".")[0])
        (ok if major >= 20 else bad)(f"Node {major}")
    (ok if shutil.which("pnpm") else bad)("pnpm" if shutil.which("pnpm") else "chưa có pnpm")
    if (ROOT / "ui/node_modules").is_dir():
        ok("ui/node_modules đã cài")
    else:
        bad("ui/node_modules chưa có", "cd ui && pnpm install")


def env_files() -> dict[str, str]:
    print("File cấu hình")
    env_path = ROOT / ".env"
    if not env_path.exists():
        bad(".env chưa có", "cp .env.example .env rồi điền key")
        root = {}
    else:
        ok(".env")
        root = read_env_file(env_path)
    for name in ("ui/.env.local", "ui/.env"):
        if (ROOT / name).exists():
            warn(f"{name} không còn cần và sẽ ghi đè .env của UI; chuyển giá trị vào .env rồi xoá file này")
    load_env_file(env_path)  # same as the gateway: values already exported in the shell win

    if len(os.environ.get("AUTH_JWT_SECRET", "")) < 32:
        bad("AUTH_JWT_SECRET trong .env thiếu hoặc ngắn hơn 32 ký tự",
            'python -c "import secrets; print(secrets.token_hex(32))", dán vào .env')
    else:
        ok("AUTH_JWT_SECRET có")

    api = f"http://{os.environ.get('API_HOST', '127.0.0.1')}:{os.environ.get('API_PORT', '8000')}"
    ui_api = os.environ.get("API_URL", "http://localhost:8000").replace("localhost", "127.0.0.1")
    if ui_api.rstrip("/") != api:
        warn(f"API_URL ({ui_api}) khác địa chỉ gateway ({api}); UI sẽ không gọi được gateway")
    else:
        ok(f"UI gọi gateway ở {api}")
    ok(f"cổng đăng nhập AUTH_REQUIRED={os.environ.get('AUTH_REQUIRED', 'false').lower()}")
    if not os.environ.get("HARNESS_POSTGRES_URI"):
        bad("HARNESS_POSTGRES_URI trống", "lấy dòng mẫu trong .env.example")
    return root


def postgres() -> tuple[dict | None, dict | None]:
    """→ (saved runtime document or None, {users, supervisors} or None). None, None when Postgres is down."""
    print("Postgres")
    import psycopg

    uri = os.environ.get("HARNESS_POSTGRES_URI", "")
    if not uri:
        return None, None
    try:
        conn = psycopg.connect(uri, connect_timeout=3)
    except Exception as exc:
        bad(f"không kết nối được ({type(exc).__name__})", "docker compose up -d --wait")
        return None, None
    ok("kết nối được")
    runtime, users = None, None
    with conn:
        def table(name: str) -> bool:
            return conn.execute("SELECT to_regclass(%s)", (name,)).fetchone()[0] is not None

        if table("app_config"):
            row = conn.execute("SELECT value FROM app_config WHERE key='runtime'").fetchone()
            runtime = row[0] if row else None
        if table("users"):
            users = dict(zip(("users", "supervisors"), conn.execute(
                "SELECT count(*) FILTER (WHERE status='active'), count(*) FILTER (WHERE status='active' AND role='supervisor') FROM users"
            ).fetchone()))
    return runtime, users


def providers(saved_runtime: dict | None, root_env: dict[str, str], do_ping: bool) -> str:
    """Which providers the running system needs, and whether their keys are there. → RAG choice."""
    print("Model và key")
    from core.llm.providers import PROVIDERS, has_key, ping
    from core.llm.runtime import RuntimeConfig

    cfg = RuntimeConfig.from_dict(saved_runtime) if saved_runtime else RuntimeConfig.from_env()
    src = "trang Models (Postgres, ưu tiên hơn .env)" if saved_runtime else ".env (chưa lưu Runtime trên trang Models)"
    print(f"    cấu hình vai lấy từ {src}")
    for role, r in cfg.roles.items():
        print(f"    {role:<9} {r.label()}")
    judge_on = cfg.judge.verify != "off" or cfg.judge.approve != "off"
    print(f"    judge     typesafe/{cfg.judge.model} verify={cfg.judge.verify} approve={cfg.judge.approve}")

    need: dict[str, list[str]] = {}
    for role, r in cfg.roles.items():
        need.setdefault(r.provider, []).append(role)
    if judge_on:
        need.setdefault("typesafe", []).append("judge")

    for name, p in PROVIDERS.items():
        if p.key_env is None:
            continue
        roles = need.get(name)
        if name == "vllm":
            print(f"  · {p.label}: API key tùy chọn; kiểm tra kết nối bằng --ping")
        elif roles and not has_key(name):
            bad(f"{p.label}: thiếu {p.key_env}, đang cần cho {', '.join(roles)}", f"điền {p.key_env} vào .env rồi restart harness-api")
        elif roles:
            ok(f"{p.label}: có {p.key_env} (dùng cho {', '.join(roles)})")
        elif has_key(name):
            ok(f"{p.label}: có {p.key_env} (chưa vai nào dùng)")
        else:
            print(f"  · {p.label}: chưa có {p.key_env}, không vai nào cần")
        if do_ping and has_key(name):
            res = asyncio.run(ping(name))
            if res["ok"]:
                ok(f"{p.label}: ping {res['ms']} ms, {len(res['models'])} model")
            elif roles:
                bad(f"{p.label}: ping lỗi {res['error']}", "kiểm tra endpoint, kết nối và quyền truy cập")
            else:
                warn(f"{p.label}: ping lỗi {res['error']}")
    if not judge_on:
        print("  · Jev (judge) đang tắt: không cần TYPESAFE_API_KEY")
    print("  · ghi memory cuối cuộc: trích bằng vai extractor ở trên, server mcp-memory chỉ lưu (không gọi LLM)")
    return cfg.switches.rag


def eval_runtime() -> None:
    """Keys `run_eval.py` needs when HARNESS_RUNTIME is a file: it overrides the roles above for eval runs."""
    source = os.environ.get("HARNESS_RUNTIME", "").strip()
    if source.lower() in ("", "env", "db"):
        return
    print(f"Cấu hình đo (run_eval.py, HARNESS_RUNTIME={source})")
    from core.llm.providers import PROVIDERS, has_key
    from core.llm.runtime import RuntimeConfig

    path = ROOT / source
    if not path.is_file():
        bad(f"không thấy file {source}", "HARNESS_RUNTIME=config/runtime.json")
        return
    cfg = RuntimeConfig.from_dict(json.loads(path.read_text(encoding="utf-8")))
    need: dict[str, list[str]] = {}
    for role, r in cfg.roles.items():
        print(f"    {role:<9} {r.label()}")
        need.setdefault(r.provider, []).append(role)
    print(f"    judge     typesafe/{cfg.judge.model} verify={cfg.judge.verify} approve={cfg.judge.approve}")
    if cfg.judge.verify != "off" or cfg.judge.approve != "off":
        need.setdefault("typesafe", []).append("judge")
    for name, roles in need.items():
        if has_key(name):
            ok(f"{PROVIDERS[name].label}: có key (dùng cho {', '.join(roles)})")
        else:
            bad(f"{PROVIDERS[name].label}: thiếu {PROVIDERS[name].key_env}, cần cho {', '.join(roles)}",
                f"điền {PROVIDERS[name].key_env} vào .env")


def rag(choice: str) -> None:
    print("RAG chính sách")
    if choice == "none":
        warn("RAG tắt (HARNESS_RAG=none hoặc trang Models): agent trả lời không có tài liệu")
        return
    from config.providers import provider, validate
    validate()
    transport = provider("RAG_TRANSPORT")
    if transport == "http":
        import httpx
        try:
            httpx.get(os.environ["RAG_SERVICE_URL"].rstrip("/") + "/health", timeout=3).raise_for_status()
            ok("RAG HTTP")
        except httpx.HTTPError as exc:
            bad(f"RAG HTTP: {type(exc).__name__}")
        return
    if transport == "lambda":
        ok("RAG Lambda đã cấu hình, chưa gọi AWS")
        return
    missing = [m for m in RAG_LIBS if importlib.util.find_spec(m) is None]
    if missing:
        bad(f"thiếu thư viện RAG: {', '.join(missing)}", "uv pip install --python .venv/bin/python -e '.[dev,rag]'")
    else:
        ok("thư viện RAG đủ")
    import httpx

    if provider("VECTOR_STORE_PROVIDER") == "qdrant_local":
        from adapters.factory import vector_store
        try:
            client, _ = vector_store().current()
            ok(f"Snapshot: {client.count(RAG_COLLECTION, exact=True).count} chunk")
        except Exception as exc:
            bad(f"Snapshot: {type(exc).__name__}")
        return
    url = os.environ.get("QDRANT_URL", "http://localhost:6333").rstrip("/")
    try:
        r = httpx.get(f"{url}/collections/{RAG_COLLECTION}", timeout=3)
    except Exception as exc:
        bad(f"không gọi được Qdrant ở {url} ({type(exc).__name__})", "docker compose up -d --wait")
        return
    if r.status_code == 404:
        bad(f"Qdrant chưa có collection {RAG_COLLECTION}", "bash scripts/init_data.sh")
        return
    c = httpx.post(f"{url}/collections/{RAG_COLLECTION}/points/count", json={"exact": True}, timeout=3)
    points = (c.json().get("result") or {}).get("count") or 0  # collection info only gives an estimate
    (ok if points else bad)(f"collection {RAG_COLLECTION}: {points} chunk")
    if not (Path.home() / ".cache/huggingface/hub/models--BAAI--bge-m3").is_dir():
        warn("chưa thấy model BAAI/bge-m3 trong cache Hugging Face: lần chạy đầu sẽ tải ~2 GB")


def accounts(users: dict | None, gate: bool) -> None:
    print("Tài khoản nhân sự")
    if users is None:
        print("  · bảng users chưa có (harness-api tạo khi chạy lần đầu)")
        if gate:
            bad("AUTH_REQUIRED=true nhưng chưa có tài khoản", "harness-user add --username … --email … --role supervisor")
        return
    msg = f"{users['users']} tài khoản đang hoạt động, {users['supervisors']} supervisor"
    if gate and not users["users"]:
        bad(msg, "harness-user add --username … --email … --role supervisor")
    elif gate and not users["supervisors"]:
        warn(msg + "; trang Models / Tri thức cần supervisor để sửa")
    else:
        ok(msg)


def google() -> None:
    """MCP ngoài (điểm thưởng): Google Calendar / Google Sheets. Optional; only says what is set, never the values."""
    print("Google Calendar / Google Sheets (MCP ngoài, tuỳ chọn)")
    groups = (("Google Calendar", "npx", ("GOOGLE_SERVICE_ACCOUNT_KEY", "GOOGLE_CALENDAR_ID")),
              ("Google Sheets", "uvx", ("SERVICE_ACCOUNT_PATH", "GOOGLE_PRICE_SHEET_ID")))
    for label, command, keys in groups:
        missing = [k for k in keys if not os.environ.get(k)]
        key_file = os.environ.get(keys[0])
        if len(missing) == len(keys):
            print(f"  · {label}: chưa cấu hình (bỏ qua được)")
        elif missing:
            warn(f"{label}: thiếu {', '.join(missing)}")
        elif not Path(key_file).expanduser().is_file():
            warn(f"{label}: {keys[0]} trỏ tới file không tồn tại")
        elif not shutil.which(command):
            warn(f"{label}: chưa có lệnh {command}")
        else:
            ok(f"{label}: đủ biến, file key có")
    sync = os.environ.get("GOOGLE_CALENDAR_SYNC", "off")
    print(f"    GOOGLE_CALENDAR_SYNC={sync} (on = lịch gọi lại lên lịch team) · "
          f"CALLBACK_SLOT_CHECK={os.environ.get('CALLBACK_SLOT_CHECK', 'on')}")


def ports() -> None:
    print("Cổng")
    api_port = int(os.environ.get("API_PORT", "8000"))
    for port, what in ((api_port, "harness-api"), (3000, "UI")):
        print(f"  · {port} ({what}): {'đang có tiến trình nghe' if port_busy(port) else 'trống'}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--ping", action="store_true", help="call each provider with a key once (models listing)")
    args = parser.parse_args()
    tools()
    root = env_files()
    saved, users = postgres()
    choice = providers(saved, root, args.ping)
    eval_runtime()
    rag(choice)
    accounts(users, os.environ.get("AUTH_REQUIRED", "false").lower() == "true")
    google()
    ports()
    print()
    if failed:
        print(f"{failed} mục cần sửa trước khi chạy.")
        sys.exit(1)
    print("Đủ điều kiện chạy (README mục 3).")


if __name__ == "__main__":
    main()
