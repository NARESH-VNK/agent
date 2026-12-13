"""Insight & Response Agent node: generates grounded narrative and UI chart spec."""

import json
import logging
from typing import Any

from src.agents.logging_utils import log_agent_done, log_agent_start
from src.agents.prompts import INSIGHT_AGENT_SYSTEM_PROMPT
from src.agents.state import AgentState, AgentTraceItem, InsightResponseOutput
from src.services.llm_service import AsyncOpenAIService

logger = logging.getLogger(__name__)


def _normalize_chart_payload(
    insight: InsightResponseOutput,
    query_result: dict[str, Any] | None,
) -> dict[str, Any]:
    """Validate chart axis keys against actual returned columns and attach bounded rows."""
    chart = insight.chart
    if not query_result:
        return {
            "chart_type": "none",
            "title": None,
            "subtitle": None,
            "x_key": None,
            "y_keys": [],
            "series_label": None,
            "data": [],
            "reason": chart.reason or "No query results available for visualization.",
        }

    columns = list(query_result.get("columns") or [])
    rows = list(query_result.get("rows") or [])
    col_set = set(columns)

    if not rows or chart.chart_type == "none":
        return {
            "chart_type": "none",
            "title": chart.title,
            "subtitle": chart.subtitle,
            "x_key": None,
            "y_keys": [],
            "series_label": None,
            "data": [],
            "reason": chart.reason or ("Query returned 0 rows." if not rows else "Visualization not needed."),
        }

    valid_y_keys = [k for k in chart.y_keys if k in col_set]
    valid_x_key = chart.x_key if chart.x_key in col_set else None

    chart_type = chart.chart_type
    if chart_type in {"bar", "line", "area", "pie"} and (not valid_x_key or not valid_y_keys):
        chart_type = "table"
    elif chart_type == "kpi" and not valid_y_keys and columns:
        valid_y_keys = columns[:3]

    return {
        "chart_type": chart_type,
        "title": chart.title,
        "subtitle": chart.subtitle,
        "x_key": valid_x_key,
        "y_keys": valid_y_keys,
        "series_label": chart.series_label,
        "data": rows[:200],
        "reason": chart.reason,
    }


async def run_insight_response_node(
    state: AgentState,
    *,
    llm: AsyncOpenAIService,
) -> dict[str, Any]:
    """Synthesize final answer, evidence citations, and chart spec for the UI."""
    step_num = int(state.get("step_count", 0)) + 1
    query_result = state.get("query_result")
    started_at = log_agent_start(
        logger,
        step_num=step_num,
        agent_name="insight_response",
        detail=f"has_result={query_result is not None}",
    )

    trace = list(state.get("trace") or [])

    if not query_result:
        validation_errors = (state.get("validation_result") or {}).get("errors") or []
        err_msg = state.get("error_state") or "; ".join(validation_errors) or "Unable to produce a valid read-only query."
        log_agent_done(
            logger,
            step_num=step_num,
            agent_name="insight_response",
            started_at=started_at,
            status="FAILED",
            detail=f"error={err_msg}",
            level=logging.WARNING,
        )
        trace.append(
            AgentTraceItem(
                step="insight_response",
                status="failed",
                summary=err_msg,
                tools_called=[],
            ).model_dump()
        )
        return {
            "status": "failed",
            "final_answer": f"Could not complete the query safely: {err_msg}",
            "chart_spec": _normalize_chart_payload(
                InsightResponseOutput(answer=err_msg),
                None,
            ),
            "trace": trace,
            "step_count": step_num,
        }

    rows = query_result.get("rows") or []
    insight = await llm.structured_invoke(
        InsightResponseOutput,
        system_prompt=INSIGHT_AGENT_SYSTEM_PROMPT,
        user_prompt=json.dumps(
            {
                "question": state["question"],
                "database_variant": state.get("database_variant"),
                "database_dialect": state.get("database_dialect"),
                "sql_query": state.get("generated_sql"),
                "query_id": state.get("query_id"),
                "referenced_tables": (state.get("validation_result") or {}).get("referenced_tables", []),
                "assumptions": state.get("assumptions", []),
                "caveats": state.get("caveats", []),
                "query_result": {
                    "columns": query_result.get("columns", []),
                    "row_count": query_result.get("row_count", 0),
                    "truncated": query_result.get("truncated", False),
                    "rows": rows[:100],
                },
            },
            default=str,
        ),
    )

    assumptions = list(state.get("assumptions") or [])
    for item in insight.assumptions:
        if item not in assumptions:
            assumptions.append(item)

    caveats = list(state.get("caveats") or [])
    for item in insight.caveats:
        if item not in caveats:
            caveats.append(item)

    citations = list(insight.citations)
    query_id = state.get("query_id")
    if query_id and not any(query_id in c for c in citations):
        citations.append(f"query_id:{query_id}")

    chart_spec = _normalize_chart_payload(insight, query_result)

    log_agent_done(
        logger,
        step_num=step_num,
        agent_name="insight_response",
        started_at=started_at,
        detail=f"chart_type={chart_spec['chart_type']} | findings={len(insight.key_findings)}",
    )

    trace.append(
        AgentTraceItem(
            step="insight_response",
            status="completed",
            summary=f"Generated answer and '{chart_spec['chart_type']}' insight spec.",
            tools_called=[],
        ).model_dump()
    )

    return {
        "status": "completed",
        "final_answer": insight.answer,
        "key_findings": insight.key_findings,
        "assumptions": assumptions,
        "caveats": caveats,
        "citations_or_evidence": citations,
        "chart_spec": chart_spec,
        "trace": trace,
        "step_count": step_num,
    }
