"""Supervisor Agent node: discovers schema context via MCP and routes the workflow."""

import json
import logging
from typing import Any

from src.agents.logging_utils import log_agent_done, log_agent_start
from src.agents.mcp_client import MCPToolBridge
from src.agents.prompts import SUPERVISOR_SYSTEM_PROMPT
from src.agents.state import AgentState, AgentTraceItem, SupervisorDecision
from src.services.llm_service import AsyncOpenAIService

logger = logging.getLogger(__name__)


async def run_supervisor_node(
    state: AgentState,
    *,
    llm: AsyncOpenAIService,
    mcp: MCPToolBridge,
) -> dict[str, Any]:
    """Inspect active connection schema context via MCP and decide workflow route."""
    step_num = int(state.get("step_count", 0)) + 1
    question = state["question"]
    started_at = log_agent_start(
        logger,
        step_num=step_num,
        agent_name="supervisor",
        detail=f"question={question[:120]!r}",
    )

    tools_called: list[str] = []
    trace = list(state.get("trace") or [])

    ctx = await mcp.call_tool("get_schema_context", {"question": question, "max_tables": 20})
    tools_called.append("get_schema_context")

    if ctx.get("ok") is False:
        err = ctx.get("error", "No active relational database connection.")
        log_agent_done(
            logger,
            step_num=step_num,
            agent_name="supervisor",
            started_at=started_at,
            status="FAILED",
            detail=f"error={err}",
            level=logging.WARNING,
        )
        trace.append(
            AgentTraceItem(
                step="supervisor",
                status="failed",
                summary=err,
                tools_called=tools_called,
            ).model_dump()
        )
        return {
            "route": "out_of_scope",
            "status": "failed",
            "error_state": err,
            "final_answer": err,
            "trace": trace,
            "step_count": step_num,
        }

    decision = await llm.structured_invoke(
        SupervisorDecision,
        system_prompt=SUPERVISOR_SYSTEM_PROMPT,
        user_prompt=json.dumps(
            {
                "question": question,
                "database_variant": ctx.get("variant"),
                "database_dialect": ctx.get("dialect"),
                "tables": [
                    {
                        "schema": t["schema_name"],
                        "table": t["table_name"],
                        "estimated_rows": t.get("estimated_rows"),
                        "columns": [c["name"] for c in t.get("columns", [])],
                    }
                    for t in ctx.get("tables", [])
                ],
                "relationships": ctx.get("relationships", []),
            },
            default=str,
        ),
    )

    if decision.needs_schema_refresh:
        await mcp.call_tool("refresh_schema", {})
        tools_called.append("refresh_schema")
        ctx = await mcp.call_tool("get_schema_context", {"question": question, "max_tables": 20})
        tools_called.append("get_schema_context")

    log_agent_done(
        logger,
        step_num=step_num,
        agent_name="supervisor",
        started_at=started_at,
        detail=f"route={decision.route} | tables={len(ctx.get('tables', []))} | tools={tools_called}",
    )

    trace.append(
        AgentTraceItem(
            step="supervisor",
            status="completed",
            summary=f"Routed to '{decision.route}': {decision.reason}",
            tools_called=tools_called,
        ).model_dump()
    )

    updates: dict[str, Any] = {
        "database_variant": ctx.get("variant", state.get("database_variant", "")),
        "database_dialect": ctx.get("dialect", state.get("database_dialect", "postgres")),
        "catalog_version": ctx.get("catalog_version", 1),
        "schema_context": ctx,
        "route": decision.route,
        "needs_schema_refresh": decision.needs_schema_refresh,
        "trace": trace,
        "step_count": step_num,
    }

    if decision.route == "clarify":
        updates["status"] = "clarification_needed"
        updates["clarification_question"] = (
            decision.clarification_question
            or "Could you clarify which tables, metrics, or time period you want to analyze?"
        )
        updates["final_answer"] = updates["clarification_question"]
    elif decision.route == "out_of_scope":
        updates["status"] = "rejected"
        updates["final_answer"] = decision.reason

    return updates
