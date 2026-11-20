"""Pre-flight check before running the project (README, "Cài đặt và chạy").

Checks tools, `.env` / `ui/.env.local`, provider keys for the models the system will actually use, Postgres,
Qdrant + the RAG index, and accounts when the login gate is on. Never prints a secret value.

    .venv/bin/python scripts/check_env.py           # presence only, no network call to providers
    .venv/bin/python scripts/check_env.py --ping    # also call each provider once (a models listing, no tokens)

Exit code 1 when something required is missing.
"""

from __future__ import annotations

import argparse
import asyncio
import hmac
import importlib.util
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

RAG_COLLECTION = "telesale_policy_sparse_colbert"  # core/rag_sparse_colbert/config.py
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


def env_files() -> tuple[dict[str, str], dict[str, str]]:
    print("File cấu hình")
    env_path, ui_path = ROOT / ".env", ROOT / "ui/.env.local"
    if not env_path.exists():
        bad(".env chưa có", "cp .env.example .env rồi điền key")
        root = {}
    else:
        ok(".env")
        root = read_env_file(env_path)
    if not ui_path.exists():
        bad("ui/.env.local chưa có", "cp ui/.env.example ui/.env.local")
        ui = {}
    else:
        ok("ui/.env.local")
        ui = read_env_file(ui_path)
    load_env_file(env_path)  # same as the gateway: values already exported in the shell win

    secret = os.environ.get("AUTH_JWT_SECRET", "")
    if len(secret) < 32:
        bad("AUTH_JWT_SECRET trong .env thiếu hoặc ngắn hơn 32 ký tự", "openssl rand -hex 32, dán vào cả .env và ui/.env.local")
    elif not hmac.compare_digest(secret, ui.get("AUTH_JWT_SECRET", "")):
        bad("AUTH_JWT_SECRET của ui/.env.local khác .env", "chép đúng giá trị của .env sang ui/.env.local")
    else:
        ok("AUTH_JWT_SECRET có, giống nhau ở .env và ui/.env.local")

    api = f"http://{os.environ.get('API_HOST', '127.0.0.1')}:{os.environ.get('API_PORT', '8000')}"
    ui_api = ui.get("API_URL", "http://localhost:8000").replace("localhost", "127.0.0.1")
    if ui_api.rstrip("/") != api:
        warn(f"ui API_URL ({ui_api}) khác địa chỉ gateway ({api}); UI sẽ không gọi được gateway")
    else:
        ok(f"UI gọi gateway ở {api}")
    gate_api = os.environ.get("AUTH_REQUIRED", "false").lower() == "true"
    gate_ui = ui.get("AUTH_REQUIRED", "false").lower() == "true"
    if gate_api != gate_ui:
        warn(f"AUTH_REQUIRED lệch: gateway={gate_api}, UI={gate_ui}; nên đặt giống nhau ở .env và ui/.env.local")
    else:
        ok(f"cổng đăng nhập AUTH_REQUIRED={'true' if gate_ui else 'false'} ở cả hai bên")
    if not os.environ.get("HARNESS_POSTGRES_URI"):
        bad("HARNESS_POSTGRES_URI trống", "lấy dòng mẫu trong .env.example")
    return root, ui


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
    from core.llm_registry.providers import PROVIDERS, has_key, ping
    from core.llm_registry.runtime import RuntimeConfig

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
        if roles and not has_key(name):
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
                bad(f"{p.label}: ping lỗi {res['error']}", "key sai / hết hạn / hết tiền: thay key trong .env")
            else:
                warn(f"{p.label}: ping lỗi {res['error']}")
    if not judge_on:
        print("  · Jev (judge) đang tắt: không cần TYPESAFE_API_KEY")
    consolidation(root_env)
    return cfg.switches.rag


def consolidation(root_env: dict[str, str]) -> None:
    """end_call writes memory inside the mcp-memory subprocess with `build_model()`: `HARNESS_PROVIDER` of `.env`, not
    the extractor role of the Models page. Its env is filtered (core/mcp/servers.py PASS_ENV: DEEPSEEK_* only), so
    for these values the subprocess reads the `.env` file itself; a key exported only in the shell does not reach it."""
    from core.llm_registry.providers import PROVIDERS

    provider = root_env.get("HARNESS_PROVIDER", "deepseek").strip().lower() or "deepseek"
    if provider not in PROVIDERS or PROVIDERS[provider].kind != "chat":
        bad(f"HARNESS_PROVIDER={provider!r} trong .env không hợp lệ", "đặt openai hoặc deepseek")
        return
    key_env = PROVIDERS[provider].key_env or ""
    has = bool(root_env.get(key_env, "").strip()) or (provider == "deepseek" and bool(os.environ.get(key_env, "").strip()))
    if has:
        ok(f"ghi memory cuối cuộc (mcp-memory): {provider}, có {key_env} trong .env")
    else:
        bad(f"ghi memory cuối cuộc (mcp-memory) dùng {provider} theo HARNESS_PROVIDER của .env nhưng .env thiếu {key_env}",
            f"điền {key_env} vào .env (không chỉ export trong shell), hoặc đổi HARNESS_PROVIDER")


def rag(choice: str) -> None:
    print("RAG chính sách")
    if choice == "none":
        warn("RAG tắt (HARNESS_RAG=none hoặc trang Models): agent trả lời không có tài liệu")
        return
    missing = [m for m in RAG_LIBS if importlib.util.find_spec(m) is None]
    if missing:
        bad(f"thiếu thư viện RAG: {', '.join(missing)}", "cài thư viện RAG (README, Cài thư viện)")
    else:
        ok("thư viện RAG đủ")
    import httpx

    url = os.environ.get("QDRANT_URL", "http://localhost:6333").rstrip("/")
    try:
        r = httpx.get(f"{url}/collections/{RAG_COLLECTION}", timeout=3)
    except Exception as exc:
        bad(f"không gọi được Qdrant ở {url} ({type(exc).__name__})", "docker compose up -d --wait")
        return
    if r.status_code == 404:
        bad(f"Qdrant chưa có collection {RAG_COLLECTION}", "chạy indexer (README, Khởi tạo dữ liệu)")
        return
    points = (r.json().get("result") or {}).get("points_count") or 0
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
    root, ui = env_files()
    saved, users = postgres()
    choice = providers(saved, root, args.ping)
    rag(choice)
    accounts(users, ui.get("AUTH_REQUIRED", "false").lower() == "true")
    google()
    ports()
    print()
    if failed:
        print(f"{failed} mục cần sửa trước khi chạy.")
        sys.exit(1)
    print("Đủ điều kiện chạy (README, Chạy core / Chạy web UI).")


if __name__ == "__main__":
    main()
