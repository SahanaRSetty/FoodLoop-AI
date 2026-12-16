"""API tests for health, system info, error format and middleware.

Most tests here use mocks and need no Docker services. The three tests marked
`integration` run read-only checks (SELECT 1, SHOW server_version, a pg_extension
lookup, Redis PING/INFO) against the Docker services from `docker compose up -d`.
They write nothing.
"""

from types import SimpleNamespace

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient

from app import __version__
from app.core.config import get_settings
from app.core.errors import NotFoundError
from app.schemas.health import ComponentHealth
from app.services import health as health_service


# ===========================================================================
# Liveness
# ===========================================================================
async def test_liveness_returns_ok(client):
    response = await client.get("/api/v1/health")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["app"]


async def test_liveness_reports_package_version(client):
    response = await client.get("/api/v1/health")
    assert response.json()["version"] == __version__


# ===========================================================================
# System info
# ===========================================================================
async def test_system_info_exposes_mode_flags_without_secrets(client):
    response = await client.get("/api/v1/system/info")
    assert response.status_code == 200
    body = response.json()
    assert body["environment"] == "test"
    assert body["transport_mode"] in {"simulation", "live"}
    assert body["llm_mode"] in {"llm", "deterministic_only"}
    assert body["routing_provider"] in {"osrm", "haversine"}
    assert isinstance(body["allow_demo_data"], bool)
    lowered = response.text.lower()
    assert "secret" not in lowered
    assert "api_key" not in lowered
    assert "password" not in lowered


async def test_system_info_reports_deterministic_mode_without_api_key(
    client, monkeypatch, make_settings
):
    fake = make_settings(
        anthropic_api_key="",
        llm_enabled=True,
        transport_mode="simulation",
        allow_demo_data=True,
        routing_provider="haversine",
    )
    monkeypatch.setattr("app.api.routes.system.get_settings", lambda: fake)

    body = (await client.get("/api/v1/system/info")).json()
    assert body["llm_mode"] == "deterministic_only"
    assert body["transport_mode"] == "simulation"
    assert body["allow_demo_data"] is True
    assert body["routing_provider"] == "haversine"


async def test_system_info_reports_llm_mode_when_configured(client, monkeypatch, make_settings):
    # A dummy value only. No request is ever sent to Anthropic in these tests.
    fake = make_settings(
        anthropic_api_key="sk-ant-dummy-not-a-real-key", llm_enabled=True, transport_mode="live"
    )
    monkeypatch.setattr("app.api.routes.system.get_settings", lambda: fake)

    response = await client.get("/api/v1/system/info")
    body = response.json()
    assert body["llm_mode"] == "llm"
    assert body["transport_mode"] == "live"
    assert "sk-ant-dummy-not-a-real-key" not in response.text


# ===========================================================================
# Request IDs and CORS
# ===========================================================================
async def test_request_id_is_generated_when_absent(client):
    response = await client.get("/api/v1/health")
    assert len(response.headers["x-request-id"]) == 32


async def test_valid_client_request_id_is_echoed(client):
    response = await client.get("/api/v1/health", headers={"X-Request-ID": "test-request-1234"})
    assert response.headers["x-request-id"] == "test-request-1234"


async def test_invalid_client_request_id_is_replaced(client):
    response = await client.get("/api/v1/health", headers={"X-Request-ID": "bad id!"})
    assert response.headers["x-request-id"] != "bad id!"
    assert len(response.headers["x-request-id"]) == 32


async def test_cors_allows_configured_origin(client):
    origin = get_settings().cors_origins_list[0]
    response = await client.options(
        "/api/v1/health",
        headers={"Origin": origin, "Access-Control-Request-Method": "GET"},
    )
    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == origin


async def test_cors_does_not_allow_unknown_origin(client):
    response = await client.options(
        "/api/v1/health",
        headers={
            "Origin": "http://evil.example",
            "Access-Control-Request-Method": "GET",
        },
    )
    assert "access-control-allow-origin" not in response.headers


async def test_openapi_schema_is_available_outside_production(client):
    response = await client.get("/openapi.json")
    assert response.status_code == 200
    assert "/api/v1/health" in response.json()["paths"]


# ===========================================================================
# Standard error format
# ===========================================================================
async def test_unknown_route_uses_standard_error_format(client):
    response = await client.get("/api/v1/does-not-exist")
    assert response.status_code == 404
    error = response.json()["error"]
    assert error["code"] == "http_404"
    assert error["request_id"] == response.headers["x-request-id"]


async def test_wrong_method_uses_standard_error_format(client):
    response = await client.post("/api/v1/health")
    assert response.status_code == 405
    assert response.json()["error"]["code"] == "http_405"


@pytest_asyncio.fixture
async def error_client():
    """App with throwaway routes that raise errors. Real routes are untouched."""
    from app.main import create_app

    app = create_app()

    @app.get("/_test/not-found")
    async def _not_found():
        raise NotFoundError("Donation not found")

    @app.get("/_test/boom")
    async def _boom():
        raise RuntimeError("secret internal detail")

    @app.get("/_test/items/{item_id}")
    async def _item(item_id: int):
        return {"id": item_id}

    transport = ASGITransport(app=app, raise_app_exceptions=False)
    async with AsyncClient(transport=transport, base_url="http://test") as http_client:
        yield http_client


async def test_app_error_maps_to_status_and_code(error_client):
    response = await error_client.get("/_test/not-found")
    assert response.status_code == 404
    error = response.json()["error"]
    assert error["code"] == "not_found"
    assert error["message"] == "Donation not found"


async def test_validation_error_is_structured_and_does_not_echo_input(error_client):
    response = await error_client.get("/_test/items/zzz-not-an-int")
    assert response.status_code == 422
    error = response.json()["error"]
    assert error["code"] == "validation_error"
    assert error["details"][0]["loc"] == ["path", "item_id"]
    assert "zzz-not-an-int" not in response.text


async def test_unexpected_error_returns_generic_500_without_leaking_details(error_client):
    response = await error_client.get("/_test/boom")
    assert response.status_code == 500
    assert response.json()["error"]["code"] == "internal_error"
    assert "secret internal detail" not in response.text


# ===========================================================================
# Readiness: mocked dependencies (no Docker required)
# ===========================================================================
def _ok(name: str) -> ComponentHealth:
    return ComponentHealth(name=name, status="ok", latency_ms=1.0)


def _failed(name: str, error: str = "ConnectionError") -> ComponentHealth:
    return ComponentHealth(name=name, status="error", latency_ms=1.0, error=error)


async def test_readiness_is_200_when_all_components_ok(client, monkeypatch):
    async def fake_postgres():
        return _ok("postgres")

    async def fake_redis():
        return _ok("redis")

    monkeypatch.setattr(health_service, "check_postgres", fake_postgres)
    monkeypatch.setattr(health_service, "check_redis", fake_redis)

    response = await client.get("/api/v1/health/ready")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ready"
    assert {c["name"] for c in body["components"]} == {"postgres", "redis"}


async def test_readiness_is_503_when_redis_is_down(client, monkeypatch):
    async def fake_postgres():
        return _ok("postgres")

    async def fake_redis():
        return _failed("redis")

    monkeypatch.setattr(health_service, "check_postgres", fake_postgres)
    monkeypatch.setattr(health_service, "check_redis", fake_redis)

    response = await client.get("/api/v1/health/ready")
    assert response.status_code == 503
    body = response.json()
    assert body["status"] == "not_ready"
    components = {c["name"]: c for c in body["components"]}
    assert components["postgres"]["status"] == "ok"
    assert components["redis"]["status"] == "error"


async def test_readiness_is_503_when_postgres_is_down(client, monkeypatch):
    async def fake_postgres():
        return _failed("postgres", "OSError")

    async def fake_redis():
        return _ok("redis")

    monkeypatch.setattr(health_service, "check_postgres", fake_postgres)
    monkeypatch.setattr(health_service, "check_redis", fake_redis)

    response = await client.get("/api/v1/health/ready")
    assert response.status_code == 503
    assert response.json()["status"] == "not_ready"


# ===========================================================================
# check_postgres / check_redis: mocked connections (no Docker required)
# ===========================================================================
class _FakeResult:
    def __init__(self, value):
        self._value = value

    def scalar_one(self):
        return self._value

    def scalar_one_or_none(self):
        return self._value


class _FakeConnection:
    """Stands in for both the engine.connect() context manager and the connection."""

    def __init__(self, pgvector_version: str | None):
        self._pgvector_version = pgvector_version

    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc_info):
        return False

    async def execute(self, statement):
        sql = str(statement)
        if "server_version" in sql:
            return _FakeResult("16.0-test")
        if "pg_extension" in sql:
            return _FakeResult(self._pgvector_version)
        return _FakeResult(1)


class _FakeEngine:
    def __init__(self, connection: _FakeConnection):
        self._connection = connection

    def connect(self):
        return self._connection


class _BrokenEngine:
    def connect(self):
        raise RuntimeError("password=hunter2 host=10.0.0.5")


async def test_check_postgres_reports_server_and_pgvector_versions(monkeypatch):
    monkeypatch.setattr(health_service, "engine", _FakeEngine(_FakeConnection("0.8.0-test")))
    result = await health_service.check_postgres()
    assert result.status == "ok"
    assert result.detail == {"server_version": "16.0-test", "pgvector": "0.8.0-test"}


async def test_check_postgres_fails_when_pgvector_extension_is_missing(monkeypatch):
    monkeypatch.setattr(health_service, "engine", _FakeEngine(_FakeConnection(None)))
    result = await health_service.check_postgres()
    assert result.status == "error"
    assert result.error == "pgvector_extension_missing"


async def test_check_postgres_failure_does_not_leak_connection_details(client, monkeypatch):
    monkeypatch.setattr(health_service, "engine", _BrokenEngine())

    result = await health_service.check_postgres()
    assert result.status == "error"
    assert result.error == "RuntimeError"
    assert "hunter2" not in result.model_dump_json()

    async def fake_redis():
        return _ok("redis")

    monkeypatch.setattr(health_service, "check_redis", fake_redis)
    response = await client.get("/api/v1/health/ready")
    assert response.status_code == 503
    assert "hunter2" not in response.text
    assert "10.0.0.5" not in response.text


class _FakeRedis:
    def __init__(self, *, fail: bool = False):
        self._fail = fail
        self.closed = False

    async def ping(self):
        if self._fail:
            raise ConnectionError("connection refused")
        return True

    async def info(self, section: str):
        return {"redis_version": "7.test"}

    async def aclose(self):
        self.closed = True


async def test_check_redis_reports_version_and_closes_client(monkeypatch):
    fake = _FakeRedis()
    monkeypatch.setattr(health_service, "create_redis_client", lambda: fake)
    result = await health_service.check_redis()
    assert result.status == "ok"
    assert result.detail == {"redis_version": "7.test"}
    assert fake.closed is True


async def test_check_redis_failure_reports_error_class_and_closes_client(monkeypatch):
    fake = _FakeRedis(fail=True)
    monkeypatch.setattr(health_service, "create_redis_client", lambda: fake)
    result = await health_service.check_redis()
    assert result.status == "error"
    assert result.error == "ConnectionError"
    assert fake.closed is True


# ===========================================================================
# Live checks: need `docker compose up -d`. Read-only, no writes.
# ===========================================================================
@pytest.mark.integration
async def test_readiness_reports_postgres_and_redis_ok(client):
    response = await client.get("/api/v1/health/ready")
    body = response.json()
    assert response.status_code == 200, body
    assert body["status"] == "ready"
    components = {item["name"]: item for item in body["components"]}
    assert components["postgres"]["status"] == "ok"
    assert components["postgres"]["detail"]["pgvector"]
    assert components["redis"]["status"] == "ok"
    assert components["redis"]["detail"]["redis_version"]


@pytest.mark.integration
async def test_check_postgres_against_real_database():
    result = await health_service.check_postgres()
    assert result.status == "ok", result
    assert result.detail["pgvector"]


@pytest.mark.integration
async def test_engine_uses_the_configured_postgres_port():
    from app.database.session import engine

    settings = get_settings()
    assert engine.url.port == settings.postgres_port
    assert engine.url.host == settings.postgres_host