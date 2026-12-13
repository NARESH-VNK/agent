"""PostgreSQL and Supabase (cloud-hosted PostgreSQL) connector."""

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
    RelationalDBVariant,
    SchemaInfo,
    TableDescription,
    TableProfile,
    TableStats,
    TableSummary,
)
from src.relationdb.sqlalchemy_base import SQLAlchemyRelationalConnector

_PG_SYSTEM_SCHEMAS = (
    "pg_catalog",
    "information_schema",
    "pg_toast",
)

_SUPABASE_INTERNAL_SCHEMAS = (
    "auth",
    "extensions",
    "graphql",
    "graphql_public",
    "pgbouncer",
    "pgsodium",
    "pgsodium_masks",
    "realtime",
    "storage",
    "supabase_functions",
    "supabase_migrations",
    "vault",
    "cron",
    "net",
    "_analytics",
    "_realtime",
)


class PostgresRelationalConnector(SQLAlchemyRelationalConnector):
    """Connector for cloud-hosted and local PostgreSQL and Supabase PostgreSQL databases."""

    def _excluded_schemas(self) -> tuple[str, ...]:
        if self.variant == RelationalDBVariant.SUPABASE:
            return _PG_SYSTEM_SCHEMAS + _SUPABASE_INTERNAL_SCHEMAS
        return _PG_SYSTEM_SCHEMAS

    def _begin_readonly_session(self, conn: Any, timeout_seconds: int) -> None:
        timeout_ms = max(1000, int(timeout_seconds * 1000))
        conn.execute(text("SET TRANSACTION READ ONLY"))
        conn.execute(text(f"SET LOCAL statement_timeout = {timeout_ms}"))

    @contextmanager
    def _readonly_connection(self, timeout_seconds: int) -> Iterator[Any]:
        with self._engine.connect() as conn:
            with conn.begin():
                self._begin_readonly_session(conn, timeout_seconds)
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
        offset_sql = f" OFFSET {offset}" if offset > 0 else ""
        return f"SELECT {select_cols_sql} FROM {table_ref}{where_sql}{order_sql} LIMIT {limit}{offset_sql}"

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
        return f"SELECT {select_cols_sql} FROM {table_ref}{where_sql}{group_sql}{order_sql} LIMIT {limit}"

    async def test_connection(self) -> ConnectionHealthInfo:
        def _op() -> ConnectionHealthInfo:
            start = time.perf_counter()
            try:
                with self._readonly_connection(settings.CONNECTION_TEST_TIMEOUT_SECONDS) as conn:
                    row = conn.execute(
                        text("SELECT version(), current_database(), current_user")
                    ).one()
                latency_ms = round((time.perf_counter() - start) * 1000, 2)
                return ConnectionHealthInfo(
                    ok=True,
                    variant=self.variant,
                    dialect=self.dialect,
                    server_version=str(row[0]).split(",")[0],
                    current_database=str(row[1]),
                    current_user=str(row[2]),
                    latency_ms=latency_ms,
                    message="Connected successfully with read-only verification.",
                )
            except Exception as exc:
                raise self._wrap_connection_error(exc, "connection test") from exc

        return await self._run_sync(_op)

    async def list_schemas(self) -> list[SchemaInfo]:
        excluded = self._excluded_schemas()
        excluded_sql = ", ".join(f"'{s}'" for s in excluded)

        def _op() -> list[SchemaInfo]:
            sql = text(
                f"""
                SELECT
                    n.nspname AS schema_name,
                    COUNT(*) FILTER (WHERE c.relkind IN ('r', 'p')) AS table_count,
                    COUNT(*) FILTER (WHERE c.relkind IN ('v', 'm')) AS view_count
                FROM pg_namespace n
                LEFT JOIN pg_class c
                    ON c.relnamespace = n.oid
                    AND c.relkind IN ('r', 'p', 'v', 'm')
                WHERE n.nspname NOT IN ({excluded_sql})
                  AND n.nspname NOT LIKE 'pg_temp_%'
                  AND n.nspname NOT LIKE 'pg_toast_temp_%'
                  AND has_schema_privilege(n.oid, 'USAGE')
                GROUP BY n.nspname
                ORDER BY n.nspname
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
        excluded = self._excluded_schemas()
        excluded_sql = ", ".join(f"'{s}'" for s in excluded)

        def _op() -> list[TableSummary]:
            kinds_clause = "('r', 'p', 'v', 'm')" if include_views else "('r', 'p')"
            schema_clause = "AND n.nspname = :schema_filter" if schema is not None else ""
            params = {"schema_filter": schema} if schema is not None else {}
            sql = text(
                f"""
                SELECT
                    n.nspname AS schema_name,
                    c.relname AS table_name,
                    CASE WHEN c.relkind IN ('v', 'm') THEN 'VIEW' ELSE 'BASE TABLE' END AS table_type,
                    CASE WHEN c.reltuples >= 0 THEN c.reltuples::bigint ELSE NULL END AS estimated_rows,
                    obj_description(c.oid, 'pg_class') AS comment
                FROM pg_class c
                JOIN pg_namespace n ON n.oid = c.relnamespace
                WHERE c.relkind IN {kinds_clause}
                  AND n.nspname NOT IN ({excluded_sql})
                  AND n.nspname NOT LIKE 'pg_temp_%'
                  AND has_schema_privilege(n.oid, 'USAGE')
                  {schema_clause}
                ORDER BY n.nspname, c.relname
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
                    comment=row.comment,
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
                            CASE WHEN c.reltuples >= 0 THEN c.reltuples::bigint ELSE NULL END AS estimated_rows,
                            pg_total_relation_size(c.oid)::bigint AS total_bytes,
                            (
                                SELECT COUNT(*)
                                FROM information_schema.columns col
                                WHERE col.table_schema = n.nspname AND col.table_name = c.relname
                            ) AS column_count
                        FROM pg_class c
                        JOIN pg_namespace n ON n.oid = c.relnamespace
                        WHERE n.nspname = :schema_name AND c.relname = :table_name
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
                sql_str = f"SELECT * FROM {quoted_ref} LIMIT {bounded_sample}"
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
            with self._readonly_connection(timeout_seconds) as conn:
                rows = conn.execute(text(f"EXPLAIN (FORMAT TEXT) {sql}")).all()
            return ExplainResult(
                dialect=self.dialect,
                sql=sql,
                plan_lines=[str(r[0]) for r in rows],
                execution_ms=round((time.perf_counter() - start) * 1000, 2),
            )

        return await self._run_sync(_op)
