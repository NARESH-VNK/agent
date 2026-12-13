"""FastAPI routes for validating and caching a relational DB connection in memory."""

from fastapi import APIRouter, Query, status

from src.relationdb.models import ConnectionHealthInfo, DatabaseOverview
from src.schemas.relationdb import (
    ConnectDatabaseRequest,
    ConnectionStatusResponse,
    DisconnectResponse,
    TablesListResponse,
)
from src.services.relationdb_service import RelationDBService

router = APIRouter(prefix="/api/v1/relationdb", tags=["relationdb"])
_relationdb_service = RelationDBService()


@router.post(
    "/connect",
    response_model=ConnectionStatusResponse,
    status_code=status.HTTP_200_OK,
)
async def connect_database(payload: ConnectDatabaseRequest) -> ConnectionStatusResponse:
    """Validate a relational DB URL, test live access, cache it in memory, and return valid tables."""
    return await _relationdb_service.connect(payload)


@router.get("/status", response_model=ConnectionStatusResponse)
async def get_connection_status() -> ConnectionStatusResponse:
    """Return current in-memory connection status and cached tables without exposing credentials."""
    return _relationdb_service.get_status()


@router.get("/tables", response_model=TablesListResponse)
async def list_valid_tables(
    schema: str | None = Query(default=None, description="Optional schema name filter"),
    include_views: bool = Query(default=True, description="Include database views alongside base tables"),
) -> TablesListResponse:
    """Return the validated list of accessible tables and views for the cached connection."""
    return await _relationdb_service.get_tables(schema=schema, include_views=include_views)


@router.post("/test", response_model=ConnectionHealthInfo)
async def test_cached_connection() -> ConnectionHealthInfo:
    """Re-test live connectivity for the currently cached database connection."""
    return await _relationdb_service.test_connection()


@router.post("/refresh", response_model=ConnectionStatusResponse)
async def refresh_cached_schema() -> ConnectionStatusResponse:
    """Refresh the in-memory schema catalog and tables list from the connected database."""
    return await _relationdb_service.refresh_schema()


@router.get("/overview", response_model=DatabaseOverview)
async def get_database_overview() -> DatabaseOverview:
    """Return high-level schemas and table/view counts for the cached connection."""
    return await _relationdb_service.get_overview()


@router.delete("/connection", response_model=DisconnectResponse)
async def disconnect_database() -> DisconnectResponse:
    """Close and clear the cached database connection from memory."""
    return await _relationdb_service.disconnect()
