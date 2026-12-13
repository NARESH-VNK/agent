"""Typed Pydantic schemas and internal credential containers for relationdb."""

from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Any, Literal

from pydantic import BaseModel, Field


class RelationalDBVariant(str, Enum):
    """Only these three cloud-hosted relational database variants are accepted."""

    POSTGRESQL = "postgresql"
    SUPABASE = "supabase"
    MSSQL = "mssql"


SQLDialect = Literal["postgres", "tsql"]


@dataclass(frozen=True)
class ConnectionCredentials:
    """Internal-only credential holder; never serialized to API responses or logs."""

    variant: RelationalDBVariant
    dialect: SQLDialect
    host: str
    port: int
    database: str
    username: str
    password: str = field(repr=False)
    driver_url: str = field(repr=False)
    redacted_url: str
    ssl_enabled: bool = True
    connect_args: dict[str, Any] = field(default_factory=dict, repr=False)


class ConnectionSummary(BaseModel):
    """Safe, secret-free summary of a cached relational database connection."""

    connection_id: str
    variant: RelationalDBVariant
    dialect: SQLDialect
    host: str
    port: int
    database: str
    username: str
    ssl_enabled: bool
    redacted_url: str
    status: Literal["connected", "error"]
    server_version: str | None = None
    cached_at: datetime
    last_tested_at: datetime
    catalog_version: int = 0
    catalog_refreshed_at: datetime | None = None


class ConnectionHealthInfo(BaseModel):
    """Result of testing database connectivity and basic read access."""

    ok: bool
    variant: RelationalDBVariant
    dialect: SQLDialect
    server_version: str | None = None
    current_database: str | None = None
    current_user: str | None = None
    latency_ms: float
    message: str


class SchemaInfo(BaseModel):
    """Database schema metadata."""

    schema_name: str
    table_count: int | None = None
    view_count: int | None = None


class TableSummary(BaseModel):
    """Summary entry for a table or view."""

    schema_name: str
    table_name: str
    table_type: Literal["BASE TABLE", "VIEW"]
    estimated_rows: int | None = None
    comment: str | None = None


class ColumnInfo(BaseModel):
    """Column metadata inside a table or view."""

    name: str
    data_type: str
    nullable: bool
    default_value: str | None = None
    ordinal_position: int
    is_primary_key: bool = False
    is_foreign_key: bool = False
    comment: str | None = None


class PrimaryKeyInfo(BaseModel):
    """Primary key constraint metadata."""

    constraint_name: str | None = None
    columns: list[str]


class ForeignKeyInfo(BaseModel):
    """Declared foreign key constraint metadata."""

    constraint_name: str | None = None
    source_schema: str
    source_table: str
    source_columns: list[str]
    target_schema: str
    target_table: str
    target_columns: list[str]


class UniqueConstraintInfo(BaseModel):
    """Unique constraint metadata."""

    constraint_name: str
    columns: list[str]


class CheckConstraintInfo(BaseModel):
    """Check constraint metadata."""

    constraint_name: str
    definition: str | None = None


class IndexInfo(BaseModel):
    """Index metadata."""

    index_name: str
    columns: list[str]
    is_unique: bool = False
    is_primary: bool = False
    index_type: str | None = None


class TableDescription(BaseModel):
    """Comprehensive structural description of a table or view."""

    schema_name: str
    table_name: str
    table_type: Literal["BASE TABLE", "VIEW"]
    comment: str | None = None
    columns: list[ColumnInfo]
    primary_keys: list[PrimaryKeyInfo] = Field(default_factory=list)
    foreign_keys: list[ForeignKeyInfo] = Field(default_factory=list)
    unique_constraints: list[UniqueConstraintInfo] = Field(default_factory=list)
    check_constraints: list[CheckConstraintInfo] = Field(default_factory=list)
    indexes: list[IndexInfo] = Field(default_factory=list)


class TableStats(BaseModel):
    """Safe, bounded table statistics."""

    schema_name: str
    table_name: str
    estimated_row_count: int | None = None
    exact_row_count: int | None = None
    column_count: int
    total_bytes: int | None = None


class ColumnProfile(BaseModel):
    """Bounded statistical profile for a single column."""

    column_name: str
    data_type: str
    null_count: int | None = None
    non_null_count: int | None = None
    distinct_count: int | None = None
    min_value: Any = None
    max_value: Any = None
    semantic_hint: Literal["identifier", "datetime", "numeric", "boolean", "text", "unknown"] = "unknown"


class TableProfile(BaseModel):
    """Bounded table profile with sample rows and column metrics."""

    schema_name: str
    table_name: str
    sampled_row_count: int
    estimated_total_rows: int | None = None
    columns: list[ColumnProfile]
    sample_rows: list[dict[str, Any]] = Field(default_factory=list)


class RelationshipInfo(BaseModel):
    """Table relationship with explicit provenance and confidence."""

    source_schema: str
    source_table: str
    source_columns: list[str]
    target_schema: str
    target_table: str
    target_columns: list[str]
    confidence: Literal["high", "medium", "low"]
    provenance: Literal["declared_fk", "naming_heuristic"]
    constraint_name: str | None = None
    note: str | None = None


class DatabaseOverview(BaseModel):
    """High-level summary of the connected relational database."""

    variant: RelationalDBVariant
    dialect: SQLDialect
    redacted_url: str
    server_version: str | None = None
    database_name: str
    schemas: list[SchemaInfo]
    total_tables: int
    total_views: int


class QueryResultData(BaseModel):
    """Bounded result payload returned from preview or read-only SQL execution."""

    query_id: str
    dialect: SQLDialect
    sql: str
    columns: list[str]
    rows: list[dict[str, Any]]
    row_count: int
    truncated: bool = False
    execution_ms: float
    executed_at: datetime


class ExplainResult(BaseModel):
    """Execution plan output from EXPLAIN / SHOWPLAN."""

    dialect: SQLDialect
    sql: str
    plan_lines: list[str]
    execution_ms: float


class SQLValidationResult(BaseModel):
    """Outcome of SQLGlot AST read-only and resource validation."""

    is_valid: bool
    dialect: SQLDialect
    statement_type: str | None = None
    referenced_tables: list[str] = Field(default_factory=list)
    normalized_sql: str | None = None
    errors: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)


class CatalogSearchHit(BaseModel):
    """Search result across discovered schemas, tables, and columns."""

    match_type: Literal["table", "view", "column"]
    schema_name: str
    table_name: str
    column_name: str | None = None
    data_type: str | None = None
    score: float


FilterOperator = Literal[
    "eq",
    "ne",
    "lt",
    "lte",
    "gt",
    "gte",
    "like",
    "ilike",
    "in",
    "is_null",
    "is_not_null",
]


class TableFilter(BaseModel):
    """Structured column filter bound safely via SQL parameters."""

    column: str = Field(min_length=1, max_length=128)
    operator: FilterOperator = "eq"
    value: Any = None


AggregateFunction = Literal["count", "count_distinct", "sum", "avg", "min", "max"]


class AggregationSpec(BaseModel):
    """Structured aggregation metric over a column (or '*' for count)."""

    column: str = Field(default="*", min_length=1, max_length=128)
    func: AggregateFunction = "count"
    alias: str | None = Field(default=None, max_length=128)


class RowCountResult(BaseModel):
    """Exact row count result for a table or filtered table slice."""

    schema_name: str
    table_name: str
    row_count: int
    filtered: bool = False
    execution_ms: float


class DistinctValueItem(BaseModel):
    """Distinct column value paired with its frequency."""

    value: Any
    count: int


class ColumnDistinctValuesResult(BaseModel):
    """Top distinct values and frequencies for a column."""

    schema_name: str
    table_name: str
    column_name: str
    distinct_values: list[DistinctValueItem]
    truncated: bool = False
    execution_ms: float


class ColumnStatsResult(BaseModel):
    """Aggregate statistics computed on a single column."""

    schema_name: str
    table_name: str
    column_name: str
    data_type: str
    total_rows: int
    non_null_count: int
    null_count: int
    distinct_count: int
    min_value: Any = None
    max_value: Any = None
    avg_value: float | None = None
    sum_value: float | None = None
    execution_ms: float


class SchemaRefreshDiff(BaseModel):
    """Summary of schema catalog changes after a refresh."""

    catalog_version: int
    total_tables: int
    total_views: int
    added_tables: list[str] = Field(default_factory=list)
    removed_tables: list[str] = Field(default_factory=list)


class SchemaContextTable(BaseModel):
    """Compact LLM-ready description of one table or view."""

    schema_name: str
    table_name: str
    table_type: Literal["BASE TABLE", "VIEW"]
    estimated_rows: int | None = None
    columns: list[ColumnInfo]
    primary_keys: list[str] = Field(default_factory=list)
    foreign_keys: list[ForeignKeyInfo] = Field(default_factory=list)


class SchemaContextResult(BaseModel):
    """Compact metadata bundle for LLM query planning without hardcoding."""

    variant: RelationalDBVariant
    dialect: SQLDialect
    catalog_version: int
    tables: list[SchemaContextTable]
    relationships: list[RelationshipInfo] = Field(default_factory=list)
