"""Shared pytest fixtures for the FoodLoop AI backend.

APP_ENV is forced to "test" BEFORE any `app.*` module that reads settings is imported.
Real environment variables take priority over the repo-root .env file, so this
reliably switches the database engine to NullPool (safe across per-test event loops)
without touching or requiring changes to your .env.
"""

import os

os.environ["APP_ENV"] = "test"

from collections.abc import Callable  # noqa: E402

import pytest  # noqa: E402
import pytest_asyncio  # noqa: E402
from httpx import ASGITransport, AsyncClient  # noqa: E402

from app.core.config import Settings  # noqa: E402


@pytest.fixture(scope="session", autouse=True)
def _require_test_environment() -> None:
    """Fail loudly if the test environment was not applied."""
    from app.core.config import get_settings

    assert get_settings().app_env == "test", (
        "Tests must run with APP_ENV=test. Something imported app settings "
        "before tests/conftest.py ran."
    )


@pytest.fixture
def make_settings() -> Callable[..., Settings]:
    """Factory for isolated Settings objects.

    The .env file is ignored (`_env_file=None`). Pass keyword overrides by field name.
    No API key, network access or database is involved.
    """

    def _make(**overrides) -> Settings:
        overrides.setdefault("app_env", "test")
        return Settings(_env_file=None, **overrides)

    return _make


@pytest_asyncio.fixture
async def client():
    """HTTP client bound directly to a fresh FastAPI app (no server, no lifespan)."""
    from app.main import create_app

    app = create_app()
    transport = ASGITransport(app=app, raise_app_exceptions=False)
    async with AsyncClient(transport=transport, base_url="http://test") as http_client:
        yield http_client