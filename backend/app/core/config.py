"""Application settings.

Values are loaded from environment variables and from the repository-root `.env`
file (one level above `backend/`). Real environment variables take priority over
the file. Nothing in this module reads or contains a secret default that is safe
for production.
"""

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy.engine import URL

# backend/app/core/config.py -> parents[2] is backend/, parents[3] is the repo root
BACKEND_DIR = Path(__file__).resolve().parents[2]
PROJECT_ROOT = BACKEND_DIR.parent
ENV_FILE = PROJECT_ROOT / ".env"

PLACEHOLDER_SECRET = "replace_me_with_a_long_random_string"
MIN_PRODUCTION_SECRET_LENGTH = 32


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=ENV_FILE,
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # ---------- Application ----------
    app_name: str = "FoodLoop AI"
    app_env: Literal["development", "test", "production"] = "development"
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"] = "INFO"
    # Comma-separated string (parsed by `cors_origins_list`)
    cors_origins: str = "http://localhost:5173"

    # ---------- Security ----------
    secret_key: SecretStr = SecretStr(PLACEHOLDER_SECRET)
    jwt_algorithm: Literal["HS256", "HS384", "HS512"] = "HS256"
    access_token_expire_minutes: int = Field(default=30, gt=0)
    refresh_token_expire_days: int = Field(default=7, gt=0)

    # ---------- PostgreSQL ----------
    postgres_user: str = "foodloop"
    postgres_password: SecretStr = SecretStr("")
    postgres_db: str = "foodloop"
    postgres_host: str = "localhost"
    postgres_port: int = Field(default=5432, ge=1, le=65535)

    # ---------- Redis ----------
    redis_host: str = "localhost"
    redis_port: int = Field(default=6379, ge=1, le=65535)

    # ---------- LLM ----------
    llm_provider: Literal["anthropic", "deterministic"] = "anthropic"
    anthropic_api_key: SecretStr = SecretStr("")
    anthropic_model: str = "claude-sonnet-5-5"
    llm_enabled: bool = True
    llm_timeout_s: int = Field(default=60, gt=0)
    llm_max_retries: int = Field(default=3, ge=0, le=10)

    # ---------- Embeddings & RAG ----------
    embedding_provider: Literal["neural", "deterministic", "lexical_fallback", "unavailable"] = "neural"
    embedding_model: str = "sentence-transformers/all-MiniLM-L6-v2"
    embedding_dim: int = Field(default=384, gt=0)
    embedding_cache_dir: str = ""
    embedding_batch_size: int = Field(default=32, ge=1, le=256)
    embedding_max_concurrency: int = Field(default=2, ge=1, le=8)
    rag_chunk_size: int = Field(default=600, gt=50)
    rag_chunk_overlap: int = Field(default=80, ge=0)
    rag_top_k: int = Field(default=5, ge=1, le=25)
    rag_similarity_threshold: float = Field(default=0.25, ge=0.0, le=1.0)
    rag_hybrid_weight_semantic: float = Field(default=0.75, ge=0.0, le=1.0)
    orchestration_state_ttl_s: int = Field(default=86400, gt=0)

    # ---------- Transport and demo data ----------
    transport_mode: Literal["simulation", "live"] = "simulation"
    allow_demo_data: bool = False
    gps_tracking_mode: Literal["simulation", "device", "manual_test"] = "simulation"
    gps_stale_after_seconds: int = Field(default=300, ge=10)
    gps_max_future_skew_seconds: int = Field(default=60, ge=0)
    gps_max_age_seconds: int = Field(default=86400, ge=60)
    gps_max_speed_kmh: float = Field(default=180.0, gt=0)
    gps_ingest_rate_limit_per_minute: int = Field(default=120, ge=1)
    gps_max_batch_size: int = Field(default=50, ge=1, le=200)

    # ---------- Verification and safety rules ----------
    verification_tolerance_pct: float = Field(default=10.0, ge=0, le=100)
    safety_rule_review_warning_days: int = Field(default=30, ge=0)

    # ---------- Routing (see docs/routing.md) ----------
    routing_provider: Literal["osrm", "haversine"] = "osrm"
    osrm_base_url: str = "https://router.project-osrm.org"
    routing_timeout_s: float = Field(default=8.0, gt=0)
    routing_detour_factor: float = Field(default=1.3, ge=1.0)
    routing_avg_speed_kmh: float = Field(default=25.0, gt=0)
    routing_safety_margin_pct: float = Field(default=20.0, ge=0)
    routing_estimate_margin_multiplier: float = Field(default=1.5, ge=1.0)
    route_cache_ttl_s: int = Field(default=3600, ge=0)

    # ---------- Notifications ----------
    smtp_host: str = "localhost"
    smtp_port: int = Field(default=1025, ge=1, le=65535)
    smtp_from: str = "noreply@foodloop.local"
    smtp_use_tls: bool = False
    smtp_username: str = ""
    smtp_password: SecretStr = SecretStr("")

    # ---------- Email Verification ----------
    frontend_base_url: str = "http://localhost:5174"
    email_verification_token_expire_hours: int = Field(default=24, gt=0)
    email_verification_resend_cooldown_seconds: int = Field(default=60, ge=0)
    email_verification_resend_max_attempts_per_hour: int = Field(default=5, gt=0)

    # ---------- File uploads ----------
    upload_dir: str = "./uploads"
    max_upload_mb: int = Field(default=10, gt=0)
    allowed_image_types: str = "image/jpeg,image/png,image/webp"
    allowed_document_types: str = "application/pdf"

    # ------------------------------------------------------------------
    # Validators
    # ------------------------------------------------------------------
    @field_validator("log_level", mode="before")
    @classmethod
    def _normalise_log_level(cls, value: object) -> object:
        return value.strip().upper() if isinstance(value, str) else value

    @model_validator(mode="after")
    def _validate_environment_rules(self) -> "Settings":
        if "*" in self.cors_origins_list:
            raise ValueError(
                "CORS_ORIGINS must list explicit origins; '*' is not allowed because "
                "credentials are enabled."
            )

        if self.app_env == "production":
            problems: list[str] = []
            secret = self.secret_key.get_secret_value()
            if secret == PLACEHOLDER_SECRET or len(secret) < MIN_PRODUCTION_SECRET_LENGTH:
                problems.append(
                    f"SECRET_KEY must be a strong random value of at least "
                    f"{MIN_PRODUCTION_SECRET_LENGTH} characters in production"
                )
            if self.allow_demo_data:
                problems.append("ALLOW_DEMO_DATA must be false in production")
            if problems:
                raise ValueError("; ".join(problems))
        return self

    # ------------------------------------------------------------------
    # Derived values
    # ------------------------------------------------------------------
    @property
    def is_production(self) -> bool:
        return self.app_env == "production"

    @property
    def is_test(self) -> bool:
        return self.app_env == "test"

    @property
    def cors_origins_list(self) -> list[str]:
        return [item.strip() for item in self.cors_origins.split(",") if item.strip()]

    @property
    def allowed_image_types_list(self) -> list[str]:
        return [item.strip() for item in self.allowed_image_types.split(",") if item.strip()]

    @property
    def allowed_attachment_types_list(self) -> list[str]:
        docs = [item.strip() for item in self.allowed_document_types.split(",") if item.strip()]
        return [*self.allowed_image_types_list, *docs]

    @property
    def max_upload_bytes(self) -> int:
        return self.max_upload_mb * 1024 * 1024

    @property
    def upload_path(self) -> Path:
        """Absolute upload directory. Relative values resolve against backend/."""
        path = Path(self.upload_dir)
        return path if path.is_absolute() else (BACKEND_DIR / path).resolve()

    @property
    def database_url(self) -> URL:
        """Async SQLAlchemy URL. Built with URL.create so special characters in the
        password are escaped correctly."""
        return URL.create(
            drivername="postgresql+asyncpg",
            username=self.postgres_user,
            password=self.postgres_password.get_secret_value() or None,
            host=self.postgres_host,
            port=self.postgres_port,
            database=self.postgres_db,
        )

    @property
    def redis_url(self) -> str:
        return f"redis://{self.redis_host}:{self.redis_port}/0"

    @property
    def llm_available(self) -> bool:
        """True only when LLM use is enabled AND an API key is configured."""
        return self.llm_enabled and bool(self.anthropic_api_key.get_secret_value().strip())

    # ------------------------------------------------------------------
    # Startup diagnostics
    # ------------------------------------------------------------------
    def config_warnings(self) -> list[str]:
        """Conditions that deserve attention, logged at WARNING on startup."""
        warnings: list[str] = []
        if not ENV_FILE.exists():
            warnings.append(f"No .env file found at {ENV_FILE}. Using defaults and environment variables only.")
        secret = self.secret_key.get_secret_value()
        if secret == PLACEHOLDER_SECRET or len(secret) < MIN_PRODUCTION_SECRET_LENGTH:
            warnings.append(
                "SECRET_KEY is a placeholder or shorter than 32 characters. "
                "Set a strong value in .env before storing any real data."
            )
        if self.routing_provider == "osrm" and "router.project-osrm.org" in self.osrm_base_url:
            warnings.append(
                "OSRM is pointed at the public demo server. It is for demonstration only; "
                "self-host OSRM for real use (see docs/routing.md)."
            )
        return warnings

    def config_notices(self) -> list[str]:
        """Informational mode flags, logged at INFO on startup."""
        notices: list[str] = []
        if self.transport_mode == "simulation":
            notices.append("TRANSPORT_MODE=simulation: no real transport bookings will be made.")
        if self.allow_demo_data:
            notices.append("ALLOW_DEMO_DATA=true: demo accounts and demo data are permitted.")
        if not self.llm_available:
            notices.append(
                "LLM unavailable (disabled or ANTHROPIC_API_KEY empty): agents will run in "
                "deterministic-only mode."
            )
        return notices


@lru_cache
def get_settings() -> Settings:
    return Settings()