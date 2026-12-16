"""Alembic migration environment for FoodLoop AI (asyncpg + Phase 2b safety guard)."""

from __future__ import annotations

import asyncio
from logging.config import fileConfig

from alembic import context
from sqlalchemy import pool
from sqlalchemy.engine import Connection
from sqlalchemy.ext.asyncio import async_engine_from_config

import app.database.models  # noqa: F401 — registers all 41 models in Base.metadata
from app.core.config import get_settings
from app.database.base import Base
from app.database.migrations.safety import ALLOWED_PHASE_2B_DB, ensure_safe_migration_url

config = context.config

if config.config_file_name is not None:
    fileConfig(config.config_file_name)

target_metadata = Base.metadata


def _get_safe_database_url() -> str:
    """Return the async database URL, aborting if target database is not foodloop_test."""
    url = ensure_safe_migration_url(get_settings().database_url)
    return url.render_as_string(hide_password=False)


def run_migrations_offline() -> None:
    """Run migrations in 'offline' mode (generates SQL without connecting)."""
    url = _get_safe_database_url()
    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        compare_type=True,
    )
    with context.begin_transaction():
        context.run_migrations()


def do_run_migrations(connection: Connection) -> None:
    """Run migrations synchronously over an asyncpg-backed connection."""
    db_name = connection.engine.url.database
    if db_name != ALLOWED_PHASE_2B_DB:
        raise RuntimeError(
            f"SAFETY ABORT: Connected database is '{db_name}', expected '{ALLOWED_PHASE_2B_DB}'."
        )
    context.configure(
        connection=connection,
        target_metadata=target_metadata,
        compare_type=True,
    )
    with context.begin_transaction():
        context.run_migrations()


async def run_async_migrations() -> None:
    """Create async engine and execute migrations."""
    url = _get_safe_database_url()
    section = config.get_section(config.config_ini_section, {})
    section["sqlalchemy.url"] = url

    connectable = async_engine_from_config(
        section,
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )

    async with connectable.connect() as connection:
        await connection.run_sync(do_run_migrations)

    await connectable.dispose()


def run_migrations_online() -> None:
    """Run migrations in 'online' mode."""
    asyncio.run(run_async_migrations())


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
