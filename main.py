"""DataPilot AI application entry point running FastAPI (5000) and MCP server (2000)."""

import asyncio
import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import uvicorn
from fastapi import FastAPI, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from src.config import HOST, PORT, settings
from src.core.exceptions import AppError
from src.core.logging import configure_logging
from src.mcp.server import mcp_server
from src.relationdb.cache import relationdb_manager
from src.routers import router
from src.schemas.common import ErrorResponse

configure_logging(settings.LOG_LEVEL)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    """Optionally preload DEFAULT_CONNECTION_URL at startup and dispose pools on shutdown."""
    if settings.DEFAULT_CONNECTION_URL and settings.DEFAULT_CONNECTION_URL.strip():
        try:
            summary = await relationdb_manager.connect_and_cache(
                settings.DEFAULT_CONNECTION_URL.strip()
            )
            logger.info(
                "Preloaded default %s connection into memory (%s).",
                summary.variant.value,
                summary.redacted_url,
            )
        except Exception as exc:
            logger.warning("Startup connection preload skipped (%s).", type(exc).__name__)
    yield
    await relationdb_manager.disconnect()


def create_app() -> FastAPI:
    """Build and configure the FastAPI application instance."""
    application = FastAPI(
        title=settings.APP_NAME,
        version=settings.APP_VERSION,
        lifespan=lifespan,
    )

    application.add_middleware(
        CORSMiddleware,
        allow_origins=settings.CORS_ORIGINS,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @application.exception_handler(AppError)
    async def handle_app_error(_request: Request, exc: AppError) -> JSONResponse:
        body = ErrorResponse(error_code=exc.error_code, detail=exc.message)
        return JSONResponse(status_code=exc.status_code, content=body.model_dump())

    @application.exception_handler(Exception)
    async def handle_unexpected_error(_request: Request, exc: Exception) -> JSONResponse:
        logger.exception("Unhandled application error: %s", type(exc).__name__)
        body = ErrorResponse(error_code="internal_error", detail="An unexpected error occurred.")
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content=body.model_dump(),
        )

    application.include_router(router)
    return application


app = create_app()


async def serve_all() -> None:
    """Run FastAPI API (port 5000) and MCP server (port 2000) in one shared process."""
    api_config = uvicorn.Config(
        app,
        host=HOST,
        port=PORT,
        log_level=settings.LOG_LEVEL.lower(),
    )
    mcp_config = uvicorn.Config(
        mcp_server.streamable_http_app(),
        host=settings.MCP_HOST,
        port=settings.MCP_PORT,
        log_level=settings.LOG_LEVEL.lower(),
    )

    api_server = uvicorn.Server(api_config)
    mcp_uvicorn = uvicorn.Server(mcp_config)
    logger.info(
        "Starting DataPilot API on %s:%s and MCP server on %s:%s%s",
        HOST,
        PORT,
        settings.MCP_HOST,
        settings.MCP_PORT,
        settings.MCP_PATH,
    )
    await asyncio.gather(api_server.serve(), mcp_uvicorn.serve())


if __name__ == "__main__":
    asyncio.run(serve_all())
