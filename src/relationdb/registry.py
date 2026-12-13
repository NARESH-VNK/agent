"""Connector registry mapping allowed variants to connector implementations."""

from src.core.exceptions import UnsupportedVariantError
from src.relationdb.base import BaseRelationalConnector
from src.relationdb.models import ConnectionCredentials, RelationalDBVariant
from src.relationdb.mssql_connector import SQLServerRelationalConnector
from src.relationdb.postgres_connector import PostgresRelationalConnector


class ConnectorRegistry:
    """Factory registry for the three allowed cloud relational DB variants."""

    _REGISTRY: dict[RelationalDBVariant, type[BaseRelationalConnector]] = {
        RelationalDBVariant.POSTGRESQL: PostgresRelationalConnector,
        RelationalDBVariant.SUPABASE: PostgresRelationalConnector,
        RelationalDBVariant.MSSQL: SQLServerRelationalConnector,
    }

    @classmethod
    def create(cls, credentials: ConnectionCredentials) -> BaseRelationalConnector:
        connector_cls = cls._REGISTRY.get(credentials.variant)
        if connector_cls is None:
            raise UnsupportedVariantError(
                f"No connector registered for database variant '{credentials.variant.value}'."
            )
        return connector_cls(credentials)
