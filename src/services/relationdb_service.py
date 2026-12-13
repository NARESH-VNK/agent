"""Service class integrating relationdb in-memory manager with FastAPI routers."""

from src.helpers.relationdb_helper import RelationDBHelper
from src.relationdb.cache import InMemoryRelationDBManager, relationdb_manager
from src.relationdb.models import ConnectionHealthInfo, DatabaseOverview
from src.schemas.relationdb import (
    ConnectDatabaseRequest,
    ConnectionStatusResponse,
    DisconnectResponse,
    TablesListResponse,
)


class RelationDBService:
    """Orchestrates connection acceptance, validation, and in-memory caching."""

    def __init__(
        self,
        *,
        manager: InMemoryRelationDBManager | None = None,
        helper: RelationDBHelper | None = None,
    ) -> None:
        self._manager = manager or relationdb_manager
        self._helper = helper or RelationDBHelper()

    async def connect(self, payload: ConnectDatabaseRequest) -> ConnectionStatusResponse:
        summary = await self._manager.connect_and_cache(
            payload.connection_url,
            variant=payload.variant,
            discover_schema=payload.discover_schema,
        )
        entry = self._manager.get_active_entry(summary.connection_id)
        return self._helper.build_status_response(summary, entry)

    def get_status(self) -> ConnectionStatusResponse:
        summary = self._manager.get_status()
        entry = self._manager.get_active_entry() if summary is not None else None
        return self._helper.build_status_response(summary, entry)

    async def test_connection(self) -> ConnectionHealthInfo:
        return await self._manager.test_active()

    async def refresh_schema(self) -> ConnectionStatusResponse:
        summary = await self._manager.refresh_active_catalog()
        entry = self._manager.get_active_entry(summary.connection_id)
        return self._helper.build_status_response(summary, entry)

    async def get_tables(
        self,
        *,
        schema: str | None = None,
        include_views: bool = True,
    ) -> TablesListResponse:
        entry = self._helper.ensure_connected(self._manager)
        catalog = await self._manager.ensure_catalog_loaded(entry)
        tables = catalog.list_tables(schema=schema, include_views=include_views)
        return self._helper.build_tables_response(entry, tables, schema_filter=schema)

    async def get_overview(self) -> DatabaseOverview:
        entry = self._helper.ensure_connected(self._manager)
        catalog = await self._manager.ensure_catalog_loaded(entry)
        if catalog.overview is not None:
            return catalog.overview
        return await entry.connector.get_database_overview()

    async def disconnect(self) -> DisconnectResponse:
        removed = await self._manager.disconnect()
        return DisconnectResponse(
            disconnected=removed,
            message=(
                "Cached database connection cleared from memory."
                if removed
                else "No active cached database connection to clear."
            ),
        )
