"""API router registration."""

from fastapi import APIRouter

from src.routers.hello import router as hello_router

router = APIRouter()
router.include_router(hello_router)
