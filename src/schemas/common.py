"""Shared API response schemas."""

from typing import Literal

from pydantic import BaseModel

from src.relationdb.models import RelationalDBVariant


class HealthResponse(BaseModel):
    """Application and MCP server readiness status."""

    status: Literal["ok"]
    app: str
    version: str
    environment: str
    api_port: int
    mcp_port: int
    connection_cached: bool
    cached_variant: RelationalDBVariant | None = None
    openai_configured: bool = False


class ErrorResponse(BaseModel):
    """Consistent error payload returned to API callers."""

    error_code: str
    detail: str


class MessageResponse(BaseModel):
    """Simple confirmation payload."""

    message: str
