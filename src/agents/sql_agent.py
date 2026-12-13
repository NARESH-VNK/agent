"""SQL Generation, deterministic AST Safety Validation, and MCP Execution nodes."""

import json
import logging
from typing import Any

from src.agents.logging_utils import log_agent_done, log_agent_start
from src.agents.mcp_client import MCPToolBridge
from src.agents.prompts import SQL_AGENT_SYSTEM_PROMPT
from src.agents.state import AgentState, AgentTraceItem, SQLGenerationOutput
from src.config import settings
from src.services.llm_service import AsyncOpenAIService

logger = logging.getLogger(__name__)


async def run_sql_generation_node(
    state: AgentState,
    *,
    llm: AsyncOpenAIService,
) -> dict[str, Any]:
    """Generate a single dialect-aware read-only SQL query from discovered metadata."""
    step_num = int(state.get("step_count", 0)) + 1
    validation_err = (state.get("validation_result") or {}).get("errors")
    result_guidance = (state.get("result_validation") or {}).get("retry_guidance")
    exec_error = state.get("error_state")
    is_retry = bool(validation_err or exec_error or result_guidance)

    started_at = log_agent_start(
        logger,
        step_num=step_num,
        agent_name="sql_generation",
        detail=f"dialect={state.get('database_dialect')} | retry={is_retry}",
    )

    trace = list(state.get("trace") or [])
    output = await llm.structured_invoke(
        SQLGenerationOutput,
        system_prompt=SQL_AGENT_SYSTEM_PROMPT,
        user_prompt=json.dumps(
            {
                "question": state["question"],
                "database_dialect": state.get("database_dialect"),
                "max_rows": state.get("max_rows", 100),
                "candidate_resources": state.get("candidate_resources", []),
                "analysis_plan": state.get("analysis_plan"),
                "schema_context": state.get("schema_context", {}),
                "distinct_samples": state.get("distinct_samples", {}),
                "previous_sql": state.get("generated_sql"),
                "previous_validation_errors": validation_err,
                "previous_execution_error": exec_error,
                "retry_guidance": result_guidance,
            },
            default=str,
        ),
    )

    assumptions = list(state.get("assumptions") or [])
    for item in output.assumptions:
        if item not in assumptions:
            assumptions.append(item)

    generated_sql = output.sql.strip()
    log_agent_done(
        logger,
        step_num=step_num,
        agent_name="sql_generation",
        started_at=started_at,
        status="RETRY" if is_retry else "DONE",
        detail=f"sql={generated_sql}",
    )

    trace.append(
        AgentTraceItem(
            step="sql_generation",
            status="retry" if is_retry else "completed",
            summary="Generated SQL query" + (" (correction pass)" if is_retry else ""),
            tools_called=[],
        ).model_dump()
    )

    return {
        "generated_sql": generated_sql,
        "sql_explanation": output.explanation,
        "assumptions": assumptions,
        "error_state": None,
        "trace": trace,
        "step_count": step_num,
    }


async def run_sql_validation_node(
    state: AgentState,
    *,
    mcp: MCPToolBridge,
) -> dict[str, Any]:
    """Validate generated SQL deterministically via MCP validate_sql (SQLGlot AST + catalog)."""
    step_num = int(state.get("step_count", 0)) + 1
    sql = state.get("generated_sql") or ""
    started_at = log_agent_start(
        logger,
        step_num=step_num,
        agent_name="sql_validation",
        detail="tool=validate_sql",
    )

    trace = list(state.get("trace") or [])
    validation = await mcp.call_tool("validate_sql", {"sql": sql})

    is_valid = bool(validation.get("is_valid"))
    sql_retries = int(state.get("sql_retries", 0))
    if not is_valid:
        sql_retries += 1

    log_agent_done(
        logger,
        step_num=step_num,
        agent_name="sql_validation",
        started_at=started_at,
        status="PASS" if is_valid else "FAIL",
        detail=(
            f"tables={validation.get('referenced_tables', [])}"
            if is_valid
            else f"errors={validation.get('errors', [])}"
        ),
        level=logging.INFO if is_valid else logging.WARNING,
    )

    trace.append(
        AgentTraceItem(
            step="sql_validation",
            status="completed" if is_valid else "failed",
            summary="AST validation passed" if is_valid else "; ".join(validation.get("errors", ["Invalid SQL"])),
            tools_called=["validate_sql"],
        ).model_dump()
    )

    return {
        "validation_result": validation,
        "generated_sql": validation.get("normalized_sql") or sql,
        "sql_retries": sql_retries,
        "trace": trace,
        "step_count": step_num,
    }


async def run_mcp_execution_node(
    state: AgentState,
    *,
    mcp: MCPToolBridge,
) -> dict[str, Any]:
    """Execute validated read-only SQL through the port-2000 MCP server."""
    step_num = int(state.get("step_count", 0)) + 1
    sql = state.get("generated_sql") or ""
    max_rows = min(int(state.get("max_rows", 100)), settings.MAX_RESULT_ROWS)
    started_at = log_agent_start(
        logger,
        step_num=step_num,
        agent_name="mcp_execution",
        detail=f"tool=execute_readonly_sql | max_rows={max_rows}",
    )

    trace = list(state.get("trace") or [])
    result = await mcp.call_tool(
        "execute_readonly_sql",
        {"sql": sql, "max_rows": max_rows},
    )

    if result.get("ok") is False:
        err = result.get("error", "SQL execution failed.")
        sql_retries = int(state.get("sql_retries", 0)) + 1
        log_agent_done(
            logger,
            step_num=step_num,
            agent_name="mcp_execution",
            started_at=started_at,
            status="FAILED",
            detail=f"error={err}",
            level=logging.WARNING,
        )
        trace.append(
            AgentTraceItem(
                step="mcp_execution",
                status="failed",
                summary=err,
                tools_called=["execute_readonly_sql"],
            ).model_dump()
        )
        return {
            "error_state": err,
            "sql_retries": sql_retries,
            "query_result": None,
            "trace": trace,
            "step_count": step_num,
        }

    log_agent_done(
        logger,
        step_num=step_num,
        agent_name="mcp_execution",
        started_at=started_at,
        detail=(
            f"query_id={result.get('query_id')} | rows={result.get('row_count', 0)} | "
            f"db_ms={result.get('execution_ms', 0)}"
        ),
    )

    trace.append(
        AgentTraceItem(
            step="mcp_execution",
            status="completed",
            summary=f"Executed read-only SQL ({result.get('row_count', 0)} rows in {result.get('execution_ms', 0)} ms)",
            tools_called=["execute_readonly_sql"],
        ).model_dump()
    )

    return {
        "query_id": result.get("query_id"),
        "query_result": result,
        "error_state": None,
        "trace": trace,
        "step_count": step_num,
    }
