"""Connection status, health, overview, and schema refresh MCP tools."""

from typing import Any

from mcp.server.fastmcp import FastMCP

from src.mcp.tools.common import safe_tool_error
from src.relationdb.cache import InMemoryRelationDBManager


def register_connection_tools(mcp: FastMCP, db_manager: InMemoryRelationDBManager) -> None:
    """Register connection lifecycle and overview tools on the MCP server."""

    @mcp.tool()
    async def get_connection_status() -> dict[str, Any]:
        """Return safe status of the active in-memory cached database connection."""
        summary = db_manager.get_status()
        if summary is None:
            return {
                "connected": False,
                "message": "No relational database connection is currently cached in memory.",
            }
        return {"connected": True, "connection": summary.model_dump(mode="json")}

    @mcp.tool()
    async def test_connection(connection_id: str | None = None) -> dict[str, Any]:
        """Verify live connectivity and read-only access for the cached connection."""
        try:
            health = await db_manager.test_active(connection_id)
            return health.model_dump(mode="json")
        except Exception as exc:
            return safe_tool_error(exc)

    @mcp.tool()
    async def get_database_overview(connection_id: str | None = None) -> dict[str, Any]:
        """Summarize database variant, SQL dialect, version, visible schemas, and object counts."""
        try:
            entry = db_manager.get_active_entry(connection_id)
            overview = await entry.connector.get_database_overview()
            return overview.model_dump(mode="json")
        except Exception as exc:
            return safe_tool_error(exc)

    @mcp.tool()
    async def refresh_schema(connection_id: str | None = None) -> dict[str, Any]:
        """Refresh the in-memory schema catalog and report added or removed tables."""
        try:
            diff = await db_manager.refresh_active_catalog_with_diff(connection_id)
            return diff.model_dump(mode="json")
        except Exception as exc:
            return safe_tool_error(exc)
