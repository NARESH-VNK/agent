"""Structured logging configuration with automatic secret redaction."""

import logging

from src.utils.redaction import redact_sensitive_text


class SecretRedactingFilter(logging.Filter):
    """Logging filter that scrubs connection strings and secrets before output."""

    def filter(self, record: logging.LogRecord) -> bool:
        if isinstance(record.msg, str):
            record.msg = redact_sensitive_text(record.msg)
        if record.args:
            if isinstance(record.args, tuple):
                record.args = tuple(
                    redact_sensitive_text(arg) if isinstance(arg, str) else arg
                    for arg in record.args
                )
            elif isinstance(record.args, dict):
                record.args = {
                    key: redact_sensitive_text(val) if isinstance(val, str) else val
                    for key, val in record.args.items()
                }
        return True


def configure_logging(level: str = "INFO") -> None:
    """Configure root logging with secret redaction."""
    root_logger = logging.getLogger()
    numeric_level = getattr(logging, level.upper(), logging.INFO)
    root_logger.setLevel(numeric_level)

    if not root_logger.handlers:
        handler = logging.StreamHandler()
        handler.setFormatter(
            logging.Formatter("%(asctime)s | %(levelname)s | %(name)s | %(message)s")
        )
        root_logger.addHandler(handler)

    for handler in root_logger.handlers:
        if not any(isinstance(flt, SecretRedactingFilter) for flt in handler.filters):
            handler.addFilter(SecretRedactingFilter())
