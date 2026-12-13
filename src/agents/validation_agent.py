"""Data Validation Agent node: inspects query results for completeness and caveats."""

import json
from typing import Any

from src.agents.prompts import VALIDATION_AGENT_SYSTEM_PROMPT
from src.agents.state import AgentState, AgentTraceItem, DataValidationOutput
from src.services.llm_service import AsyncOpenAIService


async def run_data_validation_node(
    state: AgentState,
    *,
    llm: AsyncOpenAIService,
) -> dict[str, Any]:
    """Verify returned rows match the user's question and capture caveats."""
    trace = list(state.get("trace") or [])
    query_result = state.get("query_result") or {}
    rows = query_result.get("rows") or []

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

    trace.append(
        AgentTraceItem(
            step="data_validation",
            status="retry" if (validation.needs_retry and not validation.is_sufficient) else "completed",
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
        "step_count": int(state.get("step_count", 0)) + 1,
    }
