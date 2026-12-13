"""Health and readiness endpoints."""

from fastapi import APIRouter

from src.config import settings
from src.relationdb.cache import relationdb_manager
from src.schemas.common import HealthResponse
from src.services.llm_service import llm_service

router = APIRouter(tags=["health"])


@router.get("/health", response_model=HealthResponse)
async def health_check() -> HealthResponse:
    """Report FastAPI + MCP server status and in-memory connection state."""
    summary = relationdb_manager.get_status()
    return HealthResponse(
        status="ok",
        app=settings.APP_NAME,
        version=settings.APP_VERSION,
        environment=settings.ENVIRONMENT,
        api_port=settings.PORT,
        mcp_port=settings.MCP_PORT,
        connection_cached=summary is not None,
        cached_variant=summary.variant if summary else None,
        openai_configured=llm_service.is_configured,
    )
