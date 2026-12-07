"""Authenticated service-to-service MCP JSON-RPC 2.0 HTTP client for Cloud Run."""

from __future__ import annotations

import logging
import uuid
from typing import Any

import httpx

logger = logging.getLogger("scada.rag_api.mcp_client")


class MCPClientError(RuntimeError):
    """Raised when an MCP server invocation fails or returns a JSON-RPC error."""


class MCPClient:
    """Calls the private Cloud Run MCP server using Google OIDC ID tokens when enabled."""

    def __init__(
        self,
        base_url: str,
        auth_mode: str = "oidc",
        timeout_seconds: float = 15.0,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.auth_mode = auth_mode.lower()
        self.timeout_seconds = timeout_seconds
        self.transport = transport

    def _build_auth_headers(self) -> dict[str, str]:
        if self.auth_mode != "oidc":
            return {}

        from google.auth.transport.requests import Request
        from google.oauth2 import id_token

        token = id_token.fetch_id_token(Request(), self.base_url)
        return {"Authorization": f"Bearer {token}"}

    async def _rpc(self, method: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
        payload = {
            "jsonrpc": "2.0",
            "id": str(uuid.uuid4()),
            "method": method,
            "params": params or {},
        }
        headers = {"Content-Type": "application/json", **self._build_auth_headers()}

        async with httpx.AsyncClient(
            base_url=self.base_url,
            timeout=self.timeout_seconds,
            transport=self.transport,
        ) as client:
            response = await client.post("/mcp", json=payload, headers=headers)
            response.raise_for_status()
            body = response.json()

        if "error" in body and body["error"] is not None:
            err = body["error"]
            raise MCPClientError(f"MCP error {err.get('code')}: {err.get('message')}")

        return body.get("result", {})

    async def list_tools(self) -> list[dict[str, Any]]:
        result = await self._rpc("tools/list")
        return list(result.get("tools", []))

    async def call_tool(self, name: str, arguments: dict[str, Any]) -> dict[str, Any]:
        result = await self._rpc("tools/call", {"name": name, "arguments": arguments})
        if result.get("structuredContent") is not None:
            return dict(result["structuredContent"])
        return result

    async def get_rtu_telemetry(self, rtu_id: str) -> dict[str, Any]:
        return await self.call_tool("get_rtu_telemetry", {"rtu_id": rtu_id})

    async def analyze_signal(
        self, sampling_rate_hz: float, signal_freq_hz: float
    ) -> dict[str, Any]:
        return await self.call_tool(
            "analyze_signal",
            {"sampling_rate_hz": sampling_rate_hz, "signal_freq_hz": signal_freq_hz},
        )
