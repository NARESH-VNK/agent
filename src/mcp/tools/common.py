"""Shared helpers for MCP tool error formatting."""

import logging
from typing import Any

from src.core.exceptions import AppError
from src.utils.redaction import redact_sensitive_text

logger = logging.getLogger(__name__)


def safe_tool_error(exc: Exception) -> dict[str, Any]:
    """Convert exceptions into structured, secret-free MCP tool error payloads."""
    if isinstance(exc, AppError):
        return {
            "ok": False,
            "error_code": exc.error_code,
            "error": redact_sensitive_text(exc.message),
        }
    logger.warning("MCP tool execution failed (%s)", type(exc).__name__)
    return {
        "ok": False,
        "error_code": "tool_execution_failed",
        "error": f"Operation failed ({type(exc).__name__}).",
    }
