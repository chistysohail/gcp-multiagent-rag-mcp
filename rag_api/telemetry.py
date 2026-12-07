"""OpenTelemetry tracing (Cloud Trace) + HTTPX propagation + structured JSON logging."""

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
from opentelemetry.instrumentation.httpx import HTTPXClientInstrumentor
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import (
    BatchSpanProcessor,
    ConsoleSpanExporter,
    SimpleSpanProcessor,
)

logger = logging.getLogger("scada.rag_api.telemetry")


def setup_telemetry(
    app: FastAPI,
    service_name: str = "scada-rag-api",
    exporter_mode: str | None = None,
    gcp_project_id: str | None = None,
) -> None:
    """Instrument FastAPI and outgoing HTTPX calls with OpenTelemetry -> GCP Cloud Trace."""
    mode = (exporter_mode or os.getenv("OTEL_EXPORTER_MODE", "none")).lower()
    resource = Resource.create({"service.name": service_name})
    provider = TracerProvider(resource=resource)

    if mode == "gcp":
        try:
            from opentelemetry.exporter.cloud_trace import CloudTraceSpanExporter

            exporter = CloudTraceSpanExporter(
                project_id=gcp_project_id or os.getenv("GCP_PROJECT_ID")
            )
            provider.add_span_processor(BatchSpanProcessor(exporter))
        except Exception as exc:  # pragma: no cover - defensive fallback
            logger.warning("CloudTraceSpanExporter initialization failed: %s", exc)
    elif mode == "console":
        provider.add_span_processor(SimpleSpanProcessor(ConsoleSpanExporter()))

    trace.set_tracer_provider(provider)
    FastAPIInstrumentor.instrument_app(app, tracer_provider=provider)
    if not HTTPXClientInstrumentor().is_instrumented_by_opentelemetry:
        HTTPXClientInstrumentor().instrument(tracer_provider=provider)


def get_current_trace_id() -> str:
    span = trace.get_current_span()
    ctx = span.get_span_context() if span else None
    if ctx and ctx.is_valid:
        return format(ctx.trace_id, "032x")
    return "0" * 32


async def structured_logging_middleware(
    request: Request, call_next: Callable[..., Any]
) -> Response:
    start = time.perf_counter()
    response = await call_next(request)
    latency_ms = round((time.perf_counter() - start) * 1000.0, 2)
    trace_id = get_current_trace_id()
    project_id = os.getenv("GCP_PROJECT_ID", "project-05778878-b8ca-4804-b1f")

    log_entry = {
        "severity": "INFO" if response.status_code < 400 else "ERROR",
        "service": "scada-rag-api",
        "method": request.method,
        "path": request.url.path,
        "status_code": response.status_code,
        "latency_ms": latency_ms,
        "trace_id": trace_id,
        "logging.googleapis.com/trace": f"projects/{project_id}/traces/{trace_id}",
    }
    print(json.dumps(log_entry), flush=True)
    response.headers["X-Trace-Id"] = trace_id
    response.headers["X-Latency-Ms"] = str(latency_ms)
    return response
