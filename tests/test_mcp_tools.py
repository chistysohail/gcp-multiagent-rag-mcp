"""Unit tests for private MCP tools and JSON-RPC 2.0 server endpoints."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from mcp_server.app import app as mcp_app
from mcp_server.tools import analyze_signal, get_rtu_telemetry


def test_get_rtu_telemetry_known_pump():
    data = get_rtu_telemetry("rtu-pump-01")
    assert data["rtu_id"] == "RTU-PUMP-01"
    assert data["known_asset"] is True
    assert data["sampling_rate_hz"] == 100.0
    assert data["dominant_signal_freq_hz"] == 72.0
    assert len(data["active_alarms"]) >= 1
    assert "timestamp_utc" in data


def test_get_rtu_telemetry_unknown_deterministic():
    first = get_rtu_telemetry("RTU-FIELD-99")
    second = get_rtu_telemetry("RTU-FIELD-99")
    assert first["known_asset"] is False
    assert first["sampling_rate_hz"] == second["sampling_rate_hz"]
    assert first["dominant_signal_freq_hz"] == second["dominant_signal_freq_hz"]


def test_get_rtu_telemetry_rejects_empty():
    with pytest.raises(ValueError):
        get_rtu_telemetry("   ")


@pytest.mark.parametrize(
    ("fs", "f_sig", "expected_aliased", "expected_apparent", "expected_severity"),
    [
        (100.0, 72.0, True, 28.0, "CRITICAL_ALIASING"),
        (100.0, 128.0, True, 28.0, "CRITICAL_ALIASING"),
        (400.0, 300.0, True, 100.0, "CRITICAL_ALIASING"),
        (500.0, 240.0, False, 240.0, "MARGINAL_GUARD_BAND"),
        (500.0, 250.0, False, 250.0, "MARGINAL_GUARD_BAND"),
        (2000.0, 120.0, False, 120.0, "NOMINAL"),
    ],
)
def test_analyze_signal_math(
    fs: float,
    f_sig: float,
    expected_aliased: bool,
    expected_apparent: float,
    expected_severity: str,
):
    result = analyze_signal(fs, f_sig)
    assert result["nyquist_limit_hz"] == pytest.approx(fs / 2.0)
    assert result["is_aliased"] is expected_aliased
    assert result["apparent_freq_hz"] == pytest.approx(expected_apparent)
    assert result["severity"] == expected_severity
    assert result["recommended_min_sampling_rate_hz"] == pytest.approx(f_sig * 2.5)


def test_analyze_signal_validation():
    with pytest.raises(ValueError):
        analyze_signal(0, 50)
    with pytest.raises(ValueError):
        analyze_signal(100, -5)


def test_mcp_server_jsonrpc_endpoints():
    client = TestClient(mcp_app)

    health = client.get("/health")
    assert health.status_code == 200
    assert set(health.json()["tools"]) == {"get_rtu_telemetry", "analyze_signal"}
    assert "X-Trace-Id" in health.headers
    assert "X-Latency-Ms" in health.headers

    init_resp = client.post(
        "/mcp", json={"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}}
    )
    assert init_resp.status_code == 200
    assert init_resp.json()["result"]["serverInfo"]["name"] == "scada-dsp-mcp-server"

    list_resp = client.post(
        "/mcp", json={"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}}
    )
    assert list_resp.status_code == 200
    tool_names = [t["name"] for t in list_resp.json()["result"]["tools"]]
    assert tool_names == ["get_rtu_telemetry", "analyze_signal"]

    call_rtu = client.post(
        "/mcp",
        json={
            "jsonrpc": "2.0",
            "id": 3,
            "method": "tools/call",
            "params": {"name": "get_rtu_telemetry", "arguments": {"rtu_id": "RTU-PUMP-01"}},
        },
    )
    assert call_rtu.status_code == 200
    assert call_rtu.json()["result"]["structuredContent"]["rtu_id"] == "RTU-PUMP-01"

    call_dsp = client.post(
        "/mcp",
        json={
            "jsonrpc": "2.0",
            "id": 4,
            "method": "tools/call",
            "params": {
                "name": "analyze_signal",
                "arguments": {"sampling_rate_hz": 100, "signal_freq_hz": 72},
            },
        },
    )
    assert call_dsp.status_code == 200
    dsp = call_dsp.json()["result"]["structuredContent"]
    assert dsp["is_aliased"] is True
    assert dsp["apparent_freq_hz"] == 28.0

    bad_tool = client.post(
        "/mcp",
        json={
            "jsonrpc": "2.0",
            "id": 5,
            "method": "tools/call",
            "params": {"name": "nonexistent_tool", "arguments": {}},
        },
    )
    assert bad_tool.json()["error"]["code"] == -32601

    bad_args = client.post(
        "/mcp",
        json={
            "jsonrpc": "2.0",
            "id": 6,
            "method": "tools/call",
            "params": {
                "name": "analyze_signal",
                "arguments": {"sampling_rate_hz": -10, "signal_freq_hz": 20},
            },
        },
    )
    assert bad_args.json()["error"]["code"] == -32602
