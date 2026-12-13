"""AST-validated read-only SQL execution, explain, and result retrieval MCP tools."""

from typing import Any

from mcp.server.fastmcp import FastMCP

from src.config import settings
from src.core.exceptions import NotFoundError, SQLSafetyError
from src.mcp.tools.common import safe_tool_error
from src.relationdb.cache import InMemoryRelationDBManager


def register_sql_tools(mcp: FastMCP, db_manager: InMemoryRelationDBManager) -> None:
    """Register SQL validation, explain, and read-only execution tools on the MCP server."""

    @mcp.tool()
    async def validate_sql(
        sql: str,
        connection_id: str | None = None,
    ) -> dict[str, Any]:
        """Validate SQL syntax, read-only policy, and referenced tables without executing."""
        try:
            validation = await db_manager.validate_sql(sql, connection_id=connection_id)
            return validation.model_dump(mode="json")
        except Exception as exc:
            return safe_tool_error(exc)

    @mcp.tool()
    async def explain_query(
        sql: str,
        connection_id: str | None = None,
    ) -> dict[str, Any]:
        """Validate SQL and return the read-only database query execution plan."""
        try:
            entry = db_manager.get_active_entry(connection_id)
            validation = await db_manager.validate_sql(sql, connection_id=connection_id)
            if not validation.is_valid:
                raise SQLSafetyError("; ".join(validation.errors))
            plan = await entry.connector.explain_query(
                validation.normalized_sql or sql,
                timeout_seconds=settings.QUERY_TIMEOUT_SECONDS,
            )
            return plan.model_dump(mode="json")
        except Exception as exc:
            return safe_tool_error(exc)

    @mcp.tool()
    async def execute_readonly_sql(
        sql: str,
        max_rows: int = 100,
        connection_id: str | None = None,
    ) -> dict[str, Any]:
        """Validate SQL via AST policy and execute a bounded read-only query."""
        try:
            entry = db_manager.get_active_entry(connection_id)
            validation = await db_manager.validate_sql(sql, connection_id=connection_id)
            if not validation.is_valid:
                raise SQLSafetyError("; ".join(validation.errors))

            bounded_rows = max(1, min(max_rows, settings.MAX_RESULT_ROWS))
            result = await entry.connector.execute_readonly_query(
                validation.normalized_sql or sql,
                max_rows=bounded_rows,
                timeout_seconds=settings.QUERY_TIMEOUT_SECONDS,
                max_bytes=settings.MAX_RESULT_BYTES,
            )
            entry.store_query_result(result)
            return result.model_dump(mode="json")
        except Exception as exc:
            return safe_tool_error(exc)

    @mcp.tool()
    async def get_query_results(
        query_id: str,
        connection_id: str | None = None,
    ) -> dict[str, Any]:
        """Retrieve a previously executed bounded query result from memory by query_id."""
        try:
            entry = db_manager.get_active_entry(connection_id)
            result = entry.query_results.get(query_id)
            if result is None:
                raise NotFoundError(f"Query result '{query_id}' was not found in memory.")
            return result.model_dump(mode="json")
        except Exception as exc:
            return safe_tool_error(exc)
