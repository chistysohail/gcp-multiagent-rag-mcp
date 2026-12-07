"""OpenTelemetry instrumentation & structured JSON logging for Cloud Trace/Logging."""

from __future__ import annotations

import json
import logging
import os
import time
from collections.abc import Callable
from typing import Any

from fastapi import FastAPI, Request, Response
from opentelemetry import trace
from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import (
    BatchSpanProcessor,
    ConsoleSpanExporter,
    SimpleSpanProcessor,
)

logger = logging.getLogger("scada.mcp_server")


def setup_telemetry(app: FastAPI, service_name: str = "scada-mcp-server") -> None:
    """Configure OpenTelemetry tracing (GCP Cloud Trace, console, or noop)."""
    exporter_mode = os.getenv("OTEL_EXPORTER_MODE", "none").lower()
    resource = Resource.create({"service.name": service_name})
    provider = TracerProvider(resource=resource)

    if exporter_mode == "gcp":
        try:
            from opentelemetry.exporter.cloud_trace import CloudTraceSpanExporter

            project_id = os.getenv("GCP_PROJECT_ID")
            exporter = CloudTraceSpanExporter(project_id=project_id)
            provider.add_span_processor(BatchSpanProcessor(exporter))
        except Exception as exc:  # pragma: no cover - defensive fallback in cloud
            logger.warning("Failed to initialize CloudTraceSpanExporter: %s", exc)
    elif exporter_mode == "console":
        provider.add_span_processor(SimpleSpanProcessor(ConsoleSpanExporter()))

    trace.set_tracer_provider(provider)
    FastAPIInstrumentor.instrument_app(app, tracer_provider=provider)


def get_current_trace_id() -> str:
    """Return hex trace_id for the active OpenTelemetry span, if any."""
    span = trace.get_current_span()
    ctx = span.get_span_context() if span else None
    if ctx and ctx.is_valid:
        return format(ctx.trace_id, "032x")
    return "0" * 32


async def structured_logging_middleware(
    request: Request, call_next: Callable[..., Any]
) -> Response:
    """Emit Cloud Logging friendly JSON access logs with trace correlation and latency."""
    start = time.perf_counter()
    response = await call_next(request)
    latency_ms = round((time.perf_counter() - start) * 1000.0, 2)
    trace_id = get_current_trace_id()
    project_id = os.getenv("GCP_PROJECT_ID", "project-05778878-b8ca-4804-b1f")

    log_payload = {
        "severity": "INFO" if response.status_code < 400 else "ERROR",
        "service": "scada-mcp-server",
        "method": request.method,
        "path": request.url.path,
        "status_code": response.status_code,
        "latency_ms": latency_ms,
        "trace_id": trace_id,
        "logging.googleapis.com/trace": f"projects/{project_id}/traces/{trace_id}",
    }
    print(json.dumps(log_payload), flush=True)
    response.headers["X-Trace-Id"] = trace_id
    response.headers["X-Latency-Ms"] = str(latency_ms)
    return response
