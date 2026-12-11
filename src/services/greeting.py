"""Greeting application logic."""

from src.schemas.hello import HelloResponse
from src.utils.text import normalize_name


class GreetingService:
    """Builds greeting responses."""

    def greet(self, name: str) -> HelloResponse:
        clean_name = normalize_name(name)
        return HelloResponse(message=f"Hello, {clean_name}!")
