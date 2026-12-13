"""Typed application exceptions mapped to safe HTTP and MCP errors."""

from fastapi import status


class AppError(Exception):
    """Base application error carrying a safe client-facing message."""

    status_code: int = status.HTTP_400_BAD_REQUEST
    error_code: str = "app_error"

    def __init__(
        self,
        message: str,
        *,
        status_code: int | None = None,
        error_code: str | None = None,
    ) -> None:
        super().__init__(message)
        self.message = message
        if status_code is not None:
            self.status_code = status_code
        if error_code is not None:
            self.error_code = error_code


class ValidationError(AppError):
    status_code = status.HTTP_422_UNPROCESSABLE_CONTENT
    error_code = "validation_error"


class UnsupportedVariantError(AppError):
    status_code = status.HTTP_422_UNPROCESSABLE_CONTENT
    error_code = "unsupported_database_variant"


class DatabaseConnectionError(AppError):
    status_code = status.HTTP_502_BAD_GATEWAY
    error_code = "database_connection_failed"


class NotFoundError(AppError):
    status_code = status.HTTP_404_NOT_FOUND
    error_code = "not_found"


class SQLSafetyError(AppError):
    status_code = status.HTTP_400_BAD_REQUEST
    error_code = "sql_safety_violation"


class ConfigurationError(AppError):
    status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    error_code = "configuration_error"
