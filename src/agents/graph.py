"""LangGraph StateGraph orchestrating the controlled multi-agent SQL analyst workflow."""

import logging
import time
from functools import partial
from typing import Any, Literal

from langgraph.graph import END, START, StateGraph

from src.agents.insight_agent import run_insight_response_node
from src.agents.logging_utils import log_route
from src.agents.mcp_client import MCPToolBridge
from src.agents.planning_agent import run_query_planning_node
from src.agents.schema_agent import run_schema_understanding_node
from src.agents.sql_agent import (
    run_mcp_execution_node,
    run_sql_generation_node,
    run_sql_validation_node,
)
from src.agents.state import AgentState
from src.agents.supervisor import run_supervisor_node
from src.agents.validation_agent import run_data_validation_node
from src.config import settings
from src.services.llm_service import AsyncOpenAIService, llm_service

logger = logging.getLogger(__name__)


def _route_after_supervisor(
    state: AgentState,
) -> Literal["schema_understanding", "sql_generation", "__end__"]:
    route = state.get("route")
    if state.get("status") in {"failed", "clarification_needed", "rejected"}:
        log_route(logger, from_node="supervisor", to_node="END", reason=str(state.get("status")))
        return "__end__"
    if route == "simple_query":
        log_route(logger, from_node="supervisor", to_node="sql_generation", reason="simple_query")
        return "sql_generation"
    if route == "full_analysis":
        log_route(logger, from_node="supervisor", to_node="schema_understanding", reason="full_analysis")
        return "schema_understanding"
    log_route(logger, from_node="supervisor", to_node="END", reason=f"route={route}")
    return "__end__"


def _route_after_planning(
    state: AgentState,
) -> Literal["sql_generation", "__end__"]:
    if state.get("status") == "clarification_needed":
        log_route(logger, from_node="query_planning", to_node="END", reason="clarification_needed")
        return "__end__"
    log_route(logger, from_node="query_planning", to_node="sql_generation", reason="plan_ready")
    return "sql_generation"


def _route_after_sql_validation(
    state: AgentState,
) -> Literal["mcp_execution", "sql_generation", "insight_response"]:
    validation = state.get("validation_result") or {}
    if validation.get("is_valid"):
        log_route(logger, from_node="sql_validation", to_node="mcp_execution", reason="ast_valid")
        return "mcp_execution"
    if (
        int(state.get("sql_retries", 0)) <= settings.MAX_SQL_CORRECTION_RETRIES
        and int(state.get("step_count", 0)) < settings.MAX_AGENT_STEPS
    ):
        log_route(
            logger,
            from_node="sql_validation",
            to_node="sql_generation",
            reason=f"retry={state.get('sql_retries', 0)}",
        )
        return "sql_generation"
    log_route(logger, from_node="sql_validation", to_node="insight_response", reason="retries_exhausted")
    return "insight_response"


def _route_after_execution(
    state: AgentState,
) -> Literal["data_validation", "sql_generation", "insight_response"]:
    if state.get("error_state"):
        if (
            int(state.get("sql_retries", 0)) <= settings.MAX_SQL_CORRECTION_RETRIES
            and int(state.get("step_count", 0)) < settings.MAX_AGENT_STEPS
        ):
            log_route(
                logger,
                from_node="mcp_execution",
                to_node="sql_generation",
                reason=f"exec_error_retry={state.get('sql_retries', 0)}",
            )
            return "sql_generation"
        log_route(logger, from_node="mcp_execution", to_node="insight_response", reason="exec_error_exhausted")
        return "insight_response"
    log_route(logger, from_node="mcp_execution", to_node="data_validation", reason="rows_returned")
    return "data_validation"


def _route_after_data_validation(
    state: AgentState,
) -> Literal["sql_generation", "insight_response"]:
    rv = state.get("result_validation") or {}
    if (
        not rv.get("is_sufficient", True)
        and rv.get("needs_retry")
        and int(state.get("result_retries", 0)) <= settings.MAX_RESULT_RETRIES
        and int(state.get("step_count", 0)) < settings.MAX_AGENT_STEPS
    ):
        log_route(
            logger,
            from_node="data_validation",
            to_node="sql_generation",
            reason=f"result_retry={state.get('result_retries', 0)}",
        )
        return "sql_generation"
    log_route(logger, from_node="data_validation", to_node="insight_response", reason="validated")
    return "insight_response"


def build_analyst_graph(
    *,
    llm: AsyncOpenAIService | None = None,
    mcp: MCPToolBridge | None = None,
):
    """Build and compile the bounded LangGraph analyst workflow."""
    active_llm = llm or llm_service
    active_mcp = mcp or MCPToolBridge()

    graph = StateGraph(AgentState)
    graph.add_node("supervisor", partial(run_supervisor_node, llm=active_llm, mcp=active_mcp))
    graph.add_node(
        "schema_understanding",
        partial(run_schema_understanding_node, llm=active_llm, mcp=active_mcp),
    )
    graph.add_node("query_planning", partial(run_query_planning_node, llm=active_llm))
    graph.add_node("sql_generation", partial(run_sql_generation_node, llm=active_llm))
    graph.add_node("sql_validation", partial(run_sql_validation_node, mcp=active_mcp))
    graph.add_node("mcp_execution", partial(run_mcp_execution_node, mcp=active_mcp))
    graph.add_node("data_validation", partial(run_data_validation_node, llm=active_llm))
    graph.add_node("insight_response", partial(run_insight_response_node, llm=active_llm))

    graph.add_edge(START, "supervisor")
    graph.add_conditional_edges(
        "supervisor",
        _route_after_supervisor,
        {
            "schema_understanding": "schema_understanding",
            "sql_generation": "sql_generation",
            "__end__": END,
        },
    )
    graph.add_edge("schema_understanding", "query_planning")
    graph.add_conditional_edges(
        "query_planning",
        _route_after_planning,
        {
            "sql_generation": "sql_generation",
            "__end__": END,
        },
    )
    graph.add_edge("sql_generation", "sql_validation")
    graph.add_conditional_edges(
        "sql_validation",
        _route_after_sql_validation,
        {
            "mcp_execution": "mcp_execution",
            "sql_generation": "sql_generation",
            "insight_response": "insight_response",
        },
    )
    graph.add_conditional_edges(
        "mcp_execution",
        _route_after_execution,
        {
            "data_validation": "data_validation",
            "sql_generation": "sql_generation",
            "insight_response": "insight_response",
        },
    )
    graph.add_conditional_edges(
        "data_validation",
        _route_after_data_validation,
        {
            "sql_generation": "sql_generation",
            "insight_response": "insight_response",
        },
    )
    graph.add_edge("insight_response", END)

    return graph.compile()


async def run_analysis_workflow(
    *,
    question: str,
    connection_id: str,
    database_variant: str,
    database_dialect: str,
    catalog_version: int,
    max_rows: int = 100,
    llm: AsyncOpenAIService | None = None,
    mcp: MCPToolBridge | None = None,
) -> AgentState:
    """Execute the complete LangGraph workflow inside an MCP session."""
    bridge = mcp or MCPToolBridge()
    initial_state: AgentState = {
        "question": question,
        "max_rows": max_rows,
        "connection_id": connection_id,
        "database_variant": database_variant,
        "database_dialect": database_dialect,
        "catalog_version": catalog_version,
        "sql_retries": 0,
        "result_retries": 0,
        "step_count": 0,
        "assumptions": [],
        "caveats": [],
        "citations_or_evidence": [],
        "key_findings": [],
        "trace": [],
    }

    started = time.perf_counter()
    logger.info(
        "[WORKFLOW] START | variant=%s | dialect=%s | catalog_v=%d | question=%r",
        database_variant,
        database_dialect,
        catalog_version,
        question[:120],
    )

    async with bridge.session() as active_bridge:
        compiled = build_analyst_graph(llm=llm, mcp=active_bridge)
        final_state: dict[str, Any] = await compiled.ainvoke(initial_state)

    total_ms = round((time.perf_counter() - started) * 1000, 1)
    logger.info(
        "[WORKFLOW] END (%.1f ms) | status=%s | total_steps=%d | sql_retries=%d | result_retries=%d",
        total_ms,
        final_state.get("status", "unknown"),
        final_state.get("step_count", 0),
        final_state.get("sql_retries", 0),
        final_state.get("result_retries", 0),
    )
    return final_state  # type: ignore[return-value]
