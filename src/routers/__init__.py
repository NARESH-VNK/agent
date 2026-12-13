"""Top-level FastAPI router registry."""

from fastapi import APIRouter

from src.routers.analyst import router as analyst_router
from src.routers.health import router as health_router
from src.routers.relationdb import router as relationdb_router

router = APIRouter()
router.include_router(health_router)
router.include_router(relationdb_router)
router.include_router(analyst_router)

__all__ = ["router"]
