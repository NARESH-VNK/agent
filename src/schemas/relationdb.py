"""Pydantic request and response schemas for relational DB connections."""

from pydantic import BaseModel, Field

from src.relationdb.models import (
    ConnectionSummary,
    RelationalDBVariant,
    SchemaInfo,
    TableSummary,
)


class ConnectDatabaseRequest(BaseModel):
    """Payload submitted once from UI to validate and cache a relational DB URL."""

    connection_url: str = Field(
        min_length=10,
        max_length=2048,
        description=(
            "Database connection string for Supabase (pooler/direct), PostgreSQL "
            "(cloud or local), or Microsoft SQL Server (cloud or local)."
        ),
    )
    variant: RelationalDBVariant | None = Field(
        default=None,
        description="Optional explicit provider variant: supabase, postgresql, or mssql.",
    )
    discover_schema: bool = Field(
        default=True,
        description="Whether to populate the in-memory schemas and tables list immediately.",
    )


class ConnectionStatusResponse(BaseModel):
    """Current in-memory connection status and discovered tables without exposing credentials."""

    connected: bool
    allowed_variants: list[RelationalDBVariant] = [
        RelationalDBVariant.SUPABASE,
        RelationalDBVariant.POSTGRESQL,
        RelationalDBVariant.MSSQL,
    ]
    connection: ConnectionSummary | None = None
    schemas: list[SchemaInfo] = Field(default_factory=list)
    total_tables: int = 0
    total_views: int = 0
    tables: list[TableSummary] = Field(default_factory=list)


class TablesListResponse(BaseModel):
    """List of discovered valid tables and views for the cached connection."""

    variant: RelationalDBVariant
    schema_filter: str | None = None
    total_tables: int
    total_views: int
    tables: list[TableSummary]


class DisconnectResponse(BaseModel):
    """Confirmation of clearing the cached connection from memory."""

    disconnected: bool
    message: str
