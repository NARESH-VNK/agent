"""Microsoft SQL Server (cloud-hosted and local) connector."""

import time
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any

from sqlalchemy import text

from src.config import settings
from src.relationdb.models import (
    ConnectionHealthInfo,
    DatabaseOverview,
    ExplainResult,
    QueryResultData,
    SchemaInfo,
    TableDescription,
    TableProfile,
    TableStats,
    TableSummary,
)
from src.relationdb.sqlalchemy_base import SQLAlchemyRelationalConnector


class SQLServerRelationalConnector(SQLAlchemyRelationalConnector):
    """Connector for cloud-hosted and local Microsoft SQL Server / Azure SQL databases."""

    def _apply_session_limits(self, conn: Any, timeout_seconds: int) -> None:
        timeout_ms = max(1000, int(timeout_seconds * 1000))
        conn.execute(text(f"SET LOCK_TIMEOUT {timeout_ms}"))
        conn.execute(text("SET TRANSACTION ISOLATION LEVEL READ COMMITTED"))

    @contextmanager
    def _readonly_connection(self, timeout_seconds: int) -> Iterator[Any]:
        with self._engine.connect() as conn:
            self._apply_session_limits(conn, timeout_seconds)
            yield conn

    def _format_paginated_select(
        self,
        *,
        select_cols_sql: str,
        table_ref: str,
        where_sql: str,
        order_sql: str,
        limit: int,
        offset: int,
    ) -> str:
        if offset > 0:
            return (
                f"SELECT {select_cols_sql} FROM {table_ref}{where_sql}{order_sql} "
                f"OFFSET {offset} ROWS FETCH NEXT {limit} ROWS ONLY"
            )
        return f"SELECT TOP ({limit}) {select_cols_sql} FROM {table_ref}{where_sql}{order_sql}"

    def _format_limited_select(
        self,
        *,
        select_cols_sql: str,
        table_ref: str,
        where_sql: str,
        group_sql: str,
        order_sql: str,
        limit: int,
    ) -> str:
        return f"SELECT TOP ({limit}) {select_cols_sql} FROM {table_ref}{where_sql}{group_sql}{order_sql}"

    async def test_connection(self) -> ConnectionHealthInfo:
        def _op() -> ConnectionHealthInfo:
            start = time.perf_counter()
            try:
                with self._readonly_connection(settings.CONNECTION_TEST_TIMEOUT_SECONDS) as conn:
                    row = conn.execute(
                        text("SELECT @@VERSION, DB_NAME(), SUSER_SNAME()")
                    ).one()
                latency_ms = round((time.perf_counter() - start) * 1000, 2)
                first_line = str(row[0]).splitlines()[0].strip()
                return ConnectionHealthInfo(
                    ok=True,
                    variant=self.variant,
                    dialect=self.dialect,
                    server_version=first_line,
                    current_database=str(row[1]),
                    current_user=str(row[2]),
                    latency_ms=latency_ms,
                    message="Connected successfully to Microsoft SQL Server.",
                )
            except Exception as exc:
                raise self._wrap_connection_error(exc, "connection test") from exc

        return await self._run_sync(_op)

    async def list_schemas(self) -> list[SchemaInfo]:
        def _op() -> list[SchemaInfo]:
            sql = text(
                """
                SELECT
                    s.name AS schema_name,
                    SUM(CASE WHEN o.type = 'U' THEN 1 ELSE 0 END) AS table_count,
                    SUM(CASE WHEN o.type = 'V' THEN 1 ELSE 0 END) AS view_count
                FROM sys.schemas s
                LEFT JOIN sys.objects o
                    ON o.schema_id = s.schema_id
                    AND o.type IN ('U', 'V')
                    AND o.is_ms_shipped = 0
                WHERE s.name NOT IN ('sys', 'INFORMATION_SCHEMA', 'guest')
                  AND s.name NOT LIKE 'db_%'
                GROUP BY s.name
                HAVING COUNT(o.object_id) > 0 OR s.name = 'dbo'
                ORDER BY s.name
                """
            )
            with self._engine.connect() as conn:
                rows = conn.execute(sql).all()
            return [
                SchemaInfo(
                    schema_name=row.schema_name,
                    table_count=int(row.table_count or 0),
                    view_count=int(row.view_count or 0),
                )
                for row in rows
            ]

        return await self._run_sync(_op)

    async def list_tables(
        self,
        *,
        schema: str | None = None,
        include_views: bool = True,
    ) -> list[TableSummary]:
        def _op() -> list[TableSummary]:
            type_clause = "('U', 'V')" if include_views else "('U')"
            schema_clause = "AND s.name = :schema_filter" if schema is not None else ""
            params = {"schema_filter": schema} if schema is not None else {}
            sql = text(
                f"""
                SELECT
                    s.name AS schema_name,
                    o.name AS table_name,
                    CASE WHEN o.type = 'V' THEN 'VIEW' ELSE 'BASE TABLE' END AS table_type,
                    SUM(CASE WHEN p.index_id IN (0, 1) THEN p.rows ELSE 0 END) AS estimated_rows
                FROM sys.objects o
                JOIN sys.schemas s ON s.schema_id = o.schema_id
                LEFT JOIN sys.partitions p ON p.object_id = o.object_id
                WHERE o.type IN {type_clause}
                  AND o.is_ms_shipped = 0
                  AND s.name NOT IN ('sys', 'INFORMATION_SCHEMA', 'guest')
                  {schema_clause}
                GROUP BY s.name, o.name, o.type
                ORDER BY s.name, o.name
                """
            )
            with self._engine.connect() as conn:
                rows = conn.execute(sql, params).all()
            return [
                TableSummary(
                    schema_name=row.schema_name,
                    table_name=row.table_name,
                    table_type=row.table_type,
                    estimated_rows=int(row.estimated_rows) if row.estimated_rows is not None else None,
                )
                for row in rows
            ]

        return await self._run_sync(_op)

    async def get_database_overview(self) -> DatabaseOverview:
        health = await self.test_connection()
        schemas = await self.list_schemas()
        total_tables = sum(s.table_count or 0 for s in schemas)
        total_views = sum(s.view_count or 0 for s in schemas)
        return DatabaseOverview(
            variant=self.variant,
            dialect=self.dialect,
            redacted_url=self.redacted_url,
            server_version=health.server_version,
            database_name=health.current_database or self.credentials.database,
            schemas=schemas,
            total_tables=total_tables,
            total_views=total_views,
        )

    async def get_table_stats(self, schema: str, table: str) -> TableStats:
        def _op() -> TableStats:
            with self._engine.connect() as conn:
                self._assert_table_exists(conn, schema, table)
                row = conn.execute(
                    text(
                        """
                        SELECT
                            SUM(CASE WHEN p.index_id IN (0, 1) THEN p.rows ELSE 0 END) AS estimated_rows,
                            SUM(a.total_pages) * 8 * 1024 AS total_bytes,
                            (
                                SELECT COUNT(*)
                                FROM sys.columns c
                                WHERE c.object_id = o.object_id
                            ) AS column_count
                        FROM sys.objects o
                        JOIN sys.schemas s ON s.schema_id = o.schema_id
                        LEFT JOIN sys.partitions p ON p.object_id = o.object_id
                        LEFT JOIN sys.allocation_units a ON a.container_id = p.partition_id
                        WHERE s.name = :schema_name AND o.name = :table_name
                        GROUP BY o.object_id
                        """
                    ),
                    {"schema_name": schema, "table_name": table},
                ).one()
            return TableStats(
                schema_name=schema,
                table_name=table,
                estimated_row_count=int(row.estimated_rows) if row.estimated_rows is not None else None,
                column_count=int(row.column_count or 0),
                total_bytes=int(row.total_bytes) if row.total_bytes is not None else None,
            )

        return await self._run_sync(_op)

    async def profile_table(
        self,
        schema: str,
        table: str,
        *,
        sample_size: int = 1000,
    ) -> TableProfile:
        bounded_sample = max(1, min(sample_size, settings.PROFILE_SAMPLE_ROWS))
        stats = await self.get_table_stats(schema, table)

        def _op() -> tuple[TableDescription, QueryResultData]:
            start = time.perf_counter()
            with self._readonly_connection(settings.QUERY_TIMEOUT_SECONDS) as conn:
                description = self._inspect_table_description(conn, schema, table)
                quoted_ref = self._quote_table_ref(schema, table)
                sql_str = f"SELECT TOP ({bounded_sample}) * FROM {quoted_ref}"
                cursor = conn.execute(text(sql_str))
                sample_result = self._collect_result(
                    cursor,
                    sql=sql_str,
                    max_rows=bounded_sample,
                    start_time=start,
                    max_bytes=settings.MAX_RESULT_BYTES,
                )
                return description, sample_result

        description, sample_result = await self._run_sync(_op)
        return self._build_profile_from_sample(
            description=description,
            sample_result=sample_result,
            estimated_total_rows=stats.estimated_row_count,
        )

    async def execute_readonly_query(
        self,
        sql: str,
        *,
        max_rows: int = 500,
        timeout_seconds: int = 15,
        max_bytes: int = 1_048_576,
    ) -> QueryResultData:
        bounded_rows = max(1, min(max_rows, settings.MAX_RESULT_ROWS))

        def _op() -> QueryResultData:
            start = time.perf_counter()
            with self._readonly_connection(timeout_seconds) as conn:
                cursor = conn.execute(text(sql))
                return self._collect_result(
                    cursor,
                    sql=sql,
                    max_rows=bounded_rows,
                    start_time=start,
                    max_bytes=max_bytes,
                )

        return await self._run_sync(_op)

    async def explain_query(
        self,
        sql: str,
        *,
        timeout_seconds: int = 15,
    ) -> ExplainResult:
        def _op() -> ExplainResult:
            start = time.perf_counter()
            with self._engine.connect() as conn:
                self._apply_session_limits(conn, timeout_seconds)
                conn.execute(text("SET SHOWPLAN_TEXT ON"))
                try:
                    rows = conn.execute(text(sql)).all()
                finally:
                    conn.execute(text("SET SHOWPLAN_TEXT OFF"))
            return ExplainResult(
                dialect=self.dialect,
                sql=sql,
                plan_lines=[str(r[0]) for r in rows],
                execution_ms=round((time.perf_counter() - start) * 1000, 2),
            )

        return await self._run_sync(_op)
