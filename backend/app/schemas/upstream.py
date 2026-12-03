"""Typed schemas for the upstream `fx-market-data-service` contract.

PROVENANCE OF THESE SCHEMAS
---------------------------
Every field below was read directly from the Service 1 source tree
(`fx-market-data-service/backend/`) on 2026-10-22. Each model cites the
Service 1 file it mirrors so that a future contract drift is easy to detect.

The one item that could NOT be verified is Service 1's *authentication*
contract for server-to-server calls: Service 1's `AuthMiddleware` reads the
`X-API-Key` header, but the OpenAPI document at
`fx-market-data-service/docs/api/openapi.yaml` is a placeholder that declares
no security schemes, and the shared `Pipline` package (which supplies the
platform's production middleware) is not vendored in either repository.
See `contracts/upstream-market-data-contract.md` for the full analysis.
"""

from __future__ import annotations

from datetime import datetime, timedelta
from decimal import Decimal
from enum import StrEnum
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator


class Timeframe(StrEnum):
    """Supported candle granularities.

    Mirrors `backend/domain/market_data.py::Timeframe` in Service 1.
    """

    M1 = "M1"
    M5 = "M5"
    M15 = "M15"
    M30 = "M30"
    H1 = "H1"
    H4 = "H4"
    D1 = "D1"
    W1 = "W1"
    MN1 = "MN1"


class PriceBasis(StrEnum):
    """Price basis of a candle series.

    Mirrors `backend/domain/market_data.py::PriceBasis` in Service 1.
    """

    BID = "bid"
    ASK = "ask"
    MIDPOINT = "midpoint"
    VENDOR_DEFINED = "vendor_defined"
    UNKNOWN = "unknown"


class UpstreamErrorDetail(BaseModel):
    """A single structured error entry from Service 1."""

    model_config = ConfigDict(frozen=True)

    code: str = Field(..., description="Stable, machine-readable error code")
    message: str = Field(..., description="Human-readable error description")
    request_id: str | None = Field(default=None, description="Correlation ID")
    details: dict[str, Any] | None = Field(default=None, description="Structured detail")


class UpstreamErrorResponse(BaseModel):
    """Service 1 error envelope.

    Mirrors `backend/core/errors.py::AppError.to_dict` in Service 1:
    ``{"error": {"code", "message", "request_id", "details"}}``.
    """

    model_config = ConfigDict(frozen=True)

    error: UpstreamErrorDetail = Field(..., description="Error detail object")


class UpstreamResponseMeta(BaseModel):
    """Service 1 response metadata.

    Mirrors `backend/schemas/common.py::ResponseMeta` in Service 1.
    """

    model_config = ConfigDict(frozen=True)

    api_version: str = Field(..., description="API version, e.g. 'v1'")
    request_id: str = Field(..., description="Correlation ID for the request")
    timestamp_utc: str = Field(..., description="UTC ISO 8601 response timestamp")


class UpstreamHistoricalCandle(BaseModel):
    """A single historical candle.

    Mirrors `backend/schemas/market_data.py::HistoricalCandleSchema` in
    Service 1.
    """

    model_config = ConfigDict(frozen=True)

    provider_id: str
    instrument: str
    base_currency: str
    quote_currency: str
    timeframe: str
    price_basis: str
    open_time: datetime
    close_time: datetime | None = None
    open: Decimal | None = None
    high: Decimal | None = None
    low: Decimal | None = None
    close: Decimal | None = None
    volume: Decimal | None = None
    volume_kind: str | None = None
    source: str = ""
    retrieved_at: datetime | None = None
    completeness: str
    valid: bool
    validation_error: str | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)

    @field_validator("open_time", "close_time", "retrieved_at")
    @classmethod
    def require_utc_timestamp(cls, value: datetime | None) -> datetime | None:
        if value is not None and (value.tzinfo is None or value.utcoffset() != timedelta(0)):
            raise ValueError("upstream candle timestamps must be UTC-aware")
        return value


class UpstreamCoverageReport(BaseModel):
    """Coverage report for a historical request.

    Mirrors `backend/schemas/market_data.py::CoverageReportSchema` in
    Service 1.
    """

    model_config = ConfigDict(frozen=True)

    requested_start: datetime
    requested_end: datetime
    actual_start: datetime | None = None
    actual_end: datetime | None = None
    expected_intervals: int | None = None
    returned_count: int
    valid_count: int
    rejected_count: int
    duplicate_count: int
    missing_intervals: list[str] = Field(default_factory=list)
    max_consecutive_missing_intervals: int | None = None
    status: str
    complete: bool
    provider_limited: bool = False
    notes: list[str] = Field(default_factory=list)

    @field_validator("requested_start", "requested_end", "actual_start", "actual_end")
    @classmethod
    def require_utc_timestamp(cls, value: datetime | None) -> datetime | None:
        if value is not None and (value.tzinfo is None or value.utcoffset() != timedelta(0)):
            raise ValueError("upstream coverage timestamps must be UTC-aware")
        return value


class UpstreamValidationSummary(BaseModel):
    """Validation summary for a historical request.

    Mirrors `backend/schemas/market_data.py::ValidationSummary` in Service 1.
    """

    model_config = ConfigDict(frozen=True)

    total_received: int
    valid: int
    rejected: int
    duplicates: int


class UpstreamPaginationMetadata(BaseModel):
    """Pagination metadata.

    Mirrors `backend/schemas/market_data.py::PaginationMetadata` in Service 1.
    """

    model_config = ConfigDict(frozen=True)

    limit: int
    has_more: bool


class UpstreamHistoricalCandleData(BaseModel):
    """Payload of Service 1's historical endpoint.

    Mirrors `backend/schemas/market_data.py::HistoricalCandleResponse` in
    Service 1.
    """

    model_config = ConfigDict(frozen=True)

    provider_id: str
    canonical_instrument: str
    requested_start: datetime | None = None
    requested_end: datetime | None = None
    effective_start: datetime | None = None
    effective_end: datetime | None = None
    timeframe: Timeframe
    price_basis: PriceBasis
    candles: list[UpstreamHistoricalCandle] = Field(default_factory=list)
    coverage: UpstreamCoverageReport
    validation_summary: UpstreamValidationSummary
    pagination: UpstreamPaginationMetadata
    retrieved_at: datetime
    limitations: list[str] = Field(default_factory=list)
    provenance: dict[str, Any] | None = Field(
        default=None,
        description="Indicator-purpose Service 1 Ed25519 attestation over the exact historical candle dataset and source-quality metadata",
    )
    training_provenance: dict[str, Any] | None = Field(
        default=None,
        description="Training-purpose Service 1 Ed25519 attestation used by ML historical archive ingestion",
    )
    canonical_record_reference: str | None = Field(
        default=None,
        description="Service 60 canonical envelope ID after durable storage acknowledgement",
    )

    @field_validator(
        "requested_start", "requested_end", "effective_start", "effective_end", "retrieved_at"
    )
    @classmethod
    def require_utc_timestamp(cls, value: datetime | None) -> datetime | None:
        if value is not None and (value.tzinfo is None or value.utcoffset() != timedelta(0)):
            raise ValueError("upstream dataset timestamps must be UTC-aware")
        return value


class UpstreamHistoricalResponse(BaseModel):
    """Service 1 historical endpoint envelope.

    Mirrors `backend/schemas/common.py::ApiResponse` in Service 1.
    """

    model_config = ConfigDict(frozen=True)

    data: UpstreamHistoricalCandleData | None = None
    meta: UpstreamResponseMeta
    errors: list[UpstreamErrorDetail] = Field(default_factory=list)


class ProviderType(StrEnum):
    """Provider implementation type.

    Mirrors `backend/domain/market_data.py::ProviderType` in Service 1.
    """

    REAL = "real"
    TEST = "test"


class ProviderConnectionStatus(StrEnum):
    """Explicit provider connection status.

    Mirrors `backend/domain/market_data.py::ProviderConnectionStatus` in
    Service 1. The states are never interchangeable: a provider that has
    never been tested is not the same as one that is reachable.
    """

    NOT_CONFIGURED = "not_configured"
    CONFIGURED_NOT_TESTED = "configured_not_tested"
    AVAILABLE = "available"
    UNAVAILABLE = "unavailable"
    AUTHENTICATION_FAILED = "authentication_failed"
    RATE_LIMITED = "rate_limited"
    UNKNOWN = "unknown"


class ProviderCapability(StrEnum):
    """Capability flags a provider may advertise.

    Mirrors `backend/domain/market_data.py::ProviderCapability` in Service 1.
    These are the string values produced by `ProviderCapabilities.to_list()`.
    """

    CONNECTION_TEST = "connection_test"
    INSTRUMENT_DISCOVERY = "instrument_discovery"
    LATEST_QUOTE = "latest_quote"
    HISTORICAL_CANDLES = "historical_candles"
    STREAMING = "streaming"
    RATE_LIMIT_INFO = "rate_limit_info"


class UpstreamProviderSummary(BaseModel):
    """Safe provider summary.

    Mirrors `backend/schemas/market_data.py::ProviderSummarySchema` in
    Service 1. Never contains credentials.
    """

    model_config = ConfigDict(frozen=True)

    provider_id: str
    provider_type: ProviderType
    configured: bool
    connection_status: ProviderConnectionStatus
    capabilities: list[ProviderCapability]
    last_connection_test_at: str | None = None
    last_connection_test_success: bool | None = None
    last_connection_test_message: str | None = None
    last_quote_retrieved_at: str | None = None
    last_error: str | None = None
    rate_limit_remaining: int | None = None
    rate_limit_limit: int | None = None


class UpstreamProviderListResponse(BaseModel):
    """Service 1 provider listing envelope.

    Service 1 declares the route as
    `ApiResponse[list[ProviderSummarySchema]]` and returns
    `ApiResponse(data=providers, ...)`, so the serialised `data` is a **bare
    JSON array** of provider summaries — not an object wrapping a
    `providers` key. See `contracts/upstream-market-data-contract.md` §4.2.
    """

    model_config = ConfigDict(frozen=True)

    data: list[UpstreamProviderSummary] | None = None
    meta: UpstreamResponseMeta
    errors: list[UpstreamErrorDetail] = Field(default_factory=list)


class UpstreamConnectionTestResult(BaseModel):
    """Verified shape of Service 1's provider connection-test result."""

    model_config = ConfigDict(frozen=True)

    provider_id: str
    success: bool
    latency_ms: float | None = None
    started_at: str | None = None
    completed_at: str | None = None
    message: str
    request_id: str


class UpstreamConnectionTestResponse(BaseModel):
    model_config = ConfigDict(frozen=True)

    data: UpstreamConnectionTestResult | None = None
    meta: UpstreamResponseMeta
    errors: list[UpstreamErrorDetail] = Field(default_factory=list)
