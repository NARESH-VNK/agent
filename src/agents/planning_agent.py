"""Query Planning Agent node: creates a structured analysis plan before SQL generation."""

import json
import logging
from typing import Any

from src.agents.logging_utils import log_agent_done, log_agent_start
from src.agents.prompts import PLANNING_AGENT_SYSTEM_PROMPT
from src.agents.state import AgentState, AgentTraceItem, QueryPlanOutput
from src.services.llm_service import AsyncOpenAIService

logger = logging.getLogger(__name__)


async def run_query_planning_node(
    state: AgentState,
    *,
    llm: AsyncOpenAIService,
) -> dict[str, Any]:
    """Convert question + discovered metadata into a structured analysis plan."""
    step_num = int(state.get("step_count", 0)) + 1
    started_at = log_agent_start(
        logger,
        step_num=step_num,
        agent_name="query_planning",
        detail=f"candidates={state.get('candidate_resources', [])}",
    )

    trace = list(state.get("trace") or [])

    plan = await llm.structured_invoke(
        QueryPlanOutput,
        system_prompt=PLANNING_AGENT_SYSTEM_PROMPT,
        user_prompt=json.dumps(
            {
                "question": state["question"],
                "database_dialect": state.get("database_dialect"),
                "candidate_resources": state.get("candidate_resources", []),
                "schema_context": state.get("schema_context", {}),
                "distinct_samples": state.get("distinct_samples", {}),
            },
            default=str,
        ),
    )

    assumptions = list(state.get("assumptions") or [])
    for item in plan.assumptions:
        if item not in assumptions:
            assumptions.append(item)

    log_agent_done(
        logger,
        step_num=step_num,
        agent_name="query_planning",
        started_at=started_at,
        detail=(
            f"intent={plan.intent!r} | metrics={plan.metrics} | "
            f"needs_clarification={plan.needs_clarification}"
        ),
    )

    trace.append(
        AgentTraceItem(
            step="query_planning",
            status="completed",
            summary=f"Planned query intent: {plan.intent}",
            tools_called=[],
        ).model_dump()
    )

    updates: dict[str, Any] = {
        "analysis_plan": plan.model_dump(),
        "assumptions": assumptions,
        "trace": trace,
        "step_count": step_num,
    }
    if plan.needs_clarification and plan.clarification_question:
        updates["status"] = "clarification_needed"
        updates["clarification_question"] = plan.clarification_question
        updates["final_answer"] = plan.clarification_question

    return updates
