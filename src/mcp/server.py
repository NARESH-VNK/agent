"""Separate MCP server exposing generic relational database tools on port 2000."""

import asyncio
import logging

from mcp.server.fastmcp import FastMCP
from starlette.requests import Request
from starlette.responses import JSONResponse

from src.config import settings
from src.core.logging import configure_logging
from src.mcp.tools.connection_tools import register_connection_tools
from src.mcp.tools.schema_tools import register_schema_tools
from src.mcp.tools.sql_tools import register_sql_tools
from src.mcp.tools.table_ops_tools import register_table_ops_tools
from src.relationdb.cache import InMemoryRelationDBManager, relationdb_manager

logger = logging.getLogger(__name__)


def create_mcp_server(manager: InMemoryRelationDBManager | None = None) -> FastMCP:
    """Build and configure the FastMCP server bound to the shared in-memory manager."""
    db_manager = manager or relationdb_manager

    mcp = FastMCP(
        name="DataPilot Relational DB MCP",
        instructions=(
            "Generic, schema-agnostic read-only relational database MCP server supporting "
            "Supabase, PostgreSQL, and Microsoft SQL Server via the active in-memory connection."
        ),
        host=settings.MCP_HOST,
        port=settings.MCP_PORT,
        streamable_http_path=settings.MCP_PATH,
        stateless_http=True,
        json_response=True,
        log_level=settings.LOG_LEVEL.upper(),  # type: ignore[arg-type]
    )

    register_connection_tools(mcp, db_manager)
    register_schema_tools(mcp, db_manager)
    register_table_ops_tools(mcp, db_manager)
    register_sql_tools(mcp, db_manager)

    @mcp.custom_route("/health", methods=["GET"])
    async def mcp_health(_request: Request) -> JSONResponse:
        status_summary = db_manager.get_status()
        tools = await mcp.list_tools()
        return JSONResponse(
            {
                "status": "ok",
                "server": "datapilot-relationdb-mcp",
                "port": settings.MCP_PORT,
                "mcp_path": settings.MCP_PATH,
                "tool_count": len(tools),
                "connection_cached": status_summary is not None,
                "variant": status_summary.variant.value if status_summary else None,
            }
        )

    return mcp


mcp_server = create_mcp_server()


async def _run_standalone() -> None:
    if settings.DEFAULT_CONNECTION_URL and settings.DEFAULT_CONNECTION_URL.strip():
        try:
            await relationdb_manager.connect_and_cache(settings.DEFAULT_CONNECTION_URL.strip())
            logger.info("Preloaded DEFAULT_CONNECTION_URL into memory for MCP server.")
        except Exception as exc:
            logger.warning("Failed to preload DEFAULT_CONNECTION_URL (%s).", type(exc).__name__)
    try:
        await mcp_server.run_streamable_http_async()
    finally:
        await relationdb_manager.disconnect()


if __name__ == "__main__":
    configure_logging(settings.LOG_LEVEL)
    asyncio.run(_run_standalone())
