"""Abstract relational database connector interface."""

from abc import ABC, abstractmethod

from src.relationdb.models import (
    AggregationSpec,
    CheckConstraintInfo,
    ColumnDistinctValuesResult,
    ColumnStatsResult,
    ConnectionCredentials,
    ConnectionHealthInfo,
    DatabaseOverview,
    ExplainResult,
    ForeignKeyInfo,
    IndexInfo,
    PrimaryKeyInfo,
    QueryResultData,
    RelationalDBVariant,
    RowCountResult,
    SQLDialect,
    SchemaInfo,
    TableDescription,
    TableFilter,
    TableProfile,
    TableStats,
    TableSummary,
    UniqueConstraintInfo,
)


class BaseRelationalConnector(ABC):
    """Provider-neutral interface implemented by PostgreSQL/Supabase and SQL Server connectors."""

    def __init__(self, credentials: ConnectionCredentials) -> None:
        self.credentials = credentials

    @property
    def variant(self) -> RelationalDBVariant:
        return self.credentials.variant

    @property
    def dialect(self) -> SQLDialect:
        return self.credentials.dialect

    @property
    def redacted_url(self) -> str:
        return self.credentials.redacted_url

    @abstractmethod
    async def test_connection(self) -> ConnectionHealthInfo:
        """Verify live connectivity and read-only query execution."""

    @abstractmethod
    async def get_database_overview(self) -> DatabaseOverview:
        """Summarize server version, visible schemas, and table/view counts."""

    @abstractmethod
    async def list_schemas(self) -> list[SchemaInfo]:
        """List visible user schemas."""

    @abstractmethod
    async def list_tables(
        self,
        *,
        schema: str | None = None,
        include_views: bool = True,
    ) -> list[TableSummary]:
        """List tables and optionally views across one or all visible schemas."""

    @abstractmethod
    async def describe_table(self, schema: str, table: str) -> TableDescription:
        """Return full structural metadata for a table or view."""

    @abstractmethod
    async def get_primary_keys(self, schema: str, table: str) -> list[PrimaryKeyInfo]:
        """Return primary key metadata for a table."""

    @abstractmethod
    async def get_foreign_keys(self, schema: str, table: str) -> list[ForeignKeyInfo]:
        """Return declared foreign key relationships for a table."""

    @abstractmethod
    async def get_unique_constraints(self, schema: str, table: str) -> list[UniqueConstraintInfo]:
        """Return unique constraints for a table."""

    @abstractmethod
    async def get_check_constraints(self, schema: str, table: str) -> list[CheckConstraintInfo]:
        """Return check constraints for a table."""

    @abstractmethod
    async def get_indexes(self, schema: str, table: str) -> list[IndexInfo]:
        """Return index metadata for a table."""

    @abstractmethod
    async def get_table_stats(self, schema: str, table: str) -> TableStats:
        """Return safe row count estimates and storage stats for a table."""

    @abstractmethod
    async def count_rows(
        self,
        schema: str,
        table: str,
        *,
        filters: list[TableFilter] | None = None,
    ) -> RowCountResult:
        """Count rows in a table or view with optional parameterized column filters."""

    @abstractmethod
    async def preview_table(
        self,
        schema: str,
        table: str,
        *,
        limit: int = 10,
        offset: int = 0,
        columns: list[str] | None = None,
    ) -> QueryResultData:
        """Return bounded sample rows from a table or view."""

    @abstractmethod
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
        """Execute a structured, parameterized read query on a single table or view."""

    @abstractmethod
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
        """Execute a structured GROUP BY / aggregate query on a single table or view."""

    @abstractmethod
    async def profile_table(
        self,
        schema: str,
        table: str,
        *,
        sample_size: int = 1000,
    ) -> TableProfile:
        """Collect bounded statistical and semantic hints for a table."""

    @abstractmethod
    async def get_column_distinct_values(
        self,
        schema: str,
        table: str,
        column: str,
        *,
        limit: int = 25,
        include_nulls: bool = True,
    ) -> ColumnDistinctValuesResult:
        """Return top distinct values and row counts for a column."""

    @abstractmethod
    async def get_column_stats(
        self,
        schema: str,
        table: str,
        column: str,
    ) -> ColumnStatsResult:
        """Compute column-level summary stats (nulls, distinct, min/max, avg/sum if numeric)."""

    @abstractmethod
    async def execute_readonly_query(
        self,
        sql: str,
        *,
        max_rows: int = 500,
        timeout_seconds: int = 15,
        max_bytes: int = 1_048_576,
    ) -> QueryResultData:
        """Execute pre-validated read-only SQL with row, byte, and timeout limits."""

    @abstractmethod
    async def explain_query(
        self,
        sql: str,
        *,
        timeout_seconds: int = 15,
    ) -> ExplainResult:
        """Inspect query execution plan without returning table rows."""

    @abstractmethod
    async def close(self) -> None:
        """Dispose connection pools and release resources."""
