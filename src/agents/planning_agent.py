"""Query Planning Agent node: creates a structured analysis plan before SQL generation."""

import json
from typing import Any

from src.agents.prompts import PLANNING_AGENT_SYSTEM_PROMPT
from src.agents.state import AgentState, AgentTraceItem, QueryPlanOutput
from src.services.llm_service import AsyncOpenAIService


async def run_query_planning_node(
    state: AgentState,
    *,
    llm: AsyncOpenAIService,
) -> dict[str, Any]:
    """Convert question + discovered metadata into a structured analysis plan."""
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
        "step_count": int(state.get("step_count", 0)) + 1,
    }
    if plan.needs_clarification and plan.clarification_question:
        updates["status"] = "clarification_needed"
        updates["clarification_question"] = plan.clarification_question
        updates["final_answer"] = plan.clarification_question

    return updates
