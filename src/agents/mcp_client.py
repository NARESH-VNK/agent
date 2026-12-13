"""MCP tool bridge connecting LangGraph agents to the port-2000 MCP server."""

import asyncio
import json
import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any
from urllib.parse import urlparse

from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client
from mcp.server.fastmcp import FastMCP

from src.config import settings
from src.mcp.server import mcp_server

logger = logging.getLogger(__name__)


def _parse_mcp_call_result(result: Any) -> dict[str, Any]:
    if hasattr(result, "structuredContent") and isinstance(result.structuredContent, dict):
        return result.structuredContent
    if hasattr(result, "content") and result.content:
        first = result.content[0]
        text = getattr(first, "text", None)
        if isinstance(text, str):
            return json.loads(text)
    if isinstance(result, tuple) and len(result) == 2 and isinstance(result[1], dict):
        return result[1]
    blocks = result[0] if isinstance(result, tuple) else result
    if blocks:
        text = getattr(blocks[0], "text", None)
        if isinstance(text, str):
            return json.loads(text)
    return {}


async def _is_tcp_reachable(url: str, timeout: float = 0.25) -> bool:
    parsed = urlparse(url)
    host = parsed.hostname or "127.0.0.1"
    port = parsed.port or 2000
    try:
        _, writer = await asyncio.wait_for(asyncio.open_connection(host, port), timeout=timeout)
        writer.close()
        await writer.wait_closed()
        return True
    except Exception:
        return False


class MCPToolBridge:
    """Calls generic database tools on the separate MCP server (port 2000)."""

    def __init__(
        self,
        *,
        mcp_url: str | None = None,
        inprocess_server: FastMCP | None = None,
        prefer_inprocess: bool = False,
    ) -> None:
        self._mcp_url = mcp_url or f"http://127.0.0.1:{settings.MCP_PORT}{settings.MCP_PATH}"
        self._inprocess = inprocess_server or mcp_server
        self._prefer_inprocess = prefer_inprocess
        self._session: ClientSession | None = None

    @asynccontextmanager
    async def session(self) -> AsyncIterator["MCPToolBridge"]:
        """Use Streamable HTTP MCP on port 2000 when reachable; otherwise use in-process FastMCP."""
        if not self._prefer_inprocess and await _is_tcp_reachable(self._mcp_url):
            async with streamable_http_client(
                self._mcp_url,
                terminate_on_close=False,
            ) as (read_stream, write_stream, _):
                async with ClientSession(read_stream, write_stream) as client_session:
                    await client_session.initialize()
                    self._session = client_session
                    try:
                        yield self
                    finally:
                        self._session = None
            return

        logger.debug("Using in-process FastMCP server bridge.")
        self._session = None
        yield self

    async def call_tool(self, tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
        """Invoke a named MCP tool with typed arguments and return parsed JSON dict."""
        args = arguments or {}
        if self._session is not None:
            result = await self._session.call_tool(tool_name, args)
            return _parse_mcp_call_result(result)

        raw = await self._inprocess.call_tool(tool_name, args)
        return _parse_mcp_call_result(raw)
