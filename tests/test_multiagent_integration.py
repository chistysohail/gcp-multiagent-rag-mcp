"""End-to-end integration tests wiring the LangGraph RAG API to the private MCP Server."""

from __future__ import annotations

from unittest.mock import patch

import httpx
import pytest
from fastapi.testclient import TestClient

from mcp_server.app import app as mcp_app
from rag_api.app import create_app
from rag_api.config import Settings
from rag_api.mcp_client import MCPClient


@pytest.fixture()
def integrated_client() -> TestClient:
    """Create a RAG API TestClient wired directly to the private MCP FastAPI app over ASGI."""
    settings = Settings(
        llm_backend="offline",
        vector_store_backend="memory",
        mcp_server_url="http://mcp-internal.local",
        mcp_auth_mode="none",
        otel_exporter_mode="none",
    )
    asgi_mcp_client = MCPClient(
        base_url="http://mcp-internal.local",
        auth_mode="none",
        transport=httpx.ASGITransport(app=mcp_app),
    )
    rag_app = create_app(settings=settings, mcp_client=asgi_mcp_client)
    with TestClient(rag_app) as client:
        yield client


def test_health_and_docs_endpoints(integrated_client: TestClient):
    health = integrated_client.get("/health")
    assert health.status_code == 200
    body = health.json()
    assert body["status"] == "ok"
    assert body["indexed_chunks"] >= 20

    docs = integrated_client.get("/api/v1/docs")
    assert docs.status_code == 200
    assert docs.json()["document_count"] == 8


def test_rag_only_query_skips_mcp_tools(integrated_client: TestClient):
    resp = integrated_client.post(
        "/api/v1/query",
        json={"question": "How do Hann and Flat-Top windows reduce FFT spectral leakage?"},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["route"] == ["router_agent", "rag_retriever_agent", "synthesizer_agent"]
    assert data["mcp_tool_calls"] == []
    assert data["telemetry"] is None
    assert data["dsp_analysis"] is None
    assert any(
        c["source_file"] == "03_fft_spectral_analysis_vibration.md" for c in data["citations"]
    )
    assert data["latency_ms"] >= 0


def test_multiagent_rtu_telemetry_and_aliasing_chain(integrated_client: TestClient):
    """Verify query referencing RTU-PUMP-01 chains get_rtu_telemetry -> analyze_signal via MCP."""
    resp = integrated_client.post(
        "/api/v1/query",
        json={
            "question": (
                "Troubleshoot the active vibration alarm on RTU-PUMP-01 and check if "
                "the sensor sampling rate is causing Nyquist aliasing."
            )
        },
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["route"] == [
        "router_agent",
        "rag_retriever_agent",
        "mcp_tool_agent",
        "synthesizer_agent",
    ]
    tool_names = [call["tool"] for call in data["mcp_tool_calls"]]
    assert tool_names == ["get_rtu_telemetry", "analyze_signal"]
    assert all(call["status"] == "ok" for call in data["mcp_tool_calls"])
    assert data["telemetry"]["rtu_id"] == "RTU-PUMP-01"
    assert data["dsp_analysis"]["nyquist_limit_hz"] == 50.0
    assert data["dsp_analysis"]["is_aliased"] is True
    assert data["dsp_analysis"]["apparent_freq_hz"] == 28.0
    assert "ALIASING DETECTED" in data["answer"]


def test_direct_dsp_query_without_rtu(integrated_client: TestClient):
    resp = integrated_client.post(
        "/api/v1/query",
        json={
            "question": (
                "Analyze a signal frequency of 300 Hz captured at a sampling rate of 400 Hz "
                "and recommend an anti-aliasing filter cutoff."
            )
        },
    )
    assert resp.status_code == 200
    data = resp.json()
    assert [call["tool"] for call in data["mcp_tool_calls"]] == ["analyze_signal"]
    assert data["dsp_analysis"]["nyquist_limit_hz"] == 200.0
    assert data["dsp_analysis"]["is_aliased"] is True
    assert data["dsp_analysis"]["apparent_freq_hz"] == 100.0


def test_mcp_client_oidc_auth_header_injection():
    client = MCPClient(base_url="https://scada-mcp-server-xyz.a.run.app", auth_mode="oidc")
    with patch("google.oauth2.id_token.fetch_id_token", return_value="fake-oidc-jwt") as mock_tok:
        headers = client._build_auth_headers()
    assert headers == {"Authorization": "Bearer fake-oidc-jwt"}
    mock_tok.assert_called_once()
    assert mock_tok.call_args.args[1] == "https://scada-mcp-server-xyz.a.run.app"


def test_graceful_degradation_when_mcp_unreachable():
    settings = Settings(
        llm_backend="offline",
        vector_store_backend="memory",
        mcp_server_url="http://127.0.0.1:19999",
        mcp_auth_mode="none",
        mcp_timeout_seconds=0.5,
    )
    rag_app = create_app(settings=settings)
    with TestClient(rag_app) as client:
        resp = client.post(
            "/api/v1/query",
            json={"question": "Inspect RTU-PUMP-01 vibration alarm and Nyquist rules"},
        )
    assert resp.status_code == 200
    data = resp.json()
    assert len(data["mcp_errors"]) >= 1
    assert len(data["citations"]) >= 1
