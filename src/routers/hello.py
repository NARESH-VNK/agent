"""Simple greeting endpoint."""

from fastapi import APIRouter, Query

from src.schemas.hello import HelloResponse
from src.services.greeting import GreetingService

router = APIRouter(tags=["greeting"])
greeting_service = GreetingService()


@router.get("/hello", response_model=HelloResponse)
def hello(name: str = Query(default="World", min_length=1, max_length=80)) -> HelloResponse:
    """Return a greeting for the supplied name."""
    return greeting_service.greet(name)
