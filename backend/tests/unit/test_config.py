"""Unit tests for app.core.config. No database, Redis, network or .env file required."""

import pytest
from pydantic import ValidationError

from app.core.config import PLACEHOLDER_SECRET, Settings, get_settings


# ---------------------------------------------------------------------------
# Database URL (the PostgreSQL host port must come from configuration)
# ---------------------------------------------------------------------------
def test_database_url_uses_configured_host_and_port(make_settings):
    settings = make_settings(
        postgres_user="u",
        postgres_password="p@ss:word",
        postgres_db="d",
        postgres_host="localhost",
        postgres_port=5433,
    )
    url = settings.database_url
    assert url.drivername == "postgresql+asyncpg"
    assert url.host == "localhost"
    assert url.port == 5433
    assert url.database == "d"
    assert url.username == "u"
    assert url.password == "p@ss:word"  # special characters survive intact
    assert "@localhost:5433/d" in url.render_as_string(hide_password=False)


def test_database_url_hides_password_when_rendered_for_logs(make_settings):
    settings = make_settings(postgres_password="topsecret")
    assert "topsecret" not in settings.database_url.render_as_string(hide_password=True)


def test_postgres_port_is_read_from_environment_variable(monkeypatch):
    monkeypatch.setenv("POSTGRES_PORT", "5433")
    assert Settings(_env_file=None).postgres_port == 5433


def test_environment_variable_overrides_env_file(monkeypatch, tmp_path):
    env_file = tmp_path / ".env"
    env_file.write_text("POSTGRES_PORT=5432\n", encoding="utf-8")
    monkeypatch.setenv("POSTGRES_PORT", "5433")
    assert Settings(_env_file=env_file).postgres_port == 5433


def test_values_are_loaded_from_an_env_file(monkeypatch, tmp_path):
    monkeypatch.delenv("POSTGRES_PORT", raising=False)
    env_file = tmp_path / ".env"
    env_file.write_text("POSTGRES_PORT=5434\n", encoding="utf-8")
    assert Settings(_env_file=env_file).postgres_port == 5434


@pytest.mark.parametrize("bad_port", [0, 70000])
def test_invalid_postgres_port_is_rejected(make_settings, bad_port):
    with pytest.raises(ValidationError):
        make_settings(postgres_port=bad_port)


def test_redis_url_is_built_from_host_and_port(make_settings):
    settings = make_settings(redis_host="cache.local", redis_port=6380)
    assert settings.redis_url == "redis://cache.local:6380/0"


# ---------------------------------------------------------------------------
# Secrets
# ---------------------------------------------------------------------------
def test_secrets_are_masked_in_repr(make_settings):
    settings = make_settings(
        postgres_password="pg-secret-value",
        secret_key="jwt-secret-value-" + "x" * 32,
        anthropic_api_key="sk-ant-not-a-real-key",
    )
    text = repr(settings)
    assert "pg-secret-value" not in text
    assert "jwt-secret-value" not in text
    assert "sk-ant-not-a-real-key" not in text


# ---------------------------------------------------------------------------
# Parsing helpers
# ---------------------------------------------------------------------------
def test_cors_origins_are_parsed_from_comma_separated_string(make_settings):
    settings = make_settings(cors_origins="http://a.example, http://b.example ,")
    assert settings.cors_origins_list == ["http://a.example", "http://b.example"]


def test_cors_wildcard_is_rejected(make_settings):
    with pytest.raises(ValidationError):
        make_settings(cors_origins="*")


def test_log_level_is_normalised_to_upper_case(make_settings):
    assert make_settings(log_level="debug").log_level == "DEBUG"


def test_allowed_image_types_are_parsed(make_settings):
    settings = make_settings(allowed_image_types="image/png, image/webp")
    assert settings.allowed_image_types_list == ["image/png", "image/webp"]


def test_upload_path_is_absolute(make_settings):
    assert make_settings(upload_dir="./uploads").upload_path.is_absolute()


def test_max_upload_bytes_conversion(make_settings):
    assert make_settings(max_upload_mb=5).max_upload_bytes == 5 * 1024 * 1024


def test_invalid_transport_mode_is_rejected(make_settings):
    with pytest.raises(ValidationError):
        make_settings(transport_mode="maybe")


# ---------------------------------------------------------------------------
# Production safety rules
# ---------------------------------------------------------------------------
def test_production_rejects_placeholder_secret(make_settings):
    with pytest.raises(ValidationError, match="SECRET_KEY"):
        make_settings(app_env="production", secret_key=PLACEHOLDER_SECRET, allow_demo_data=False)


def test_production_rejects_short_secret(make_settings):
    with pytest.raises(ValidationError, match="SECRET_KEY"):
        make_settings(app_env="production", secret_key="short", allow_demo_data=False)


def test_production_rejects_demo_data(make_settings):
    with pytest.raises(ValidationError, match="ALLOW_DEMO_DATA"):
        make_settings(app_env="production", secret_key="x" * 64, allow_demo_data=True)


def test_production_reports_all_problems_together(make_settings):
    with pytest.raises(ValidationError) as excinfo:
        make_settings(app_env="production", secret_key="short", allow_demo_data=True)
    message = str(excinfo.value)
    assert "SECRET_KEY" in message
    assert "ALLOW_DEMO_DATA" in message


def test_production_accepts_valid_configuration(make_settings):
    settings = make_settings(app_env="production", secret_key="x" * 64, allow_demo_data=False)
    assert settings.is_production
    assert not settings.is_test


# ---------------------------------------------------------------------------
# LLM availability (never needs a real key)
# ---------------------------------------------------------------------------
def test_llm_available_requires_key_and_flag(make_settings):
    assert make_settings(anthropic_api_key="", llm_enabled=True).llm_available is False
    assert make_settings(anthropic_api_key="   ", llm_enabled=True).llm_available is False
    assert make_settings(anthropic_api_key="sk-test", llm_enabled=True).llm_available is True
    assert make_settings(anthropic_api_key="sk-test", llm_enabled=False).llm_available is False


def test_missing_llm_key_produces_deterministic_only_notice(make_settings):
    notices = make_settings(anthropic_api_key="").config_notices()
    assert any("deterministic-only" in notice for notice in notices)


# ---------------------------------------------------------------------------
# Startup warnings and notices
# ---------------------------------------------------------------------------
def test_placeholder_secret_triggers_a_warning_in_development(make_settings):
    warnings = make_settings(app_env="development", secret_key=PLACEHOLDER_SECRET).config_warnings()
    assert any("SECRET_KEY" in warning for warning in warnings)


def test_strong_secret_does_not_trigger_secret_warning(make_settings):
    warnings = make_settings(secret_key="y" * 64).config_warnings()
    assert not any("SECRET_KEY" in warning for warning in warnings)


def test_public_osrm_server_triggers_a_warning(make_settings):
    settings = make_settings(
        routing_provider="osrm", osrm_base_url="https://router.project-osrm.org"
    )
    assert any("OSRM" in warning for warning in settings.config_warnings())


def test_self_hosted_osrm_and_haversine_do_not_trigger_osrm_warning(make_settings):
    self_hosted = make_settings(routing_provider="osrm", osrm_base_url="http://osrm.internal:5000")
    haversine = make_settings(routing_provider="haversine")
    assert not any("OSRM" in warning for warning in self_hosted.config_warnings())
    assert not any("OSRM" in warning for warning in haversine.config_warnings())


def test_simulation_mode_produces_a_notice(make_settings):
    notices = make_settings(transport_mode="simulation").config_notices()
    assert any("simulation" in notice.lower() for notice in notices)


# ---------------------------------------------------------------------------
# Process-wide settings
# ---------------------------------------------------------------------------
def test_get_settings_is_cached():
    assert get_settings() is get_settings()


def test_test_suite_runs_in_test_environment():
    assert get_settings().app_env == "test"