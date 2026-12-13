"""Generic schema discovery, constraint, search, and relationship MCP tools."""

from typing import Any

from mcp.server.fastmcp import FastMCP

from src.mcp.tools.common import safe_tool_error
from src.relationdb.cache import InMemoryRelationDBManager


def register_schema_tools(mcp: FastMCP, db_manager: InMemoryRelationDBManager) -> None:
    """Register provider-neutral schema and relationship tools on the MCP server."""

    @mcp.tool()
    async def list_schemas(connection_id: str | None = None) -> dict[str, Any]:
        """List accessible user schemas in the connected relational database."""
        try:
            entry = db_manager.get_active_entry(connection_id)
            schemas = await entry.connector.list_schemas()
            return {"schemas": [s.model_dump(mode="json") for s in schemas]}
        except Exception as exc:
            return safe_tool_error(exc)

    @mcp.tool()
    async def list_tables(
        schema: str | None = None,
        include_views: bool = True,
        connection_id: str | None = None,
    ) -> dict[str, Any]:
        """List tables and optionally views in a specific schema or across all schemas."""
        try:
            entry = db_manager.get_active_entry(connection_id)
            tables = await entry.connector.list_tables(schema=schema, include_views=include_views)
            return {"tables": [t.model_dump(mode="json") for t in tables], "count": len(tables)}
        except Exception as exc:
            return safe_tool_error(exc)

    @mcp.tool()
    async def describe_table(
        schema: str,
        table: str,
        connection_id: str | None = None,
    ) -> dict[str, Any]:
        """Return columns, data types, nullability, defaults, keys, constraints, and indexes."""
        try:
            entry = db_manager.get_active_entry(connection_id)
            desc = await entry.connector.describe_table(schema, table)
            return desc.model_dump(mode="json")
        except Exception as exc:
            return safe_tool_error(exc)

    @mcp.tool()
    async def get_primary_keys(
        schema: str,
        table: str,
        connection_id: str | None = None,
    ) -> dict[str, Any]:
        """Return primary key columns and constraint names for a table."""
        try:
            entry = db_manager.get_active_entry(connection_id)
            pks = await entry.connector.get_primary_keys(schema, table)
            return {"primary_keys": [pk.model_dump(mode="json") for pk in pks]}
        except Exception as exc:
            return safe_tool_error(exc)

    @mcp.tool()
    async def get_foreign_keys(
        schema: str,
        table: str,
        connection_id: str | None = None,
    ) -> dict[str, Any]:
        """Return declared foreign key relationships defined on a table."""
        try:
            entry = db_manager.get_active_entry(connection_id)
            fks = await entry.connector.get_foreign_keys(schema, table)
            return {"foreign_keys": [fk.model_dump(mode="json") for fk in fks]}
        except Exception as exc:
            return safe_tool_error(exc)

    @mcp.tool()
    async def get_unique_constraints(
        schema: str,
        table: str,
        connection_id: str | None = None,
    ) -> dict[str, Any]:
        """Return unique constraints defined on a table."""
        try:
            entry = db_manager.get_active_entry(connection_id)
            uniques = await entry.connector.get_unique_constraints(schema, table)
            return {"unique_constraints": [u.model_dump(mode="json") for u in uniques]}
        except Exception as exc:
            return safe_tool_error(exc)

    @mcp.tool()
    async def get_check_constraints(
        schema: str,
        table: str,
        connection_id: str | None = None,
    ) -> dict[str, Any]:
        """Return check constraints defined on a table."""
        try:
            entry = db_manager.get_active_entry(connection_id)
            checks = await entry.connector.get_check_constraints(schema, table)
            return {"check_constraints": [c.model_dump(mode="json") for c in checks]}
        except Exception as exc:
            return safe_tool_error(exc)

    @mcp.tool()
    async def get_indexes(
        schema: str,
        table: str,
        connection_id: str | None = None,
    ) -> dict[str, Any]:
        """Return index definitions for a table."""
        try:
            entry = db_manager.get_active_entry(connection_id)
            indexes = await entry.connector.get_indexes(schema, table)
            return {"indexes": [idx.model_dump(mode="json") for idx in indexes]}
        except Exception as exc:
            return safe_tool_error(exc)

    @mcp.tool()
    async def search_schema(
        query: str,
        limit: int = 25,
        connection_id: str | None = None,
    ) -> dict[str, Any]:
        """Search cached tables, views, and columns matching a keyword."""
        try:
            entry = db_manager.get_active_entry(connection_id)
            catalog = await db_manager.ensure_catalog_loaded(entry)
            await catalog.ensure_detailed_metadata(entry.connector)
            hits = catalog.search(query, limit=limit)
            return {"hits": [h.model_dump(mode="json") for h in hits], "count": len(hits)}
        except Exception as exc:
            return safe_tool_error(exc)

    @mcp.tool()
    async def get_relationships(
        schema: str | None = None,
        table: str | None = None,
        include_inferred: bool = True,
        connection_id: str | None = None,
    ) -> dict[str, Any]:
        """Return declared foreign keys and optional confidence-scored inferred relationships."""
        try:
            entry = db_manager.get_active_entry(connection_id)
            catalog = await db_manager.ensure_catalog_loaded(entry)
            await catalog.ensure_detailed_metadata(entry.connector)
            relationships = catalog.get_relationships(
                schema=schema,
                table=table,
                include_inferred=include_inferred,
            )
            return {
                "relationships": [r.model_dump(mode="json") for r in relationships],
                "count": len(relationships),
            }
        except Exception as exc:
            return safe_tool_error(exc)

    @mcp.tool()
    async def get_related_tables(
        schema: str,
        table: str,
        include_inferred: bool = True,
        connection_id: str | None = None,
    ) -> dict[str, Any]:
        """Return incoming and outgoing table relationships centered on a specific table."""
        try:
            entry = db_manager.get_active_entry(connection_id)
            catalog = await db_manager.ensure_catalog_loaded(entry)
            await catalog.ensure_detailed_metadata(entry.connector)
            rels = catalog.get_relationships(table=table, include_inferred=include_inferred)
            outgoing = [
                r.model_dump(mode="json")
                for r in rels
                if r.source_schema == schema and r.source_table == table
            ]
            incoming = [
                r.model_dump(mode="json")
                for r in rels
                if r.target_schema == schema and r.target_table == table
            ]
            return {
                "schema_name": schema,
                "table_name": table,
                "outgoing_references": outgoing,
                "incoming_references": incoming,
            }
        except Exception as exc:
            return safe_tool_error(exc)

    @mcp.tool()
    async def get_schema_context(
        question: str | None = None,
        schema: str | None = None,
        max_tables: int = 20,
        connection_id: str | None = None,
    ) -> dict[str, Any]:
        """Return a compact LLM-ready schema bundle (tables, columns, PKs, FKs, relationships)."""
        try:
            entry = db_manager.get_active_entry(connection_id)
            catalog = await db_manager.ensure_catalog_loaded(entry)
            await catalog.ensure_detailed_metadata(entry.connector)
            bundle = catalog.build_schema_context(
                entry.connector,
                question=question,
                schema=schema,
                max_tables=max(1, min(max_tables, 50)),
            )
            return bundle.model_dump(mode="json")
        except Exception as exc:
            return safe_tool_error(exc)
