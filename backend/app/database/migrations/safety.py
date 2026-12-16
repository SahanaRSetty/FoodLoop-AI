"""Database safety guard for Phase 2b Alembic migrations."""

from __future__ import annotations

from sqlalchemy.engine import URL

ALLOWED_PHASE_2B_DB = "foodloop_test"


def ensure_safe_migration_url(url: URL) -> URL:
    """Abort if the target database is not `foodloop_test`."""
    if url.database != ALLOWED_PHASE_2B_DB:
        raise RuntimeError(
            f"SAFETY ABORT: Phase 2b migrations may ONLY target '{ALLOWED_PHASE_2B_DB}', "
            f"but configured database is '{url.database}'. Set POSTGRES_DB=foodloop_test."
        )
    return url
