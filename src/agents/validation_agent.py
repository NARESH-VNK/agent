"""Data Validation Agent node: inspects query results for completeness and caveats."""

import json
import logging
from typing import Any

from src.agents.logging_utils import log_agent_done, log_agent_start
from src.agents.prompts import VALIDATION_AGENT_SYSTEM_PROMPT
from src.agents.state import AgentState, AgentTraceItem, DataValidationOutput
from src.services.llm_service import AsyncOpenAIService

logger = logging.getLogger(__name__)


async def run_data_validation_node(
    state: AgentState,
    *,
    llm: AsyncOpenAIService,
) -> dict[str, Any]:
    """Verify returned rows match the user's question and capture caveats."""
    step_num = int(state.get("step_count", 0)) + 1
    query_result = state.get("query_result") or {}
    rows = query_result.get("rows") or []

    started_at = log_agent_start(
        logger,
        step_num=step_num,
        agent_name="data_validation",
        detail=f"rows={query_result.get('row_count', 0)} | truncated={query_result.get('truncated', False)}",
    )

    trace = list(state.get("trace") or [])
    validation = await llm.structured_invoke(
        DataValidationOutput,
        system_prompt=VALIDATION_AGENT_SYSTEM_PROMPT,
        user_prompt=json.dumps(
            {
                "question": state["question"],
                "sql": state.get("generated_sql"),
                "columns": query_result.get("columns", []),
                "row_count": query_result.get("row_count", 0),
                "truncated": query_result.get("truncated", False),
                "sample_rows": rows[:25],
            },
            default=str,
        ),
    )

    result_retries = int(state.get("result_retries", 0))
    if validation.needs_retry and not validation.is_sufficient:
        result_retries += 1

    caveats = list(state.get("caveats") or [])
    for item in [*validation.issues, *validation.caveats]:
        if item not in caveats:
            caveats.append(item)

    if query_result.get("truncated") and "Results were truncated to the configured row/byte limit." not in caveats:
        caveats.append("Results were truncated to the configured row/byte limit.")

    will_retry = validation.needs_retry and not validation.is_sufficient
    log_agent_done(
        logger,
        step_num=step_num,
        agent_name="data_validation",
        started_at=started_at,
        status="RETRY" if will_retry else "DONE",
        detail=f"sufficient={validation.is_sufficient} | issues={validation.issues}",
    )

    trace.append(
        AgentTraceItem(
            step="data_validation",
            status="retry" if will_retry else "completed",
            summary=(
                "Result validation passed"
                if validation.is_sufficient
                else f"Result check flagged issues: {'; '.join(validation.issues) or 'insufficient data'}"
            ),
            tools_called=[],
        ).model_dump()
    )

    return {
        "result_validation": validation.model_dump(),
        "result_retries": result_retries,
        "caveats": caveats,
        "trace": trace,
        "step_count": step_num,
    }
