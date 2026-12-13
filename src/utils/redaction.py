"""Shared secret-redaction utilities."""

import re

_REDACTION_PATTERNS: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"(Bearer\s+)[A-Za-z0-9._-]+", re.IGNORECASE), r"\1[REDACTED]"),
    (re.compile(r"(sk-[A-Za-z0-9_-]{12,})"), "[REDACTED_API_KEY]"),
    (re.compile(r"([a-zA-Z0-9+._-]+://[^:\s/@]+:)([^@\s]+)(@)"), r"\1***\3"),
    (re.compile(r"(password\s*[=:]\s*)([^\s,;&]+)", re.IGNORECASE), r"\1[REDACTED]"),
)


def redact_sensitive_text(text: str) -> str:
    """Mask connection passwords and bearer tokens in strings and logs."""
    masked = text
    for pattern, replacement in _REDACTION_PATTERNS:
        masked = pattern.sub(replacement, masked)
    return masked
