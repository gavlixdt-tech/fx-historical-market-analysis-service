"""Application configuration loaded from validated environment variables.

Uses Pydantic Settings for environment-variable parsing and validation.
Fails fast on invalid mandatory configuration. Never embeds credentials.

Configuration is validated at startup so that a misconfigured deployment
refuses to start rather than serving traffic with unsafe defaults.
"""

from __future__ import annotations

import json
from datetime import datetime
from functools import lru_cache
from urllib.parse import urlsplit, urlunsplit

from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Service configuration.

    All values are sourced from environment variables (or a .env file in local
    development). Production values must never be committed to version control.
    """

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    # ---- Service identity ----
    service_name: str = Field(
        default="fx-historical-market-analysis-service",
        description="Service identifier",
    )
    service_version: str = Field(default="0.1.0", description="Application version")
    api_version: str = Field(default="v1", description="API version prefix")
    environment: str = Field(default="development", description="Deployment environment")
    service_mode: str = Field(default="research-simulation", description="Operating mode")

    # ---- Runtime ----
    api_host: str = Field(default="0.0.0.0", description="Bind host")  # noqa: S104
    api_port: int = Field(default=8000, description="Bind port", ge=1, le=65535)
    log_level: str = Field(default="info", description="Log level")
    log_format: str = Field(default="json", description="Log format: json or console")

    # ---- Security ----
    enable_live_trading: bool = Field(
        default=False,
        description="Live trading must remain disabled - this service is research only",
    )
    cors_allow_origins: str = Field(
        default="http://localhost:5173",
        description="Comma-separated CORS allowlist",
    )
    cors_allow_credentials: bool = Field(default=True, description="CORS allow credentials")
    cors_allow_methods: str = Field(
        default="GET,POST,PUT,DELETE,OPTIONS",
        description="CORS allow methods",
    )
    cors_allow_headers: str = Field(
        default="Content-Type,Authorization,X-Request-ID,X-Correlation-ID,X-API-Key",
        description="CORS allow headers",
    )
    trusted_hosts: str = Field(
        default="localhost,127.0.0.1,testserver",
        description="Trusted proxy/host allowlist (testserver is FastAPI TestClient)",
    )
    docs_enabled_in_production: bool = Field(
        default=False,
        description="Enable OpenAPI docs in production",
    )

    # ---- Authentication (inbound) ----
    require_auth: bool = Field(
        default=False,
        description="Require API key authentication on all non-public endpoints",
    )
    api_key: str | None = Field(
        default=None,
        description="API key for authenticating inbound requests (server-side only)",
        repr=False,
    )

    # ---- Request limits ----
    max_request_body_bytes: int = Field(
        default=1_048_576,
        description="Maximum accepted request body size in bytes",
        ge=1024,
        le=33_554_432,
    )

    # ---- Forecasting research artifacts ----
    forecasting_artifact_dir: str | None = Field(
        default=None,
        description="Optional local directory for reproducible experiment artifact JSON (no DB)",
    )

    # ---- Upstream integration: fx-market-data-service ----
    # The upstream base URL is configurable; no production hostname is hard-coded.
    upstream_market_data_base_url: str | None = Field(
        default=None,
        description="Base URL of the upstream market-data service (server-side only)",
    )
    upstream_api_key: str | None = Field(
        default=None,
        description="Credential presented to the upstream service (server-side only)",
        repr=False,
    )

    upstream_historical_attestation_public_keys_json: str = Field(
        default="{}",
        description="Out-of-band trusted Service 1 Ed25519 historical dataset public keys, keyed by key ID",
        repr=False,
    )
    upstream_historical_attestation_required: bool = Field(
        default=False,
        description="Reject historical replay unless the Service 1 dataset signature verifies",
    )

    # ---- Service 62 lifecycle evidence consumer ----
    lifecycle_event_bus_enabled: bool = Field(
        default=False, description="Enable the Service 62 lifecycle evidence consumer"
    )
    lifecycle_event_bus_url: str | None = Field(
        default=None, description="Fixed Service 62 backend origin"
    )
    lifecycle_event_bus_topic: str = Field(
        default="gfx.liquidity.lifecycle.v1", min_length=1, max_length=200
    )
    lifecycle_event_consumer_group: str = Field(
        default="gfx-service2-lifecycle-evidence", min_length=1, max_length=128
    )
    lifecycle_event_bus_consumer_secret: str | None = Field(
        default=None, repr=False, description="Dedicated Service 62 consumer HMAC secret"
    )
    lifecycle_event_tenant_id: str | None = Field(
        default=None,
        min_length=1,
        max_length=128,
        description="Owner/tenant identity granted to Service 2 by Service 62",
    )
    lifecycle_event_public_keys_json: str = Field(
        default="{}",
        repr=False,
        description="Out-of-band Service 9 Ed25519 public-key trust bundle",
    )
    lifecycle_event_inbox_db_path: str = Field(
        default="./data/lifecycle-inbox.sqlite3",
        description="Persistent Service 2 lifecycle evidence inbox path",
    )
    lifecycle_event_poll_interval_seconds: float = Field(default=2.0, ge=0.25, le=60.0)
    lifecycle_event_batch_size: int = Field(default=25, ge=1, le=100)
    lifecycle_event_clock_skew_seconds: int = Field(default=60, ge=0, le=600)

    # ---- GFX Admin Console operational settings ----
    gfx_settings_enabled: bool = Field(
        default=False,
        description="Apply versioned Admin Console replay parameters when enabled",
    )
    gfx_settings_required: bool = Field(
        default=False,
        description="Fail closed when central replay settings cannot be verified",
    )
    gfx_settings_service_url: str | None = Field(
        default=None,
        description="Fixed Admin Console backend origin; server-side only",
    )
    fx_security_service_url: str | None = Field(
        default=None,
        description="Fixed Service 64 backend origin for workload-token issuance",
    )
    gfx_settings_client_id: str | None = Field(
        default=None,
        description="Dedicated Service 2 Service 64 workload identity client ID",
    )
    gfx_settings_client_secret: str | None = Field(
        default=None,
        repr=False,
        description="Dedicated Service 2 Service 64 workload secret",
    )

    # ---- Upstream integration: fx-feature-engineering-service ----
    upstream_feature_engineering_base_url: str | None = Field(
        default=None,
        description="Base URL of the feature-engineering service (server-side only)",
    )
    upstream_feature_engineering_auth_token: str | None = Field(
        default=None,
        description="Bearer token for the feature-engineering session-context API",
        repr=False,
    )
    upstream_timeout_seconds: float = Field(
        default=5.0,
        description="Overall upstream request timeout in seconds",
        ge=0.5,
        le=60.0,
    )
    upstream_connect_timeout_seconds: float = Field(
        default=5.0,
        description="Upstream connection timeout in seconds",
        ge=0.5,
        le=60.0,
    )
    upstream_read_timeout_seconds: float = Field(
        default=5.0,
        description="Upstream read timeout in seconds",
        ge=0.5,
        le=60.0,
    )
    upstream_max_retries: int = Field(
        default=2,
        description="Maximum retries for transient upstream failures",
        ge=0,
        le=5,
    )
    upstream_retry_max_duration_seconds: float = Field(
        default=10.0,
        description="Maximum total duration for upstream retry attempts",
        ge=1.0,
        le=60.0,
    )
    upstream_max_concurrent_requests: int = Field(
        default=4,
        description="Maximum concurrent requests to the historical market-data service",
        ge=1,
        le=32,
    )
    upstream_max_response_bytes: int = Field(
        default=16_777_216,
        description="Maximum decompressed response size accepted from the market-data service",
        ge=1024,
        le=67_108_864,
    )
    upstream_connectivity_check_enabled: bool = Field(
        default=True,
        description="Allow the readiness probe to perform a live upstream check",
    )
    upstream_replay_availability_delay_seconds: int | None = Field(
        default=None,
        description=(
            "Required publication-lag assumption for provider candles without "
            "point-in-time availability timestamps"
        ),
        ge=1,
        le=86_400,
    )
    upstream_max_history_limit: int = Field(
        default=5000,
        description="Maximum permitted historical request limit",
        ge=1,
        le=5000,
    )
    upstream_allowed_history_start: datetime | None = Field(
        default=None,
        description="Earliest permitted historical request start (ISO-8601 UTC)",
    )
    upstream_allowed_history_end: datetime | None = Field(
        default=None,
        description="Latest permitted historical request end (ISO-8601 UTC)",
    )

    # ---- Observability ----
    otel_enabled: bool = Field(default=False, description="Enable OpenTelemetry export")
    otel_endpoint: str | None = Field(
        default=None,
        description="OTLP HTTP endpoint for trace export (e.g. http://otel-collector:4318)",
    )
    metrics_enabled: bool = Field(default=True, description="Expose Prometheus metrics")

    # ---- Shared persistence ----
    database_url: str | None = Field(
        default=None,
        repr=False,
        description="PostgreSQL connection URL for the lifecycle evidence inbox; server-side secret",
    )

    @field_validator("environment")
    @classmethod
    def _validate_environment(cls, value: str) -> str:
        allowed = {"development", "testing", "production", "research-simulation"}
        if value not in allowed:
            raise ValueError(f"environment must be one of {sorted(allowed)}")
        return value

    @field_validator("log_format")
    @classmethod
    def _validate_log_format(cls, value: str) -> str:
        if value not in {"json", "console"}:
            raise ValueError("log_format must be 'json' or 'console'")
        return value

    @field_validator("upstream_replay_availability_delay_seconds", mode="before")
    @classmethod
    def _empty_replay_availability_delay_is_unset(cls, value: object) -> object:
        return None if value == "" else value

    @field_validator("service_mode")
    @classmethod
    def _validate_service_mode(cls, value: str) -> str:
        if value != "research-simulation":
            raise ValueError("service_mode must be 'research-simulation' for this scaffold phase")
        return value

    @field_validator("database_url", mode="before")
    @classmethod
    def _validate_database_url(cls, value: object) -> str | None:
        if value is None or value == "":
            return None
        if not isinstance(value, str):
            raise ValueError("DATABASE_URL must be a PostgreSQL connection URL")
        parsed = urlsplit(value.strip())
        if parsed.scheme not in {"postgres", "postgresql"} or not parsed.hostname:
            raise ValueError("DATABASE_URL must be a PostgreSQL connection URL")
        return value.strip()

    @field_validator("lifecycle_event_bus_url")
    @classmethod
    def _validate_lifecycle_event_bus_url(cls, value: str | None) -> str | None:
        if value is None or value == "":
            return None
        parsed = urlsplit(value.strip())
        if parsed.scheme not in {"http", "https"} or not parsed.netloc or not parsed.hostname:
            raise ValueError("LIFECYCLE_EVENT_BUS_URL must be a fixed HTTP(S) origin")
        if (
            parsed.username
            or parsed.password
            or parsed.path not in {"", "/"}
            or parsed.query
            or parsed.fragment
        ):
            raise ValueError(
                "LIFECYCLE_EVENT_BUS_URL must not contain credentials, path, query or fragment"
            )
        try:
            _ = parsed.port
        except ValueError as exc:
            raise ValueError("LIFECYCLE_EVENT_BUS_URL contains an invalid port") from exc
        return urlunsplit((parsed.scheme, parsed.netloc, "", "", ""))

    @field_validator("gfx_settings_service_url", "fx_security_service_url")
    @classmethod
    def _validate_settings_service_origins(cls, value: str | None) -> str | None:
        if value is None or value == "":
            return None
        parsed = urlsplit(value.strip())
        if parsed.scheme not in {"http", "https"} or not parsed.netloc or not parsed.hostname:
            raise ValueError("settings service URLs must be fixed http(s) origins")
        if (
            parsed.username
            or parsed.password
            or parsed.path not in {"", "/"}
            or parsed.query
            or parsed.fragment
        ):
            raise ValueError(
                "settings service URLs must not contain credentials, path, query or fragment"
            )
        try:
            _ = parsed.port
        except ValueError as exc:
            raise ValueError("settings service URL contains an invalid port") from exc
        return urlunsplit((parsed.scheme, parsed.netloc, "", "", ""))

    @field_validator("lifecycle_event_public_keys_json")
    @classmethod
    def _validate_lifecycle_event_public_keys(cls, value: str) -> str:
        import base64
        import binascii
        import json

        try:
            keys = json.loads(value)
        except (TypeError, json.JSONDecodeError) as exc:
            raise ValueError("lifecycle event public keys must be valid JSON") from exc
        if not isinstance(keys, dict) or len(keys) > 32:
            raise ValueError(
                "lifecycle event public keys must be a JSON object with at most 32 entries"
            )
        for key_id, encoded in keys.items():
            if (
                not isinstance(key_id, str)
                or not key_id.strip()
                or len(key_id) > 128
                or not isinstance(encoded, str)
            ):
                raise ValueError(
                    "lifecycle event key bundle entries must map key IDs to base64 strings"
                )
            try:
                raw = base64.b64decode(encoded, validate=True)
            except (ValueError, binascii.Error) as exc:
                raise ValueError("lifecycle event public keys must be valid base64") from exc
            if len(raw) != 32:
                raise ValueError("lifecycle event Ed25519 public keys must decode to 32 bytes")
        return value

    @field_validator("upstream_historical_attestation_public_keys_json")
    @classmethod
    def _validate_historical_attestation_public_keys(cls, value: str) -> str:
        import base64
        import binascii
        import json

        try:
            keys = json.loads(value)
        except (TypeError, json.JSONDecodeError) as exc:
            raise ValueError(
                "upstream historical attestation public keys must be valid JSON"
            ) from exc
        if (
            not isinstance(keys, dict)
            or len(keys) > 16
            or any(
                not isinstance(key_id, str)
                or not key_id.strip()
                or len(key_id) > 128
                or not isinstance(encoded, str)
                for key_id, encoded in keys.items()
            )
        ):
            raise ValueError(
                "public key bundle must map at most 16 non-empty key IDs (max 128 chars) "
                "to base64 Ed25519 public keys"
            )
        for encoded in keys.values():
            try:
                raw = base64.b64decode(encoded, validate=True)
            except (ValueError, binascii.Error) as exc:
                raise ValueError("historical attestation public keys must be valid base64") from exc
            if len(raw) != 32:
                raise ValueError("Ed25519 public keys must decode to exactly 32 bytes")
        return value

    @field_validator("upstream_feature_engineering_base_url")
    @classmethod
    def _validate_feature_engineering_base_url(cls, value: str | None) -> str | None:
        if value is None or value == "":
            return None
        parsed = urlsplit(value.strip())
        if parsed.scheme not in {"http", "https"} or not parsed.netloc or not parsed.hostname:
            raise ValueError("upstream_feature_engineering_base_url must be an http(s) origin")
        if (
            parsed.username
            or parsed.password
            or parsed.path not in {"", "/"}
            or parsed.query
            or parsed.fragment
        ):
            raise ValueError(
                "upstream_feature_engineering_base_url must be an origin without "
                "credentials, path, query, or fragment"
            )
        try:
            _ = parsed.port
        except ValueError as exc:
            raise ValueError(
                "upstream_feature_engineering_base_url contains an invalid port"
            ) from exc
        return urlunsplit((parsed.scheme, parsed.netloc, "", "", ""))

    @field_validator("upstream_market_data_base_url")
    @classmethod
    def _validate_upstream_base_url(cls, value: str | None) -> str | None:
        if value is None or value == "":
            return None
        parsed = urlsplit(value.strip())
        if parsed.scheme not in {"http", "https"} or not parsed.netloc or not parsed.hostname:
            raise ValueError("upstream_market_data_base_url must be an http(s) origin")
        if parsed.username or parsed.password:
            raise ValueError("upstream_market_data_base_url must not contain credentials")
        if parsed.path not in {"", "/"} or parsed.query or parsed.fragment:
            raise ValueError(
                "upstream_market_data_base_url must be an origin without path, query, or fragment"
            )
        try:
            _ = parsed.port
        except ValueError as exc:
            raise ValueError("upstream_market_data_base_url contains an invalid port") from exc
        return urlunsplit((parsed.scheme, parsed.netloc, "", "", ""))

    @model_validator(mode="after")
    def _validate_security_invariants(self) -> Settings:
        if self.require_auth and not self.api_key:
            raise ValueError("api_key must be set when require_auth is true")
        if self.enable_live_trading:
            raise ValueError(
                "ENABLE_LIVE_TRADING must be false - this service is research/simulation only"
            )
        if self.lifecycle_event_bus_enabled:
            if self.lifecycle_event_tenant_id is not None and (
                self.lifecycle_event_tenant_id != self.lifecycle_event_tenant_id.strip()
                or any(character.isspace() for character in self.lifecycle_event_tenant_id)
                or self.lifecycle_event_tenant_id == "__legacy_unassigned__"
            ):
                raise ValueError("LIFECYCLE_EVENT_TENANT_ID is invalid")
            if self.is_production and not self.lifecycle_event_tenant_id:
                raise ValueError("production lifecycle consumer requires LIFECYCLE_EVENT_TENANT_ID")
            if not self.lifecycle_event_bus_url or not self.lifecycle_event_bus_consumer_secret:
                raise ValueError(
                    "lifecycle event consumer requires LIFECYCLE_EVENT_BUS_URL and LIFECYCLE_EVENT_BUS_CONSUMER_SECRET"
                )
            if len(self.lifecycle_event_bus_consumer_secret.encode("utf-8")) < 32:
                raise ValueError(
                    "LIFECYCLE_EVENT_BUS_CONSUMER_SECRET must contain at least 32 bytes"
                )
            trusted_lifecycle_keys = json.loads(self.lifecycle_event_public_keys_json)
            if not trusted_lifecycle_keys:
                raise ValueError(
                    "lifecycle event consumer requires a non-empty LIFECYCLE_EVENT_PUBLIC_KEYS_JSON trust bundle"
                )
            trusted_source_keys = json.loads(self.upstream_historical_attestation_public_keys_json)
            if not trusted_source_keys:
                raise ValueError(
                    "lifecycle event consumer requires the Service 1 UPSTREAM_HISTORICAL_ATTESTATION_PUBLIC_KEYS_JSON trust bundle"
                )
            if self.is_production:
                parsed = urlsplit(self.lifecycle_event_bus_url)
                private_railway_http = (
                    parsed.scheme == "http"
                    and parsed.hostname is not None
                    and parsed.hostname.endswith(".railway.internal")
                    and parsed.port is not None
                )
                if parsed.scheme != "https" and not private_railway_http:
                    raise ValueError(
                        "production LIFECYCLE_EVENT_BUS_URL must use HTTPS or explicit-port Railway private DNS"
                    )
                if not self.database_url:
                    raise ValueError(
                        "production lifecycle evidence consumer requires DATABASE_URL for PostgreSQL persistence"
                    )
        if self.gfx_settings_required and not self.gfx_settings_enabled:
            raise ValueError("GFX_SETTINGS_REQUIRED=true requires GFX_SETTINGS_ENABLED=true")
        if self.gfx_settings_enabled and not self.gfx_settings_required:
            raise ValueError(
                "GFX_SETTINGS_ENABLED=true requires GFX_SETTINGS_REQUIRED=true; "
                "enabled operator settings must never silently fall back to request parameters"
            )
        if self.gfx_settings_enabled:
            if not all(
                (
                    self.gfx_settings_service_url,
                    self.fx_security_service_url,
                    self.gfx_settings_client_id,
                    self.gfx_settings_client_secret,
                )
            ):
                raise ValueError(
                    "central replay settings require GFX_SETTINGS_SERVICE_URL, "
                    "FX_SECURITY_SERVICE_URL, GFX_SETTINGS_CLIENT_ID and GFX_SETTINGS_CLIENT_SECRET"
                )
            client_id_length = len(self.gfx_settings_client_id or "")
            secret_length = len(self.gfx_settings_client_secret or "")
            if not 16 <= client_id_length <= 64:
                raise ValueError("GFX_SETTINGS_CLIENT_ID must contain 16 to 64 characters")
            if not 32 <= secret_length <= 256:
                raise ValueError("GFX_SETTINGS_CLIENT_SECRET must contain 32 to 256 characters")
            if self.is_production:
                for name, raw_url in (
                    ("GFX_SETTINGS_SERVICE_URL", self.gfx_settings_service_url),
                    ("FX_SECURITY_SERVICE_URL", self.fx_security_service_url),
                ):
                    parsed = urlsplit(raw_url or "")
                    private_railway_http = (
                        parsed.scheme == "http"
                        and parsed.hostname is not None
                        and parsed.hostname.endswith(".railway.internal")
                        and parsed.port is not None
                    )
                    if parsed.scheme != "https" and not private_railway_http:
                        raise ValueError(
                            f"{name} must use HTTPS or an explicit-port Railway private-network origin in production"
                        )
        if (
            self.upstream_feature_engineering_auth_token
            and not self.upstream_feature_engineering_base_url
        ):
            raise ValueError(
                "upstream_feature_engineering_auth_token requires "
                "upstream_feature_engineering_base_url"
            )
        if self.is_production and self.upstream_feature_engineering_base_url:
            upstream = urlsplit(self.upstream_feature_engineering_base_url)
            private_railway_http = (
                upstream.scheme == "http"
                and upstream.hostname is not None
                and upstream.hostname.endswith(".railway.internal")
                and upstream.port is not None
            )
            if upstream.scheme != "https" and not private_railway_http:
                raise ValueError(
                    "upstream_feature_engineering_base_url must use https in production, "
                    "except for an explicit-port Railway private-network origin"
                )
            if (
                self.upstream_feature_engineering_auth_token is None
                or len(self.upstream_feature_engineering_auth_token.encode("utf-8")) < 32
            ):
                raise ValueError(
                    "upstream_feature_engineering_auth_token must contain at least "
                    "32 bytes when the production integration is configured"
                )
        if self.is_production:
            if "*" in self.cors_origin_list:
                raise ValueError("Wildcard CORS origin is not permitted in production")
            if not self.require_auth:
                raise ValueError("require_auth must be true in production")
            if self.api_key is None or len(self.api_key) < 32:
                raise ValueError("api_key must contain at least 32 characters in production")
            if self.upstream_market_data_base_url:
                upstream = urlsplit(self.upstream_market_data_base_url)
                private_railway_http = (
                    upstream.scheme == "http"
                    and upstream.hostname is not None
                    and upstream.hostname.endswith(".railway.internal")
                    and upstream.port is not None
                )
                if upstream.scheme != "https" and not private_railway_http:
                    raise ValueError(
                        "upstream_market_data_base_url must use https in production, "
                        "except for an explicit-port Railway private-network origin"
                    )
            if self.upstream_market_data_base_url and not self.upstream_api_key:
                raise ValueError(
                    "upstream_api_key is required when the production market-data URL is configured"
                )
            if self.upstream_market_data_base_url:
                trusted_keys = json.loads(self.upstream_historical_attestation_public_keys_json)
                if not self.upstream_historical_attestation_required or not trusted_keys:
                    raise ValueError(
                        "production historical replay requires "
                        "UPSTREAM_HISTORICAL_ATTESTATION_REQUIRED=true and a non-empty "
                        "UPSTREAM_HISTORICAL_ATTESTATION_PUBLIC_KEYS_JSON trust bundle"
                    )
        if (
            self.upstream_allowed_history_start is not None
            and self.upstream_allowed_history_end is not None
            and self.upstream_allowed_history_start > self.upstream_allowed_history_end
        ):
            raise ValueError(
                "upstream_allowed_history_start must be <= upstream_allowed_history_end"
            )
        return self

    @property
    def cors_origin_list(self) -> list[str]:
        """Return CORS origins as a parsed list."""
        return [origin.strip() for origin in self.cors_allow_origins.split(",") if origin.strip()]

    @property
    def cors_method_list(self) -> list[str]:
        return [method.strip() for method in self.cors_allow_methods.split(",") if method.strip()]

    @property
    def cors_header_list(self) -> list[str]:
        return [header.strip() for header in self.cors_allow_headers.split(",") if header.strip()]

    @property
    def trusted_host_list(self) -> list[str]:
        return [host.strip() for host in self.trusted_hosts.split(",") if host.strip()]

    @property
    def api_prefix(self) -> str:
        """Versioned API prefix, e.g. /api/v1."""
        return f"/api/{self.api_version}"

    @property
    def is_production(self) -> bool:
        return self.environment == "production"

    @property
    def is_development(self) -> bool:
        return self.environment == "development"

    @property
    def upstream_configured(self) -> bool:
        """True when an upstream base URL has been supplied."""
        return bool(self.upstream_market_data_base_url)


@lru_cache
def get_settings() -> Settings:
    """Return a cached Settings instance.

    Caching ensures environment variables are read once and the same
    configuration object is shared across the application.
    """
    return Settings()


def get_settings_uncached() -> Settings:
    """Return a fresh Settings instance (useful for testing)."""
    return Settings()
