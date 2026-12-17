r"""Safe CLI script for one-time local-demo `platform_admin` bootstrap.

Usage (PowerShell, targeting foodloop_test):
  $env:POSTGRES_DB = "foodloop_test"
  $env:ADMIN_BOOTSTRAP_EMAIL = "platform-admin@example.org"
  $env:ADMIN_BOOTSTRAP_NAME = "Demo Platform Admin"
  .\.venv\Scripts\python.exe -m scripts.bootstrap_platform_admin
"""

from __future__ import annotations

import argparse
import asyncio
import getpass
import os
import sys

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine
from sqlalchemy.pool import NullPool

from app.core.config import get_settings
from app.services.admin_bootstrap import bootstrap_platform_admin


async def _run(args: argparse.Namespace) -> int:
    settings = get_settings()
    email = (args.email or os.environ.get("ADMIN_BOOTSTRAP_EMAIL", "")).strip()
    full_name = (args.full_name or os.environ.get("ADMIN_BOOTSTRAP_NAME", "")).strip() or None
    password = os.environ.get("ADMIN_BOOTSTRAP_PASSWORD")

    if not email:
        print("Error: --email or ADMIN_BOOTSTRAP_EMAIL is required.", file=sys.stderr)
        return 1

    engine = create_async_engine(settings.database_url, poolclass=NullPool)
    try:
        async with engine.connect() as conn:
            db_name = (await conn.execute(text("SELECT current_database()"))).scalar_one()
        print(f"Target database: {db_name}")

        async with AsyncSession(engine, expire_on_commit=False) as session:
            # Prompt only if creating a new user and no env var password was supplied
            if password is None and args.prompt_password:
                password = getpass.getpass("Enter initial platform_admin password (min 12 chars): ")
            user = await bootstrap_platform_admin(
                session,
                email=email,
                full_name=full_name,
                password=password,
                is_demo=not args.non_demo,
            )
            print(f"Bootstrapped platform_admin: id={user.id} email={user.email} is_demo={user.is_demo}")
            return 0
    except Exception as exc:
        print(f"Bootstrap failed: {exc}", file=sys.stderr)
        return 1
    finally:
        await engine.dispose()


def main() -> None:
    parser = argparse.ArgumentParser(description="One-time FoodLoop AI platform_admin bootstrap")
    parser.add_argument("--email", help="Email address for the initial platform_admin")
    parser.add_argument("--full-name", help="Full name if creating a new account")
    parser.add_argument(
        "--prompt-password",
        action="store_true",
        help="Prompt interactively for password if ADMIN_BOOTSTRAP_PASSWORD is not set",
    )
    parser.add_argument(
        "--non-demo",
        action="store_true",
        help="Mark account as non-demo (default is demo=true)",
    )
    args = parser.parse_args()
    raise SystemExit(asyncio.run(_run(args)))


if __name__ == "__main__":
    main()
