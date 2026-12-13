"""Shared SQLAlchemy execution, serialization, and structured table operations."""

import asyncio
import json
import re
import time
import uuid
import warnings
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import date, datetime, time as dt_time, timezone
from decimal import Decimal
from typing import Any, Callable, TypeVar

from sqlalchemy import Engine, create_engine, inspect, text
from sqlalchemy.engine import CursorResult
from sqlalchemy.exc import SAWarning

from src.config import settings
from src.core.exceptions import DatabaseConnectionError, NotFoundError, ValidationError
from src.relationdb.base import BaseRelationalConnector
from src.relationdb.models import (
    AggregationSpec,
    CheckConstraintInfo,
    ColumnDistinctValuesResult,
    ColumnInfo,
    ColumnProfile,
    ColumnStatsResult,
    ConnectionCredentials,
    DistinctValueItem,
    ForeignKeyInfo,
    IndexInfo,
    PrimaryKeyInfo,
    QueryResultData,
    RowCountResult,
    TableDescription,
    TableFilter,
    TableProfile,
    UniqueConstraintInfo,
)

T = TypeVar("T")
_SAFE_ALIAS_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]{0,63}$")


def serialize_cell_value(value: Any) -> Any:
    """Convert database driver values into bounded, JSON-safe primitives."""
    if value is None or isinstance(value, (bool, int, float, str)):
        if isinstance(value, str) and len(value) > 4000:
            return value[:4000] + "...[truncated]"
        return value
    if isinstance(value, Decimal):
        return float(value)
    if isinstance(value, (datetime, date, dt_time)):
        return value.isoformat()
    if isinstance(value, uuid.UUID):
        return str(value)
    if isinstance(value, (bytes, bytearray, memoryview)):
        return f"<binary:{len(value)} bytes>"
    if isinstance(value, (dict, list)):
        return value
    return str(value)


def infer_semantic_hint(
    column_name: str,
    data_type: str,
    *,
    is_primary_key: bool = False,
    is_foreign_key: bool = False,
) -> str:
    """Infer a conservative semantic column category from metadata."""
    lower_name = column_name.lower()
    lower_type = data_type.lower()

    if is_primary_key or is_foreign_key or lower_name == "id" or lower_name.endswith("_id") or "uuid" in lower_type:
        return "identifier"
    if any(tok in lower_type for tok in ("bool", "bit")):
        return "boolean"
    if any(tok in lower_type for tok in ("date", "time", "timestamp")):
        return "datetime"
    if any(
        tok in lower_type
        for tok in ("int", "numeric", "decimal", "float", "double", "real", "money", "bigint", "smallint")
    ):
        return "numeric"
    if any(tok in lower_type for tok in ("char", "text", "varchar", "nvarchar", "clob", "json")):
        return "text"
    return "unknown"


class SQLAlchemyRelationalConnector(BaseRelationalConnector):
    """Shared SQLAlchemy-backed implementation details for relational connectors."""

    def __init__(self, credentials: ConnectionCredentials) -> None:
        super().__init__(credentials)
        self._engine: Engine = create_engine(
            credentials.driver_url,
            connect_args=credentials.connect_args,
            pool_size=2,
            max_overflow=2,
            pool_pre_ping=True,
            pool_recycle=1800,
        )

    async def _run_sync(self, fn: Callable[..., T], *args: Any) -> T:
        return await asyncio.to_thread(fn, *args)

    def _quote_identifier(self, identifier: str) -> str:
        return self._engine.dialect.identifier_preparer.quote_identifier(identifier)

    def _quote_table_ref(self, schema: str, table: str) -> str:
        return f"{self._quote_identifier(schema)}.{self._quote_identifier(table)}"

    def _assert_table_exists(self, conn: Any, schema: str, table: str) -> str:
        """Verify schema/table exist in the inspected catalog and return table type."""
        inspector = inspect(conn)
        tables = set(inspector.get_table_names(schema=schema))
        if table in tables:
            return "BASE TABLE"
        views = set(inspector.get_view_names(schema=schema))
        if table in views:
            return "VIEW"
        raise NotFoundError(f"Table or view '{schema}.{table}' was not found or is not accessible.")

    def _get_table_columns_map(self, conn: Any, schema: str, table: str) -> dict[str, dict[str, Any]]:
        self._assert_table_exists(conn, schema, table)
        inspector = inspect(conn)
        with warnings.catch_warnings():
            warnings.filterwarnings("ignore", message=r"Did not recognize type .*", category=SAWarning)
            raw_cols = inspector.get_columns(table, schema=schema)
        return {col["name"]: col for col in raw_cols}

    def _build_where_clause(
        self,
        valid_cols: dict[str, dict[str, Any]],
        filters: list[TableFilter] | None,
    ) -> tuple[str, dict[str, Any]]:
        if not filters:
            return "", {}

        clauses: list[str] = []
        params: dict[str, Any] = {}
        op_map = {"eq": "=", "ne": "!=", "lt": "<", "lte": "<=", "gt": ">", "gte": ">="}

        for idx, flt in enumerate(filters):
            if flt.column not in valid_cols:
                raise ValidationError(f"Unknown column '{flt.column}' in filter.")
            q_col = self._quote_identifier(flt.column)
            param_name = f"f_{idx}"

            if flt.operator == "is_null":
                clauses.append(f"{q_col} IS NULL")
            elif flt.operator == "is_not_null":
                clauses.append(f"{q_col} IS NOT NULL")
            elif flt.operator in op_map:
                if flt.value is None:
                    raise ValidationError(
                        f"Filter '{flt.column} {flt.operator}' requires a non-null value; use is_null/is_not_null."
                    )
                clauses.append(f"{q_col} {op_map[flt.operator]} :{param_name}")
                params[param_name] = flt.value
            elif flt.operator == "like":
                if flt.value is None:
                    raise ValidationError(f"Filter '{flt.column} like' requires a string pattern.")
                clauses.append(f"{q_col} LIKE :{param_name}")
                params[param_name] = str(flt.value)
            elif flt.operator == "ilike":
                if flt.value is None:
                    raise ValidationError(f"Filter '{flt.column} ilike' requires a string pattern.")
                if self.dialect == "postgres":
                    clauses.append(f"CAST({q_col} AS TEXT) ILIKE :{param_name}")
                else:
                    clauses.append(f"LOWER(CAST({q_col} AS NVARCHAR(MAX))) LIKE LOWER(:{param_name})")
                params[param_name] = str(flt.value)
            elif flt.operator == "in":
                if not isinstance(flt.value, list) or not flt.value:
                    raise ValidationError(f"Filter '{flt.column} in' requires a non-empty list value.")
                if len(flt.value) > 200:
                    raise ValidationError("Filter 'in' supports at most 200 items.")
                in_placeholders: list[str] = []
                for item_idx, item in enumerate(flt.value):
                    p_key = f"{param_name}_{item_idx}"
                    in_placeholders.append(f":{p_key}")
                    params[p_key] = item
                clauses.append(f"{q_col} IN ({', '.join(in_placeholders)})")
            else:
                raise ValidationError(f"Unsupported filter operator '{flt.operator}'.")

        return " WHERE " + " AND ".join(clauses), params

    @contextmanager
    def _readonly_connection(self, timeout_seconds: int) -> Iterator[Any]:
        """Dialect hook yielding a connection configured for read-only + timeout execution."""
        raise NotImplementedError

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
        """Dialect hook for bounded SELECT pagination."""
        raise NotImplementedError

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
        """Dialect hook for bounded aggregate/distinct SELECT queries."""
        raise NotImplementedError

    def _collect_result(
        self,
        cursor: CursorResult[Any],
        *,
        sql: str,
        max_rows: int,
        start_time: float,
        max_bytes: int,
    ) -> QueryResultData:
        columns = list(cursor.keys())
        raw_rows = cursor.fetchmany(max_rows + 1)
        truncated = len(raw_rows) > max_rows
        if truncated:
            raw_rows = raw_rows[:max_rows]

        rows: list[dict[str, Any]] = []
        total_bytes = 2
        for raw_row in raw_rows:
            row_dict = {
                col: serialize_cell_value(val)
                for col, val in zip(columns, raw_row)
            }
            encoded_len = len(json.dumps(row_dict, default=str).encode("utf-8"))
            if rows and (total_bytes + encoded_len > max_bytes):
                truncated = True
                break
            rows.append(row_dict)
            total_bytes += encoded_len

        elapsed_ms = round((time.perf_counter() - start_time) * 1000, 2)
        return QueryResultData(
            query_id=str(uuid.uuid4()),
            dialect=self.dialect,
            sql=sql,
            columns=columns,
            rows=rows,
            row_count=len(rows),
            truncated=truncated,
            execution_ms=elapsed_ms,
            executed_at=datetime.now(timezone.utc),
        )

    def _inspect_table_description(self, conn: Any, schema: str, table: str) -> TableDescription:
        table_type = self._assert_table_exists(conn, schema, table)
        inspector = inspect(conn)

        pk_info = inspector.get_pk_constraint(table, schema=schema) or {}
        pk_cols = list(pk_info.get("constrained_columns") or [])
        pk_set = set(pk_cols)
        primary_keys = (
            [PrimaryKeyInfo(constraint_name=pk_info.get("name"), columns=pk_cols)]
            if pk_cols
            else []
        )

        raw_fks = inspector.get_foreign_keys(table, schema=schema) or []
        fk_set: set[str] = set()
        foreign_keys: list[ForeignKeyInfo] = []
        for fk in raw_fks:
            src_cols = list(fk.get("constrained_columns") or [])
            fk_set.update(src_cols)
            foreign_keys.append(
                ForeignKeyInfo(
                    constraint_name=fk.get("name"),
                    source_schema=schema,
                    source_table=table,
                    source_columns=src_cols,
                    target_schema=fk.get("referred_schema") or schema,
                    target_table=fk.get("referred_table") or "",
                    target_columns=list(fk.get("referred_columns") or []),
                )
            )

        raw_uniques = inspector.get_unique_constraints(table, schema=schema) or []
        unique_constraints = [
            UniqueConstraintInfo(
                constraint_name=u.get("name") or "unique_constraint",
                columns=list(u.get("column_names") or []),
            )
            for u in raw_uniques
        ]

        raw_checks = inspector.get_check_constraints(table, schema=schema) or []
        check_constraints = [
            CheckConstraintInfo(
                constraint_name=c.get("name") or "check_constraint",
                definition=c.get("sqltext"),
            )
            for c in raw_checks
        ]

        raw_indexes = inspector.get_indexes(table, schema=schema) or []
        indexes = [
            IndexInfo(
                index_name=idx.get("name") or "index",
                columns=[c for c in (idx.get("column_names") or []) if c is not None],
                is_unique=bool(idx.get("unique", False)),
                is_primary=False,
                index_type=idx.get("type"),
            )
            for idx in raw_indexes
        ]

        try:
            comment_info = inspector.get_table_comment(table, schema=schema) or {}
            table_comment = comment_info.get("text")
        except NotImplementedError:
            table_comment = None

        with warnings.catch_warnings():
            warnings.filterwarnings("ignore", message=r"Did not recognize type .*", category=SAWarning)
            raw_cols = inspector.get_columns(table, schema=schema)

        columns = [
            ColumnInfo(
                name=col["name"],
                data_type=str(col["type"]),
                nullable=bool(col.get("nullable", True)),
                default_value=str(col["default"]) if col.get("default") is not None else None,
                ordinal_position=idx + 1,
                is_primary_key=col["name"] in pk_set,
                is_foreign_key=col["name"] in fk_set,
                comment=col.get("comment"),
            )
            for idx, col in enumerate(raw_cols)
        ]

        return TableDescription(
            schema_name=schema,
            table_name=table,
            table_type=table_type,  # type: ignore[arg-type]
            comment=table_comment,
            columns=columns,
            primary_keys=primary_keys,
            foreign_keys=foreign_keys,
            unique_constraints=unique_constraints,
            check_constraints=check_constraints,
            indexes=indexes,
        )

    def _build_profile_from_sample(
        self,
        *,
        description: TableDescription,
        sample_result: QueryResultData,
        estimated_total_rows: int | None,
    ) -> TableProfile:
        sample_rows = sample_result.rows
        sampled_count = len(sample_rows)
        col_profiles: list[ColumnProfile] = []

        for col in description.columns:
            values = [row.get(col.name) for row in sample_rows]
            non_null_vals = [v for v in values if v is not None]
            null_count = sampled_count - len(non_null_vals)
            try:
                distinct_count = len({json.dumps(v, sort_keys=True, default=str) for v in non_null_vals})
            except Exception:
                distinct_count = None

            hint = infer_semantic_hint(
                col.name,
                col.data_type,
                is_primary_key=col.is_primary_key,
                is_foreign_key=col.is_foreign_key,
            )

            min_val: Any = None
            max_val: Any = None
            if non_null_vals and hint in {"numeric", "datetime"}:
                try:
                    min_val = min(non_null_vals)
                    max_val = max(non_null_vals)
                except TypeError:
                    min_val = None
                    max_val = None

            col_profiles.append(
                ColumnProfile(
                    column_name=col.name,
                    data_type=col.data_type,
                    null_count=null_count,
                    non_null_count=len(non_null_vals),
                    distinct_count=distinct_count,
                    min_value=min_val,
                    max_value=max_val,
                    semantic_hint=hint,  # type: ignore[arg-type]
                )
            )

        return TableProfile(
            schema_name=description.schema_name,
            table_name=description.table_name,
            sampled_row_count=sampled_count,
            estimated_total_rows=estimated_total_rows,
            columns=col_profiles,
            sample_rows=sample_rows[:10],
        )

    async def describe_table(self, schema: str, table: str) -> TableDescription:
        def _op() -> TableDescription:
            with self._engine.connect() as conn:
                return self._inspect_table_description(conn, schema, table)

        return await self._run_sync(_op)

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

    async def count_rows(
        self,
        schema: str,
        table: str,
        *,
        filters: list[TableFilter] | None = None,
    ) -> RowCountResult:
        def _op() -> RowCountResult:
            start = time.perf_counter()
            with self._readonly_connection(settings.QUERY_TIMEOUT_SECONDS) as conn:
                valid_cols = self._get_table_columns_map(conn, schema, table)
                where_sql, params = self._build_where_clause(valid_cols, filters)
                table_ref = self._quote_table_ref(schema, table)
                sql_str = f"SELECT COUNT(*) AS row_count FROM {table_ref}{where_sql}"
                count_val = conn.execute(text(sql_str), params).scalar_one()
            return RowCountResult(
                schema_name=schema,
                table_name=table,
                row_count=int(count_val or 0),
                filtered=bool(filters),
                execution_ms=round((time.perf_counter() - start) * 1000, 2),
            )

        return await self._run_sync(_op)

    async def preview_table(
        self,
        schema: str,
        table: str,
        *,
        limit: int = 10,
        offset: int = 0,
        columns: list[str] | None = None,
    ) -> QueryResultData:
        return await self.query_table(
            schema,
            table,
            columns=columns,
            limit=max(1, min(limit, settings.MAX_PREVIEW_ROWS)),
            offset=max(0, offset),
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
        bounded_limit = max(1, min(limit, settings.MAX_RESULT_ROWS))
        bounded_offset = max(0, offset)
        direction = "DESC" if str(order_dir).lower() == "desc" else "ASC"

        def _op() -> QueryResultData:
            start = time.perf_counter()
            with self._readonly_connection(settings.QUERY_TIMEOUT_SECONDS) as conn:
                valid_cols = self._get_table_columns_map(conn, schema, table)

                if columns:
                    missing = [c for c in columns if c not in valid_cols]
                    if missing:
                        raise ValidationError(f"Unknown columns requested: {', '.join(missing)}")
                    select_cols_sql = ", ".join(self._quote_identifier(c) for c in columns)
                else:
                    select_cols_sql = "*"

                where_sql, params = self._build_where_clause(valid_cols, filters)

                order_sql = ""
                if order_by:
                    if order_by not in valid_cols:
                        raise ValidationError(f"Unknown order_by column '{order_by}'.")
                    order_sql = f" ORDER BY {self._quote_identifier(order_by)} {direction}"
                elif bounded_offset > 0 or self.dialect == "tsql":
                    first_col = next(iter(valid_cols))
                    order_sql = f" ORDER BY {self._quote_identifier(first_col)} ASC"

                table_ref = self._quote_table_ref(schema, table)
                sql_str = self._format_paginated_select(
                    select_cols_sql=select_cols_sql,
                    table_ref=table_ref,
                    where_sql=where_sql,
                    order_sql=order_sql,
                    limit=bounded_limit,
                    offset=bounded_offset,
                )
                cursor = conn.execute(text(sql_str), params)
                return self._collect_result(
                    cursor,
                    sql=sql_str,
                    max_rows=bounded_limit,
                    start_time=start,
                    max_bytes=settings.MAX_RESULT_BYTES,
                )

        return await self._run_sync(_op)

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
        bounded_limit = max(1, min(limit, settings.MAX_RESULT_ROWS))
        direction = "ASC" if str(order_dir).lower() == "asc" else "DESC"
        group_cols = list(group_by or [])
        aggs = list(aggregations or [AggregationSpec(column="*", func="count", alias="row_count")])

        def _op() -> QueryResultData:
            start = time.perf_counter()
            with self._readonly_connection(settings.QUERY_TIMEOUT_SECONDS) as conn:
                valid_cols = self._get_table_columns_map(conn, schema, table)

                for col in group_cols:
                    if col not in valid_cols:
                        raise ValidationError(f"Unknown group_by column '{col}'.")

                select_parts: list[str] = [self._quote_identifier(c) for c in group_cols]
                valid_order_targets = set(group_cols)

                for idx, agg in enumerate(aggs):
                    if agg.column != "*" and agg.column not in valid_cols:
                        raise ValidationError(f"Unknown aggregation column '{agg.column}'.")
                    if agg.column == "*" and agg.func != "count":
                        raise ValidationError("Only 'count' aggregation supports column='*'.")

                    alias = agg.alias or (
                        f"{agg.func}_rows" if agg.column == "*" else f"{agg.func}_{agg.column}"
                    )
                    if not _SAFE_ALIAS_RE.match(alias):
                        raise ValidationError(f"Invalid aggregation alias '{alias}'.")

                    q_alias = self._quote_identifier(alias)
                    valid_order_targets.add(alias)

                    if agg.column == "*":
                        expr = "COUNT(*)"
                    else:
                        q_col = self._quote_identifier(agg.column)
                        if agg.func == "count":
                            expr = f"COUNT({q_col})"
                        elif agg.func == "count_distinct":
                            expr = f"COUNT(DISTINCT {q_col})"
                        elif agg.func == "sum":
                            expr = f"SUM({q_col})"
                        elif agg.func == "avg":
                            expr = f"AVG({q_col})"
                        elif agg.func == "min":
                            expr = f"MIN({q_col})"
                        elif agg.func == "max":
                            expr = f"MAX({q_col})"
                        else:
                            raise ValidationError(f"Unsupported aggregation function '{agg.func}'.")
                    select_parts.append(f"{expr} AS {q_alias}")

                where_sql, params = self._build_where_clause(valid_cols, filters)
                group_sql = (
                    " GROUP BY " + ", ".join(self._quote_identifier(c) for c in group_cols)
                    if group_cols
                    else ""
                )

                order_sql = ""
                if order_by:
                    if order_by not in valid_order_targets:
                        raise ValidationError(
                            f"Unknown order_by '{order_by}'. Must be one of: {', '.join(sorted(valid_order_targets))}."
                        )
                    order_sql = f" ORDER BY {self._quote_identifier(order_by)} {direction}"

                table_ref = self._quote_table_ref(schema, table)
                sql_str = self._format_limited_select(
                    select_cols_sql=", ".join(select_parts),
                    table_ref=table_ref,
                    where_sql=where_sql,
                    group_sql=group_sql,
                    order_sql=order_sql,
                    limit=bounded_limit,
                )
                cursor = conn.execute(text(sql_str), params)
                return self._collect_result(
                    cursor,
                    sql=sql_str,
                    max_rows=bounded_limit,
                    start_time=start,
                    max_bytes=settings.MAX_RESULT_BYTES,
                )

        return await self._run_sync(_op)

    async def get_column_distinct_values(
        self,
        schema: str,
        table: str,
        column: str,
        *,
        limit: int = 25,
        include_nulls: bool = True,
    ) -> ColumnDistinctValuesResult:
        bounded_limit = max(1, min(limit, 100))

        def _op() -> ColumnDistinctValuesResult:
            start = time.perf_counter()
            with self._readonly_connection(settings.QUERY_TIMEOUT_SECONDS) as conn:
                valid_cols = self._get_table_columns_map(conn, schema, table)
                if column not in valid_cols:
                    raise ValidationError(f"Unknown column '{column}' on '{schema}.{table}'.")
                q_col = self._quote_identifier(column)
                table_ref = self._quote_table_ref(schema, table)
                where_sql = "" if include_nulls else f" WHERE {q_col} IS NOT NULL"
                sql_str = self._format_limited_select(
                    select_cols_sql=f"{q_col} AS value, COUNT(*) AS value_count",
                    table_ref=table_ref,
                    where_sql=where_sql,
                    group_sql=f" GROUP BY {q_col}",
                    order_sql=" ORDER BY value_count DESC",
                    limit=bounded_limit + 1,
                )
                raw_rows = conn.execute(text(sql_str)).fetchall()

            truncated = len(raw_rows) > bounded_limit
            items = [
                DistinctValueItem(value=serialize_cell_value(r[0]), count=int(r[1]))
                for r in raw_rows[:bounded_limit]
            ]
            return ColumnDistinctValuesResult(
                schema_name=schema,
                table_name=table,
                column_name=column,
                distinct_values=items,
                truncated=truncated,
                execution_ms=round((time.perf_counter() - start) * 1000, 2),
            )

        return await self._run_sync(_op)

    async def get_column_stats(
        self,
        schema: str,
        table: str,
        column: str,
    ) -> ColumnStatsResult:
        def _op() -> ColumnStatsResult:
            start = time.perf_counter()
            with self._readonly_connection(settings.QUERY_TIMEOUT_SECONDS) as conn:
                valid_cols = self._get_table_columns_map(conn, schema, table)
                if column not in valid_cols:
                    raise ValidationError(f"Unknown column '{column}' on '{schema}.{table}'.")

                data_type = str(valid_cols[column]["type"])
                lower_type = data_type.lower()
                hint = infer_semantic_hint(column, data_type)
                q_col = self._quote_identifier(column)
                table_ref = self._quote_table_ref(schema, table)

                numeric_agg = (
                    f", AVG(CAST({q_col} AS FLOAT)) AS avg_val, SUM(CAST({q_col} AS FLOAT)) AS sum_val"
                    if hint == "numeric"
                    else ", NULL AS avg_val, NULL AS sum_val"
                )
                supports_min_max = hint in {"numeric", "datetime", "text"} and not any(
                    bad in lower_type for bad in ("json", "xml", "array", "bytea", "uuid")
                )
                min_max_expr = (
                    f"MIN({q_col}) AS min_val, MAX({q_col}) AS max_val"
                    if supports_min_max
                    else "NULL AS min_val, NULL AS max_val"
                )
                sql_str = (
                    f"SELECT COUNT(*) AS total_rows, "
                    f"COUNT({q_col}) AS non_null_count, "
                    f"COUNT(DISTINCT {q_col}) AS distinct_count, "
                    f"{min_max_expr}{numeric_agg} "
                    f"FROM {table_ref}"
                )
                row = conn.execute(text(sql_str)).one()

            total_rows = int(row.total_rows or 0)
            non_null = int(row.non_null_count or 0)
            return ColumnStatsResult(
                schema_name=schema,
                table_name=table,
                column_name=column,
                data_type=data_type,
                total_rows=total_rows,
                non_null_count=non_null,
                null_count=max(0, total_rows - non_null),
                distinct_count=int(row.distinct_count or 0),
                min_value=serialize_cell_value(row.min_val),
                max_value=serialize_cell_value(row.max_val),
                avg_value=round(float(row.avg_val), 6) if row.avg_val is not None else None,
                sum_value=round(float(row.sum_val), 6) if row.sum_val is not None else None,
                execution_ms=round((time.perf_counter() - start) * 1000, 2),
            )

        return await self._run_sync(_op)

    async def close(self) -> None:
        await self._run_sync(self._engine.dispose)

    def _wrap_connection_error(self, exc: Exception, action: str) -> DatabaseConnectionError:
        return DatabaseConnectionError(f"Database {action} failed ({type(exc).__name__}).")
