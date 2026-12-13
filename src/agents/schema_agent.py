"""Schema Understanding Agent node: selects candidate tables and probes distinct values via MCP."""

import json
import logging
from typing import Any

from src.agents.logging_utils import log_agent_done, log_agent_start
from src.agents.mcp_client import MCPToolBridge
from src.agents.prompts import SCHEMA_AGENT_SYSTEM_PROMPT
from src.agents.state import AgentState, AgentTraceItem, SchemaUnderstandingOutput
from src.services.llm_service import AsyncOpenAIService

logger = logging.getLogger(__name__)


async def run_schema_understanding_node(
    state: AgentState,
    *,
    llm: AsyncOpenAIService,
    mcp: MCPToolBridge,
) -> dict[str, Any]:
    """Identify relevant tables/columns and fetch distinct sample values for filter accuracy."""
    step_num = int(state.get("step_count", 0)) + 1
    started_at = log_agent_start(
        logger,
        step_num=step_num,
        agent_name="schema_understanding",
        detail=f"dialect={state.get('database_dialect')}",
    )

    tools_called: list[str] = []
    trace = list(state.get("trace") or [])
    schema_context = state.get("schema_context") or {}

    selection = await llm.structured_invoke(
        SchemaUnderstandingOutput,
        system_prompt=SCHEMA_AGENT_SYSTEM_PROMPT,
        user_prompt=json.dumps(
            {
                "question": state["question"],
                "schema_context": schema_context,
            },
            default=str,
        ),
    )

    distinct_samples: dict[str, list[dict[str, Any]]] = dict(state.get("distinct_samples") or {})
    for target in selection.inspect_distinct_columns[:3]:
        res = await mcp.call_tool(
            "get_column_distinct_values",
            {
                "schema": target.schema_name,
                "table": target.table_name,
                "column": target.column_name,
                "limit": 15,
                "include_nulls": False,
            },
        )
        tools_called.append("get_column_distinct_values")
        if res.get("distinct_values") is not None:
            key = f"{target.schema_name}.{target.table_name}.{target.column_name}"
            distinct_samples[key] = res["distinct_values"]

    assumptions = list(state.get("assumptions") or [])
    for uncertainty in selection.uncertainties:
        if uncertainty not in assumptions:
            assumptions.append(uncertainty)

    log_agent_done(
        logger,
        step_num=step_num,
        agent_name="schema_understanding",
        started_at=started_at,
        detail=(
            f"selected_tables={selection.selected_tables} | "
            f"probed_columns={list(distinct_samples.keys())} | tools={tools_called}"
        ),
    )

    trace.append(
        AgentTraceItem(
            step="schema_understanding",
            status="completed",
            summary=f"Selected resources: {', '.join(selection.selected_tables) or 'none'}",
            tools_called=tools_called,
        ).model_dump()
    )

    return {
        "candidate_resources": selection.selected_tables,
        "distinct_samples": distinct_samples,
        "assumptions": assumptions,
        "trace": trace,
        "step_count": step_num,
    }
