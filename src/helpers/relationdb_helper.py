"""Helper class supporting RelationDBService."""

from src.relationdb.cache import CachedConnectionEntry, InMemoryRelationDBManager
from src.relationdb.models import ConnectionSummary, TableSummary
from src.schemas.relationdb import ConnectionStatusResponse, TablesListResponse


class RelationDBHelper:
    """Builds safe status and table list responses without exposing credentials."""

    @staticmethod
    def build_status_response(
        summary: ConnectionSummary | None,
        entry: CachedConnectionEntry | None = None,
    ) -> ConnectionStatusResponse:
        if summary is None or entry is None:
            return ConnectionStatusResponse(
                connected=summary is not None,
                connection=summary,
            )

        tables = entry.catalog.tables
        total_tables = sum(1 for t in tables if t.table_type == "BASE TABLE")
        total_views = sum(1 for t in tables if t.table_type == "VIEW")
        return ConnectionStatusResponse(
            connected=True,
            connection=summary,
            schemas=entry.catalog.schemas,
            total_tables=total_tables,
            total_views=total_views,
            tables=tables,
        )

    @staticmethod
    def build_tables_response(
        entry: CachedConnectionEntry,
        tables: list[TableSummary],
        *,
        schema_filter: str | None = None,
    ) -> TablesListResponse:
        return TablesListResponse(
            variant=entry.connector.variant,
            schema_filter=schema_filter,
            total_tables=sum(1 for t in tables if t.table_type == "BASE TABLE"),
            total_views=sum(1 for t in tables if t.table_type == "VIEW"),
            tables=tables,
        )

    @staticmethod
    def ensure_connected(manager: InMemoryRelationDBManager) -> CachedConnectionEntry:
        return manager.get_active_entry()
