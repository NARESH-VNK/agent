"""Text helpers shared by application components."""


def normalize_name(name: str) -> str:
    """Trim surrounding whitespace and use a friendly fallback if empty."""
    return name.strip() or "World"
