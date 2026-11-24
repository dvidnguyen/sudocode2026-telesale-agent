"""`harness-user`: manage staff accounts from the terminal (there is no sign-up screen).

    harness-user add --username an --email an@example.com --name "Nguyễn Văn An" [--role supervisor]
    harness-user list
    harness-user disable an | enable an
"""

from __future__ import annotations

import argparse
import asyncio
import getpass
import sys

from config.env import load_env_file
from core.backoffice.auth.db import init_auth_schema
from core.backoffice.auth.service import AuthError, AuthService
from core.memory.db import open_pool


async def run(args: argparse.Namespace) -> int:
    load_env_file()
    async with open_pool() as pool:
        await init_auth_schema(pool)
        auth = AuthService(pool)
        try:
            if args.command == "add":
                password = args.password or getpass.getpass("Password (8+ chars): ")
                user = await auth.create_user(
                    args.username, args.email, password, display_name=args.name, role=args.role, phone=args.phone,
                )
                print(f"created {user.username} ({user.role}) id={user.id}")
            elif args.command == "list":
                for u in await auth.list_users():
                    print(f"{u.username:<16} {u.email:<32} {u.role:<10} {u.status:<8} {u.display_name}")
            else:
                user = await auth.set_status(args.username, "disabled" if args.command == "disable" else "active")
                print(f"{user.username}: {user.status}")
        except AuthError as exc:
            print(f"error ({exc.code}): {exc.message}", file=sys.stderr)
            return 1
    return 0


def main() -> None:
    parser = argparse.ArgumentParser(prog="harness-user")
    sub = parser.add_subparsers(dest="command", required=True)
    add = sub.add_parser("add")
    add.add_argument("--username", required=True)
    add.add_argument("--email", required=True)
    add.add_argument("--name", default=None, help="Display name; defaults to the username")
    add.add_argument("--password", default=None, help="Prompted when omitted (preferred)")
    add.add_argument("--role", default="staff", choices=["staff", "supervisor"])
    add.add_argument("--phone", default=None)
    sub.add_parser("list")
    for name in ("disable", "enable"):
        sub.add_parser(name).add_argument("username")
    # psycopg async does not run on ProactorEventLoop (Windows default).
    with asyncio.Runner(loop_factory=asyncio.SelectorEventLoop if sys.platform == "win32" else None) as runner:
        sys.exit(runner.run(run(parser.parse_args())))


if __name__ == "__main__":
    main()
