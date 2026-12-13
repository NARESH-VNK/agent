"""End-to-end tests for FastAPI connection cache endpoints and port-2000 MCP tools."""

from datetime import datetime, timezone
from typing import Any

import httpx
import pytest

from main import create_app
from src.mcp.server import create_mcp_server
from src.relationdb.base import BaseRelationalConnector
from src.relationdb.cache import InMemoryRelationDBManager, relationdb_manager
from src.relationdb.models import (
    AggregationSpec,
    CheckConstraintInfo,
    ColumnDistinctValuesResult,
    ColumnInfo,
    ColumnProfile,
    ColumnStatsResult,
    ConnectionCredentials,
    ConnectionHealthInfo,
    DatabaseOverview,
    DistinctValueItem,
    ExplainResult,
    ForeignKeyInfo,
    IndexInfo,
    PrimaryKeyInfo,
    QueryResultData,
    RelationalDBVariant,
    RowCountResult,
    SchemaInfo,
    TableDescription,
    TableFilter,
    TableProfile,
    TableStats,
    TableSummary,
    UniqueConstraintInfo,
)
from src.relationdb.registry import ConnectorRegistry


class FakeRelationalConnector(BaseRelationalConnector):
    """In-memory mock connector supporting dynamic schemas for Postgres/Supabase and MSSQL."""

    def __init__(self, credentials: ConnectionCredentials) -> None:
        super().__init__(credentials)
        self.closed = False
        self.schema_name = "dbo" if credentials.dialect == "tsql" else "public"

    async def test_connection(self) -> ConnectionHealthInfo:
        return ConnectionHealthInfo(
            ok=True,
            variant=self.variant,
            dialect=self.dialect,
            server_version="PostgreSQL 16.2" if self.dialect == "postgres" else "Microsoft SQL Server 2022",
            current_database=self.credentials.database,
            current_user=self.credentials.username,
            latency_ms=4.2,
            message="Connected successfully.",
        )

    async def get_database_overview(self) -> DatabaseOverview:
        schemas = await self.list_schemas()
        return DatabaseOverview(
            variant=self.variant,
            dialect=self.dialect,
            redacted_url=self.redacted_url,
            server_version="PostgreSQL 16.2" if self.dialect == "postgres" else "Microsoft SQL Server 2022",
            database_name=self.credentials.database,
            schemas=schemas,
            total_tables=2,
            total_views=0,
        )

    async def list_schemas(self) -> list[SchemaInfo]:
        return [SchemaInfo(schema_name=self.schema_name, table_count=2, view_count=0)]

    async def list_tables(
        self,
        *,
        schema: str | None = None,
        include_views: bool = True,
    ) -> list[TableSummary]:
        if schema and schema != self.schema_name:
            return []
        if self.dialect == "tsql":
            return [
                TableSummary(schema_name="dbo", table_name="departments", table_type="BASE TABLE", estimated_rows=5),
                TableSummary(schema_name="dbo", table_name="employees", table_type="BASE TABLE", estimated_rows=50),
            ]
        return [
            TableSummary(schema_name="public", table_name="customers", table_type="BASE TABLE", estimated_rows=100),
            TableSummary(schema_name="public", table_name="orders", table_type="BASE TABLE", estimated_rows=250),
        ]

    async def describe_table(self, schema: str, table: str) -> TableDescription:
        if table in {"customers", "departments"}:
            return TableDescription(
                schema_name=schema,
                table_name=table,
                table_type="BASE TABLE",
                columns=[
                    ColumnInfo(name="id", data_type="integer", nullable=False, ordinal_position=1, is_primary_key=True),
                    ColumnInfo(name="name", data_type="varchar(100)", nullable=False, ordinal_position=2),
                ],
                primary_keys=[PrimaryKeyInfo(constraint_name=f"pk_{table}", columns=["id"])],
                unique_constraints=[UniqueConstraintInfo(constraint_name=f"uq_{table}_name", columns=["name"])],
                check_constraints=[CheckConstraintInfo(constraint_name=f"chk_{table}_id", definition="id > 0")],
                indexes=[IndexInfo(index_name=f"idx_{table}_name", columns=["name"], is_unique=True)],
            )

        ref_table = "customers" if table == "orders" else "departments"
        fk_col = "customer_id" if table == "orders" else "department_id"
        return TableDescription(
            schema_name=schema,
            table_name=table,
            table_type="BASE TABLE",
            columns=[
                ColumnInfo(name="id", data_type="integer", nullable=False, ordinal_position=1, is_primary_key=True),
                ColumnInfo(name=fk_col, data_type="integer", nullable=False, ordinal_position=2, is_foreign_key=True),
                ColumnInfo(name="amount", data_type="numeric", nullable=False, ordinal_position=3),
            ],
            primary_keys=[PrimaryKeyInfo(constraint_name=f"pk_{table}", columns=["id"])],
            foreign_keys=[
                ForeignKeyInfo(
                    constraint_name=f"fk_{table}_{ref_table}",
                    source_schema=schema,
                    source_table=table,
                    source_columns=[fk_col],
                    target_schema=schema,
                    target_table=ref_table,
                    target_columns=["id"],
                )
            ],
            indexes=[IndexInfo(index_name=f"idx_{table}_{fk_col}", columns=[fk_col])],
        )

    async def get_primary_keys(self, schema: str, table: str) -> list[PrimaryKeyInfo]:
        return (await self.describe_table(schema, table)).primary_keys

    async def get_foreign_keys(self, schema: str, table: str) -> list[ForeignKeyInfo]:
        return (await self.describe_table(schema, table)).foreign_keys

    async def get_unique_constraints(self, schema: str, table: str) -> list[UniqueConstraintInfo]:
        return (await self.describe_table(schema, table)).unique_constraints

    async def get_check_constraints(self, schema: str, table: str) -> list[CheckConstraintInfo]:
        return (await self.describe_table(schema, table)).check_constraints

    async def get_indexes(self, schema: str, table: str) -> list[IndexInfo]:
        return (await self.describe_table(schema, table)).indexes

    async def get_table_stats(self, schema: str, table: str) -> TableStats:
        return TableStats(
            schema_name=schema,
            table_name=table,
            estimated_row_count=250,
            column_count=3,
            total_bytes=16384,
        )

    async def count_rows(
        self,
        schema: str,
        table: str,
        *,
        filters: list[TableFilter] | None = None,
    ) -> RowCountResult:
        return RowCountResult(
            schema_name=schema,
            table_name=table,
            row_count=12 if filters else 250,
            filtered=bool(filters),
            execution_ms=2.1,
        )

    async def preview_table(
        self,
        schema: str,
        table: str,
        *,
        limit: int = 10,
        offset: int = 0,
        columns: list[str] | None = None,
    ) -> QueryResultData:
        return QueryResultData(
            query_id="preview-query-1",
            dialect=self.dialect,
            sql=f"SELECT * FROM {schema}.{table} LIMIT {limit} OFFSET {offset}",
            columns=columns or ["id", "amount"],
            rows=[{"id": 1, "amount": 49.5}],
            row_count=1,
            truncated=False,
            execution_ms=3.1,
            executed_at=datetime.now(timezone.utc),
        )

    async def query_table(
        self,
        schema: str,
        table: str,
        *,
        columns: list[str] | None = None,
        filters: list[TableFilter] | None = None,
        order_by: str | None = None,
        order_dir: str = "asc",
        limit: int = 25,
        offset: int = 0,
    ) -> QueryResultData:
        return QueryResultData(
            query_id="query-table-1",
            dialect=self.dialect,
            sql=f"SELECT * FROM {schema}.{table} LIMIT {limit}",
            columns=columns or ["id", "amount"],
            rows=[{"id": 2, "amount": 99.0}],
            row_count=1,
            truncated=False,
            execution_ms=2.8,
            executed_at=datetime.now(timezone.utc),
        )

    async def aggregate_table(
        self,
        schema: str,
        table: str,
        *,
        group_by: list[str] | None = None,
        aggregations: list[AggregationSpec] | None = None,
        filters: list[TableFilter] | None = None,
        order_by: str | None = None,
        order_dir: str = "desc",
        limit: int = 100,
    ) -> QueryResultData:
        return QueryResultData(
            query_id="agg-table-1",
            dialect=self.dialect,
            sql=f"SELECT COUNT(*) AS row_count FROM {schema}.{table}",
            columns=[*(group_by or []), "total_amount"],
            rows=[{"total_amount": 12500.0}],
            row_count=1,
            truncated=False,
            execution_ms=3.5,
            executed_at=datetime.now(timezone.utc),
        )

    async def profile_table(
        self,
        schema: str,
        table: str,
        *,
        sample_size: int = 1000,
    ) -> TableProfile:
        return TableProfile(
            schema_name=schema,
            table_name=table,
            sampled_row_count=10,
            estimated_total_rows=250,
            columns=[
                ColumnProfile(
                    column_name="id",
                    data_type="integer",
                    null_count=0,
                    non_null_count=10,
                    distinct_count=10,
                    semantic_hint="identifier",
                )
            ],
            sample_rows=[{"id": 1}],
        )

    async def get_column_distinct_values(
        self,
        schema: str,
        table: str,
        column: str,
        *,
        limit: int = 25,
        include_nulls: bool = True,
    ) -> ColumnDistinctValuesResult:
        return ColumnDistinctValuesResult(
            schema_name=schema,
            table_name=table,
            column_name=column,
            distinct_values=[DistinctValueItem(value="active", count=80)],
            truncated=False,
            execution_ms=2.4,
        )

    async def get_column_stats(
        self,
        schema: str,
        table: str,
        column: str,
    ) -> ColumnStatsResult:
        return ColumnStatsResult(
            schema_name=schema,
            table_name=table,
            column_name=column,
            data_type="numeric",
            total_rows=250,
            non_null_count=248,
            null_count=2,
            distinct_count=120,
            min_value=10.0,
            max_value=500.0,
            avg_value=95.5,
            sum_value=23684.0,
            execution_ms=3.2,
        )

    async def execute_readonly_query(
        self,
        sql: str,
        *,
        max_rows: int = 500,
        timeout_seconds: int = 15,
        max_bytes: int = 1_048_576,
    ) -> QueryResultData:
        return QueryResultData(
            query_id="exec-query-1",
            dialect=self.dialect,
            sql=sql,
            columns=["total"],
            rows=[{"total": 250}],
            row_count=1,
            truncated=False,
            execution_ms=5.0,
            executed_at=datetime.now(timezone.utc),
        )

    async def explain_query(self, sql: str, *, timeout_seconds: int = 15) -> ExplainResult:
        return ExplainResult(
            dialect=self.dialect,
            sql=sql,
            plan_lines=["Seq Scan on orders (cost=0.00..10.00 rows=250 width=8)"],
            execution_ms=1.5,
        )

    async def close(self) -> None:
        self.closed = True


@pytest.fixture
def mock_connectors(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        ConnectorRegistry,
        "_REGISTRY",
        {
            RelationalDBVariant.POSTGRESQL: FakeRelationalConnector,
            RelationalDBVariant.SUPABASE: FakeRelationalConnector,
            RelationalDBVariant.MSSQL: FakeRelationalConnector,
        },
    )


async def _extract_tool_json(mcp: Any, tool_name: str, args: dict[str, Any]) -> dict[str, Any]:
    import json

    result = await mcp.call_tool(tool_name, args)
    if isinstance(result, tuple) and len(result) == 2 and isinstance(result[1], dict):
        return result[1]
    content_blocks = result[0] if isinstance(result, tuple) else result
    return json.loads(content_blocks[0].text)


@pytest.mark.asyncio
async def test_fastapi_in_memory_cache_and_disconnect(mock_connectors: None) -> None:
    await relationdb_manager.disconnect()
    app = create_app()
    transport = httpx.ASGITransport(app=app)

    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
        health_before = await client.get("/health")
        assert health_before.status_code == 200
        assert health_before.json()["connection_cached"] is False
        assert health_before.json()["mcp_port"] == 2000

        bad_resp = await client.post(
            "/api/v1/relationdb/connect",
            json={"connection_url": "mysql://user:pass@mysql.example.com:3306/appdb"},
        )
        assert bad_resp.status_code == 422

        connect_resp = await client.post(
            "/api/v1/relationdb/connect",
            json={
                "connection_url": "postgresql://postgres.tksxutgdcznosxyjcubc:TopSecret99@aws-0-ap-south-1.pooler.supabase.com:5432/postgres"
            },
        )
        assert connect_resp.status_code == 200
        data = connect_resp.json()
        assert data["connected"] is True
        assert data["connection"]["variant"] == "supabase"
        assert data["total_tables"] == 2
        assert len(data["tables"]) == 2
        assert {t["table_name"] for t in data["tables"]} == {"customers", "orders"}
        assert "TopSecret99" not in connect_resp.text

        status_resp = await client.get("/api/v1/relationdb/status")
        assert status_resp.status_code == 200
        assert status_resp.json()["connected"] is True
        assert status_resp.json()["total_tables"] == 2

        tables_resp = await client.get("/api/v1/relationdb/tables?schema=public")
        assert tables_resp.status_code == 200
        assert tables_resp.json()["total_tables"] == 2

        overview_resp = await client.get("/api/v1/relationdb/overview")
        assert overview_resp.status_code == 200
        assert overview_resp.json()["total_tables"] == 2

        disconnect_resp = await client.delete("/api/v1/relationdb/connection")
        assert disconnect_resp.status_code == 200
        assert disconnect_resp.json()["disconnected"] is True

        status_after = await client.get("/api/v1/relationdb/status")
        assert status_after.json()["connected"] is False


@pytest.mark.asyncio
async def test_mcp_server_exposes_all_28_generic_tools_for_both_dialects(mock_connectors: None) -> None:
    manager = InMemoryRelationDBManager()
    mcp = create_mcp_server(manager)

    tools = await mcp.list_tools()
    tool_names = {t.name for t in tools}
    expected_tools = {
        "get_connection_status",
        "test_connection",
        "get_database_overview",
        "refresh_schema",
        "list_schemas",
        "list_tables",
        "describe_table",
        "get_primary_keys",
        "get_foreign_keys",
        "get_unique_constraints",
        "get_check_constraints",
        "get_indexes",
        "search_schema",
        "get_relationships",
        "get_related_tables",
        "get_schema_context",
        "get_table_stats",
        "count_table_rows",
        "preview_table",
        "query_table",
        "aggregate_table",
        "profile_table",
        "get_column_distinct_values",
        "get_column_stats",
        "validate_sql",
        "explain_query",
        "execute_readonly_sql",
        "get_query_results",
    }
    assert expected_tools == tool_names

    mcp_app = mcp.streamable_http_app()
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=mcp_app),
        base_url="http://testserver",
    ) as mcp_http:
        mcp_health = await mcp_http.get("/health")
        assert mcp_health.status_code == 200
        assert mcp_health.json()["port"] == 2000
        assert mcp_health.json()["tool_count"] == 28

    await manager.connect_and_cache(
        "postgresql://postgres.tksxutgdcznosxyjcubc:Secret1@aws-0-ap-south-1.pooler.supabase.com:5432/postgres"
    )
    assert (await _extract_tool_json(mcp, "get_connection_status", {}))["connected"] is True
    assert (await _extract_tool_json(mcp, "test_connection", {}))["ok"] is True
    assert (await _extract_tool_json(mcp, "get_database_overview", {}))["variant"] == "supabase"
    assert (await _extract_tool_json(mcp, "list_schemas", {}))["schemas"][0]["schema_name"] == "public"
    assert (await _extract_tool_json(mcp, "list_tables", {"schema": "public"}))["count"] == 2
    assert (await _extract_tool_json(mcp, "describe_table", {"schema": "public", "table": "orders"}))["table_name"] == "orders"
    assert len((await _extract_tool_json(mcp, "get_primary_keys", {"schema": "public", "table": "orders"}))["primary_keys"]) == 1
    assert len((await _extract_tool_json(mcp, "get_foreign_keys", {"schema": "public", "table": "orders"}))["foreign_keys"]) == 1
    assert len((await _extract_tool_json(mcp, "get_unique_constraints", {"schema": "public", "table": "customers"}))["unique_constraints"]) == 1
    assert len((await _extract_tool_json(mcp, "get_check_constraints", {"schema": "public", "table": "customers"}))["check_constraints"]) == 1
    assert len((await _extract_tool_json(mcp, "get_indexes", {"schema": "public", "table": "orders"}))["indexes"]) == 1
    assert (await _extract_tool_json(mcp, "search_schema", {"query": "amount"}))["count"] >= 1
    assert (await _extract_tool_json(mcp, "get_relationships", {}))["count"] >= 1

    related = await _extract_tool_json(mcp, "get_related_tables", {"schema": "public", "table": "customers"})
    assert len(related["incoming_references"]) == 1

    schema_ctx = await _extract_tool_json(mcp, "get_schema_context", {"question": "total order amount"})
    assert len(schema_ctx["tables"]) == 2

    refresh_diff = await _extract_tool_json(mcp, "refresh_schema", {})
    assert refresh_diff["catalog_version"] == 2
    assert refresh_diff["added_tables"] == []

    assert (await _extract_tool_json(mcp, "get_table_stats", {"schema": "public", "table": "orders"}))["estimated_row_count"] == 250
    assert (await _extract_tool_json(mcp, "count_table_rows", {"schema": "public", "table": "orders"}))["row_count"] == 250
    assert (await _extract_tool_json(mcp, "preview_table", {"schema": "public", "table": "orders", "limit": 5}))["row_count"] == 1
    assert (await _extract_tool_json(mcp, "query_table", {"schema": "public", "table": "orders"}))["query_id"] == "query-table-1"
    assert (await _extract_tool_json(mcp, "aggregate_table", {"schema": "public", "table": "orders"}))["query_id"] == "agg-table-1"
    assert (await _extract_tool_json(mcp, "profile_table", {"schema": "public", "table": "orders"}))["sampled_row_count"] == 10
    assert (await _extract_tool_json(mcp, "get_column_distinct_values", {"schema": "public", "table": "orders", "column": "amount"}))["distinct_values"][0]["count"] == 80
    assert (await _extract_tool_json(mcp, "get_column_stats", {"schema": "public", "table": "orders", "column": "amount"}))["sum_value"] == 23684.0
    assert (await _extract_tool_json(mcp, "validate_sql", {"sql": "SELECT id FROM public.orders"}))["is_valid"] is True
    assert len((await _extract_tool_json(mcp, "explain_query", {"sql": "SELECT id FROM public.orders"}))["plan_lines"]) == 1

    exec_res = await _extract_tool_json(mcp, "execute_readonly_sql", {"sql": "SELECT COUNT(*) AS total FROM public.orders"})
    assert exec_res["query_id"] == "exec-query-1"
    stored_res = await _extract_tool_json(mcp, "get_query_results", {"query_id": "exec-query-1"})
    assert stored_res["rows"] == [{"total": 250}]

    blocked_res = await _extract_tool_json(mcp, "execute_readonly_sql", {"sql": "DROP TABLE public.orders"})
    assert blocked_res["ok"] is False
    assert blocked_res["error_code"] == "sql_safety_violation"

    await manager.connect_and_cache(
        "mssql://reader:Secret2@corp-sql.database.windows.net:1433/hrdb"
    )
    mssql_overview = await _extract_tool_json(mcp, "get_database_overview", {})
    assert mssql_overview["variant"] == "mssql"
    assert mssql_overview["dialect"] == "tsql"
    mssql_tables = await _extract_tool_json(mcp, "list_tables", {"schema": "dbo"})
    assert {t["table_name"] for t in mssql_tables["tables"]} == {"departments", "employees"}

    await manager.disconnect()
