"""Generic table-level data operations, aggregation, and profiling MCP tools."""

from typing import Any, Literal

from mcp.server.fastmcp import FastMCP

from src.mcp.tools.common import safe_tool_error
from src.relationdb.cache import InMemoryRelationDBManager
from src.relationdb.models import AggregationSpec, TableFilter


def register_table_ops_tools(mcp: FastMCP, db_manager: InMemoryRelationDBManager) -> None:
    """Register generic read-only table query, aggregation, and profiling tools."""

    @mcp.tool()
    async def get_table_stats(
        schema: str,
        table: str,
        connection_id: str | None = None,
    ) -> dict[str, Any]:
        """Return safe row count estimates, column count, and storage size stats."""
        try:
            entry = db_manager.get_active_entry(connection_id)
            stats = await entry.connector.get_table_stats(schema, table)
            return stats.model_dump(mode="json")
        except Exception as exc:
            return safe_tool_error(exc)

    @mcp.tool()
    async def count_table_rows(
        schema: str,
        table: str,
        filters: list[TableFilter] | None = None,
        connection_id: str | None = None,
    ) -> dict[str, Any]:
        """Count exact rows in a table or view, optionally filtered by column conditions."""
        try:
            entry = db_manager.get_active_entry(connection_id)
            result = await entry.connector.count_rows(schema, table, filters=filters)
            return result.model_dump(mode="json")
        except Exception as exc:
            return safe_tool_error(exc)

    @mcp.tool()
    async def preview_table(
        schema: str,
        table: str,
        limit: int = 10,
        offset: int = 0,
        columns: list[str] | None = None,
        connection_id: str | None = None,
    ) -> dict[str, Any]:
        """Return a small bounded sample of rows from a table or view."""
        try:
            entry = db_manager.get_active_entry(connection_id)
            result = await entry.connector.preview_table(
                schema,
                table,
                limit=limit,
                offset=offset,
                columns=columns,
            )
            entry.store_query_result(result)
            return result.model_dump(mode="json")
        except Exception as exc:
            return safe_tool_error(exc)

    @mcp.tool()
    async def query_table(
        schema: str,
        table: str,
        columns: list[str] | None = None,
        filters: list[TableFilter] | None = None,
        order_by: str | None = None,
        order_dir: Literal["asc", "desc"] = "asc",
        limit: int = 25,
        offset: int = 0,
        connection_id: str | None = None,
    ) -> dict[str, Any]:
        """Query a table safely using structured column selection, parameterized filters, sorting, and pagination."""
        try:
            entry = db_manager.get_active_entry(connection_id)
            result = await entry.connector.query_table(
                schema,
                table,
                columns=columns,
                filters=filters,
                order_by=order_by,
                order_dir=order_dir,
                limit=limit,
                offset=offset,
            )
            entry.store_query_result(result)
            return result.model_dump(mode="json")
        except Exception as exc:
            return safe_tool_error(exc)

    @mcp.tool()
    async def aggregate_table(
        schema: str,
        table: str,
        group_by: list[str] | None = None,
        aggregations: list[AggregationSpec] | None = None,
        filters: list[TableFilter] | None = None,
        order_by: str | None = None,
        order_dir: Literal["asc", "desc"] = "desc",
        limit: int = 100,
        connection_id: str | None = None,
    ) -> dict[str, Any]:
        """Run a safe dialect-neutral GROUP BY and aggregate calculation (count, count_distinct, sum, avg, min, max)."""
        try:
            entry = db_manager.get_active_entry(connection_id)
            result = await entry.connector.aggregate_table(
                schema,
                table,
                group_by=group_by,
                aggregations=aggregations,
                filters=filters,
                order_by=order_by,
                order_dir=order_dir,
                limit=limit,
            )
            entry.store_query_result(result)
            return result.model_dump(mode="json")
        except Exception as exc:
            return safe_tool_error(exc)

    @mcp.tool()
    async def profile_table(
        schema: str,
        table: str,
        sample_size: int = 1000,
        connection_id: str | None = None,
    ) -> dict[str, Any]:
        """Return bounded column profiling metrics (nulls, distinct counts, min/max, hints)."""
        try:
            entry = db_manager.get_active_entry(connection_id)
            profile = await entry.connector.profile_table(schema, table, sample_size=sample_size)
            return profile.model_dump(mode="json")
        except Exception as exc:
            return safe_tool_error(exc)

    @mcp.tool()
    async def get_column_distinct_values(
        schema: str,
        table: str,
        column: str,
        limit: int = 25,
        include_nulls: bool = True,
        connection_id: str | None = None,
    ) -> dict[str, Any]:
        """Return top distinct values and row frequencies for a column before filtering or grouping."""
        try:
            entry = db_manager.get_active_entry(connection_id)
            result = await entry.connector.get_column_distinct_values(
                schema,
                table,
                column,
                limit=limit,
                include_nulls=include_nulls,
            )
            return result.model_dump(mode="json")
        except Exception as exc:
            return safe_tool_error(exc)

    @mcp.tool()
    async def get_column_stats(
        schema: str,
        table: str,
        column: str,
        connection_id: str | None = None,
    ) -> dict[str, Any]:
        """Compute exact column statistics (nulls, distinct count, min/max, avg/sum if numeric)."""
        try:
            entry = db_manager.get_active_entry(connection_id)
            result = await entry.connector.get_column_stats(schema, table, column)
            return result.model_dump(mode="json")
        except Exception as exc:
            return safe_tool_error(exc)
