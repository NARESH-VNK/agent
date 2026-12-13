"""In-memory connection cache and lifecycle manager (no disk/DB persistence)."""

import asyncio
import logging
import uuid
from collections import OrderedDict
from dataclasses import dataclass, field
from datetime import datetime, timezone

from src.config import settings
from src.core.exceptions import NotFoundError
from src.relationdb.base import BaseRelationalConnector
from src.relationdb.catalog import SchemaCatalog
from src.relationdb.models import (
    ConnectionHealthInfo,
    ConnectionSummary,
    QueryResultData,
    RelationalDBVariant,
    SQLValidationResult,
    SchemaRefreshDiff,
)
from src.relationdb.registry import ConnectorRegistry
from src.relationdb.sql_safety import SQLSafetyValidator
from src.relationdb.validator import parse_and_validate_connection_url

logger = logging.getLogger(__name__)


@dataclass
class CachedConnectionEntry:
    """In-memory state for the active validated relational DB connection."""

    connection_id: str
    connector: BaseRelationalConnector
    catalog: SchemaCatalog
    cached_at: datetime
    last_tested_at: datetime
    last_health: ConnectionHealthInfo
    query_results: OrderedDict[str, QueryResultData] = field(default_factory=OrderedDict)

    def to_summary(self) -> ConnectionSummary:
        creds = self.connector.credentials
        return ConnectionSummary(
            connection_id=self.connection_id,
            variant=creds.variant,
            dialect=creds.dialect,
            host=creds.host,
            port=creds.port,
            database=creds.database,
            username=creds.username,
            ssl_enabled=creds.ssl_enabled,
            redacted_url=creds.redacted_url,
            status="connected" if self.last_health.ok else "error",
            server_version=self.last_health.server_version,
            cached_at=self.cached_at,
            last_tested_at=self.last_tested_at,
            catalog_version=self.catalog.version,
            catalog_refreshed_at=self.catalog.refreshed_at,
        )

    def store_query_result(self, result: QueryResultData) -> None:
        self.query_results[result.query_id] = result
        self.query_results.move_to_end(result.query_id)
        while len(self.query_results) > settings.MAX_CACHED_QUERY_RESULTS:
            self.query_results.popitem(last=False)


class InMemoryRelationDBManager:
    """Caches the validated relational DB connection in process memory until restart."""

    def __init__(self) -> None:
        self._lock = asyncio.Lock()
        self._active: CachedConnectionEntry | None = None
        self._sql_validator = SQLSafetyValidator()

    async def connect_and_cache(
        self,
        connection_url: str,
        *,
        variant: RelationalDBVariant | None = None,
        discover_schema: bool = True,
    ) -> ConnectionSummary:
        """Validate connection string, test live DB, optionally discover schema, and cache in memory."""
        credentials = parse_and_validate_connection_url(
            connection_url,
            requested_variant=variant,
        )
        logger.info(
            "[DB:CONNECT] Validated variant=%s | dialect=%s | target=%s",
            credentials.variant.value,
            credentials.dialect,
            credentials.redacted_url,
        )
        connector = ConnectorRegistry.create(credentials)

        try:
            health = await connector.test_connection()
            catalog = SchemaCatalog()
            if discover_schema:
                await catalog.refresh(connector)
        except Exception:
            await connector.close()
            raise

        logger.info(
            "[DB:CACHED] variant=%s | tables=%d | schemas=%d | latency_ms=%.1f",
            credentials.variant.value,
            len(catalog.tables),
            len(catalog.schemas),
            health.latency_ms,
        )

        now = datetime.now(timezone.utc)
        entry = CachedConnectionEntry(
            connection_id=str(uuid.uuid4()),
            connector=connector,
            catalog=catalog,
            cached_at=now,
            last_tested_at=now,
            last_health=health,
        )

        async with self._lock:
            previous = self._active
            self._active = entry

        if previous is not None:
            await previous.connector.close()

        return entry.to_summary()

    def get_active_entry(self, connection_id: str | None = None) -> CachedConnectionEntry:
        """Return the cached connection entry or raise NotFoundError if none is active."""
        if self._active is None:
            raise NotFoundError(
                "No relational database connection is currently cached in memory. "
                "Submit a connection string first."
            )
        if connection_id and connection_id != self._active.connection_id:
            raise NotFoundError(
                f"Connection '{connection_id}' was not found in the active in-memory cache."
            )
        return self._active

    def get_status(self) -> ConnectionSummary | None:
        """Return summary of the active cached connection, or None if not connected."""
        if self._active is None:
            return None
        return self._active.to_summary()

    async def test_active(self, connection_id: str | None = None) -> ConnectionHealthInfo:
        """Re-test the currently cached database connection."""
        entry = self.get_active_entry(connection_id)
        health = await entry.connector.test_connection()
        entry.last_health = health
        entry.last_tested_at = datetime.now(timezone.utc)
        return health

    async def refresh_active_catalog(self, connection_id: str | None = None) -> ConnectionSummary:
        """Refresh the in-memory schema catalog from the connected database."""
        entry = self.get_active_entry(connection_id)
        await entry.catalog.refresh(entry.connector)
        return entry.to_summary()

    async def refresh_active_catalog_with_diff(
        self,
        connection_id: str | None = None,
    ) -> SchemaRefreshDiff:
        """Refresh the in-memory schema catalog and return added/removed tables."""
        entry = self.get_active_entry(connection_id)
        return await entry.catalog.refresh_with_diff(entry.connector)

    async def ensure_catalog_loaded(self, entry: CachedConnectionEntry) -> SchemaCatalog:
        """Populate catalog lazily if initial connect skipped full discovery."""
        if entry.catalog.version == 0:
            await entry.catalog.refresh(entry.connector)
        return entry.catalog

    async def validate_sql(
        self,
        sql: str,
        *,
        connection_id: str | None = None,
    ) -> SQLValidationResult:
        """Validate SQL against the active dialect and discovered catalog tables."""
        entry = self.get_active_entry(connection_id)
        catalog = await self.ensure_catalog_loaded(entry)
        return self._sql_validator.validate(
            sql,
            dialect=entry.connector.dialect,
            allowed_tables=catalog.allowed_tables,
        )

    async def disconnect(self) -> bool:
        """Close and clear the cached connection from memory."""
        async with self._lock:
            previous = self._active
            self._active = None
        if previous is None:
            return False
        logger.info("[DB:DISCONNECT] Clearing cached connection (%s)", previous.connector.redacted_url)
        await previous.connector.close()
        return True


relationdb_manager = InMemoryRelationDBManager()
