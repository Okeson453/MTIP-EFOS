"""Prometheus metrics registry."""

from __future__ import annotations

from prometheus_client import CONTENT_TYPE_LATEST, Counter, Gauge, Histogram, generate_latest

REQUEST_COUNT = Counter(
    "mtip_http_requests_total",
    "HTTP requests processed by the API.",
    ["method", "path", "status"],
)
REQUEST_LATENCY = Histogram(
    "mtip_http_request_duration_seconds",
    "HTTP request latency in seconds.",
    ["method", "path"],
    buckets=(0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0),
)
DEPENDENCY_UP = Gauge(
    "mtip_dependency_up",
    "Dependency readiness (1 = up, 0 = down).",
    ["dependency"],
)
EVENTS_PUBLISHED = Counter(
    "mtip_events_published_total",
    "Events published to the bus.",
    ["event_type"],
)
EVENTS_FAILED = Counter(
    "mtip_events_failed_total",
    "Event publish or consume failures.",
    ["event_type", "reason"],
)
EVENTS_DLQ = Counter(
    "mtip_events_dlq_total",
    "Events routed to the dead-letter queue.",
    ["event_type"],
)
AUDIT_EVENTS = Counter(
    "mtip_audit_events_total",
    "Audit events recorded.",
    ["action"],
)
PROVIDER_REQUESTS = Counter(
    "mtip_provider_requests_total",
    "Outbound provider HTTP/RPC requests.",
    ["provider", "outcome"],
)
PROVIDER_LATENCY = Histogram(
    "mtip_provider_request_duration_seconds",
    "Outbound provider HTTP/RPC latency in seconds.",
    ["provider", "kind"],
    buckets=(0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0, 10.0),
)
EXECUTION_LATENCY = Histogram(
    "mtip_execution_stage_duration_seconds",
    "Quote, simulation, and confirmation latency in seconds.",
    ["stage", "chain"],
    buckets=(0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0, 10.0, 30.0),
)
PROVIDER_CIRCUIT = Gauge(
    "mtip_provider_circuit_open",
    "Circuit breaker state (1 = open).",
    ["provider"],
)
INGESTION_RECORDS = Counter(
    "mtip_ingestion_records_total",
    "Records persisted by the ingestion worker.",
    ["entity"],
)
MARKET_DATA_RELIABLE = Gauge(
    "mtip_market_data_reliable",
    "1 when market-data integrity checks pass.",
)
NEW_TRADES_ELIGIBLE = Gauge(
    "mtip_new_trades_eligible",
    "1 when new trades are allowed by the data-integrity gate.",
)
SPECIALIST_LATENCY = Histogram(
    "mtip_specialist_duration_seconds",
    "Specialist processing latency in seconds.",
    ["component"],
    buckets=(0.01, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0, 15.0),
)
SPECIALIST_ERRORS = Counter(
    "mtip_specialist_errors_total",
    "Specialist processing failures.",
    ["component"],
)
SPECIALIST_OUTPUTS = Counter(
    "mtip_specialist_outputs_total",
    "Specialist outputs persisted.",
    ["component"],
)


def metrics_payload() -> tuple[bytes, str]:
    return generate_latest(), CONTENT_TYPE_LATEST
