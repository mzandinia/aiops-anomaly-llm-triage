"""OpenTelemetry + Prometheus for Project 1 AIOps service."""
from __future__ import annotations

import os
import time
from contextlib import contextmanager
from typing import Generator, Optional

from prometheus_client import Counter, Histogram, Gauge, generate_latest, CONTENT_TYPE_LATEST

ANOMALIES_DETECTED = Gauge(
    "anomalies_detected_current",
    "Anomalies in latest detection run",
)
TRIAGE_REQUESTS = Counter(
    "triage_requests_total",
    "Triage API calls",
    ["mode"],
)
DETECTION_LATENCY = Histogram(
    "detection_latency_seconds",
    "Anomaly detection latency",
    buckets=(0.01, 0.05, 0.1, 0.5, 1.0, 5.0),
)
HTTP_REQUESTS = Counter(
    "http_requests_total",
    "HTTP requests",
    ["method", "endpoint", "status"],
)

_tracer = None


def init_observability(service_name: str = "aiops-anomaly-triage") -> dict:
    global _tracer
    status = {"prometheus": True, "otel_tracing": False}
    if os.getenv("OTEL_ENABLED", "").lower() in ("1", "true", "yes"):
        try:
            from opentelemetry import trace
            from opentelemetry.sdk.trace import TracerProvider
            from opentelemetry.sdk.resources import Resource
            from opentelemetry.exporter.otlp.proto.grpc.trace_exporter import OTLPSpanExporter
            from opentelemetry.sdk.trace.export import BatchSpanProcessor

            provider = TracerProvider(resource=Resource.create({"service.name": service_name}))
            endpoint = os.getenv("OTEL_EXPORTER_OTLP_ENDPOINT", "http://localhost:4317")
            provider.add_span_processor(
                BatchSpanProcessor(OTLPSpanExporter(endpoint=endpoint, insecure=True))
            )
            trace.set_tracer_provider(provider)
            _tracer = trace.get_tracer(service_name)
            status["otel_tracing"] = True
        except ImportError:
            pass
    return status


def prometheus_metrics() -> tuple[bytes, str]:
    return generate_latest(), CONTENT_TYPE_LATEST


def record_http(method: str, endpoint: str, status: int) -> None:
    HTTP_REQUESTS.labels(method=method, endpoint=endpoint, status=str(status)).inc()


@contextmanager
def span(name: str, attributes: Optional[dict] = None) -> Generator[None, None, None]:
    start = time.perf_counter()
    if _tracer is None:
        yield
        return
    with _tracer.start_as_current_span(name) as s:
        if attributes:
            for k, v in attributes.items():
                s.set_attribute(k, str(v))
        try:
            yield
        finally:
            s.set_attribute("duration_ms", (time.perf_counter() - start) * 1000)
