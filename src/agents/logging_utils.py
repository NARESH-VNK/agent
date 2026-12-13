"""Consistent step-level console logging helpers for LangGraph agents."""

import logging
import time


def log_agent_start(
    logger: logging.Logger,
    *,
    step_num: int,
    agent_name: str,
    detail: str = "",
) -> float:
    """Log when an agent/node begins executing and return start timestamp."""
    suffix = f" | {detail}" if detail else ""
    logger.info("[AGENT:%s] step=%d | START%s", agent_name, step_num, suffix)
    return time.perf_counter()


def log_agent_done(
    logger: logging.Logger,
    *,
    step_num: int,
    agent_name: str,
    started_at: float,
    detail: str = "",
    status: str = "DONE",
    level: int = logging.INFO,
) -> None:
    """Log completion status, duration, and key outcome for an agent/node."""
    elapsed_ms = round((time.perf_counter() - started_at) * 1000, 1)
    suffix = f" | {detail}" if detail else ""
    logger.log(
        level,
        "[AGENT:%s] step=%d | %s (%.1f ms)%s",
        agent_name,
        step_num,
        status,
        elapsed_ms,
        suffix,
    )


def log_route(
    logger: logging.Logger,
    *,
    from_node: str,
    to_node: str,
    reason: str = "",
) -> None:
    """Log conditional graph edge transitions."""
    suffix = f" | reason={reason}" if reason else ""
    logger.info("[WORKFLOW:ROUTE] %s -> %s%s", from_node, to_node, suffix)
