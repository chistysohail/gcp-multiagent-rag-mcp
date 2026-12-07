"""Private Cloud Run MCP Tool Server exposing SCADA telemetry & DSP tools over JSON-RPC 2.0."""

from __future__ import annotations

import json
from typing import Any

from fastapi import FastAPI
from opentelemetry import trace
from pydantic import BaseModel, Field

from mcp_server.telemetry import setup_telemetry, structured_logging_middleware
from mcp_server.tools import MCP_TOOL_DEFINITIONS, analyze_signal, get_rtu_telemetry

app = FastAPI(
    title="Industrial SCADA & DSP Private MCP Server",
    version="1.0.0",
    description=(
        "Private Model Context Protocol (MCP) JSON-RPC 2.0 server exposing "
        "get_rtu_telemetry and analyze_signal tools for authenticated IAM callers."
    ),
)

setup_telemetry(app, service_name="scada-mcp-server")
app.middleware("http")(structured_logging_middleware)

tracer = trace.get_tracer("scada.mcp_server")


class JsonRpcRequest(BaseModel):
    jsonrpc: str = Field(default="2.0")
    id: str | int | None = None
    method: str
    params: dict[str, Any] = Field(default_factory=dict)


@app.get("/health")
async def health() -> dict[str, Any]:
    return {
        "status": "ok",
        "service": "scada-mcp-server",
        "protocol": "mcp-jsonrpc-2.0",
        "tools": [t["name"] for t in MCP_TOOL_DEFINITIONS],
    }


@app.get("/tools")
async def list_tools_rest() -> dict[str, Any]:
    return {"tools": MCP_TOOL_DEFINITIONS}


@app.post("/mcp")
async def mcp_rpc_endpoint(request: JsonRpcRequest) -> dict[str, Any]:
    """Handle MCP JSON-RPC 2.0 methods: initialize, tools/list, and tools/call."""
    with tracer.start_as_current_span(f"mcp.{request.method}") as span:
        span.set_attribute("mcp.method", request.method)

        if request.method == "initialize":
            return {
                "jsonrpc": "2.0",
                "id": request.id,
                "result": {
                    "protocolVersion": "2024-11-05",
                    "serverInfo": {"name": "scada-dsp-mcp-server", "version": "1.0.0"},
                    "capabilities": {"tools": {}},
                },
            }

        if request.method == "tools/list":
            return {
                "jsonrpc": "2.0",
                "id": request.id,
                "result": {"tools": MCP_TOOL_DEFINITIONS},
            }

        if request.method == "tools/call":
            tool_name = request.params.get("name")
            arguments = request.params.get("arguments", {}) or {}
            span.set_attribute("mcp.tool.name", str(tool_name))

            try:
                if tool_name == "get_rtu_telemetry":
                    if "rtu_id" not in arguments:
                        raise ValueError("Missing required argument: rtu_id")
                    result = get_rtu_telemetry(str(arguments["rtu_id"]))
                elif tool_name == "analyze_signal":
                    if "sampling_rate_hz" not in arguments or "signal_freq_hz" not in arguments:
                        raise ValueError(
                            "Missing required arguments: sampling_rate_hz and signal_freq_hz"
                        )
                    result = analyze_signal(
                        sampling_rate_hz=float(arguments["sampling_rate_hz"]),
                        signal_freq_hz=float(arguments["signal_freq_hz"]),
                    )
                else:
                    return {
                        "jsonrpc": "2.0",
                        "id": request.id,
                        "error": {
                            "code": -32601,
                            "message": f"Unknown tool: {tool_name}",
                        },
                    }

                return {
                    "jsonrpc": "2.0",
                    "id": request.id,
                    "result": {
                        "content": [{"type": "text", "text": json.dumps(result)}],
                        "structuredContent": result,
                        "isError": False,
                    },
                }
            except (ValueError, TypeError) as exc:
                span.set_attribute("mcp.tool.error", str(exc))
                return {
                    "jsonrpc": "2.0",
                    "id": request.id,
                    "error": {
                        "code": -32602,
                        "message": f"Invalid tool parameters: {exc}",
                    },
                }

        return {
            "jsonrpc": "2.0",
            "id": request.id,
            "error": {
                "code": -32601,
                "message": f"Method not found: {request.method}",
            },
        }
