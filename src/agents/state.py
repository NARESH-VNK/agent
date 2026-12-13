"""Typed LangGraph workflow state and structured agent output contracts."""

import json
from typing import Annotated, Any, Literal, TypedDict

from pydantic import BaseModel, BeforeValidator, Field


def _coerce_str_list(value: Any) -> list[str]:
    """Normalize LLM outputs that return '', None, or a scalar string for list[str]."""
    if value is None:
        return []
    if isinstance(value, str):
        stripped = value.strip()
        if not stripped:
            return []
        if stripped.startswith("["):
            try:
                parsed = json.loads(stripped)
                if isinstance(parsed, list):
                    return [str(item).strip() for item in parsed if str(item).strip()]
            except Exception:
                pass
        return [stripped]
    if isinstance(value, (list, tuple, set)):
        return [str(item).strip() for item in value if item is not None and str(item).strip()]
    return [str(value).strip()]


def _coerce_optional_str(value: Any) -> str | None:
    """Normalize empty LLM strings to None for optional string fields."""
    if value is None:
        return None
    if isinstance(value, str):
        stripped = value.strip()
        return stripped if stripped else None
    return str(value)


def _coerce_any_list(value: Any) -> list[Any]:
    """Normalize '', None, or JSON strings into a list for nested model lists."""
    if value is None or value == "":
        return []
    if isinstance(value, str):
        stripped = value.strip()
        if not stripped:
            return []
        if stripped.startswith("["):
            try:
                parsed = json.loads(stripped)
                if isinstance(parsed, list):
                    return parsed
            except Exception:
                pass
        return []
    if isinstance(value, (list, tuple)):
        return list(value)
    return [value]


StringList = Annotated[list[str], BeforeValidator(_coerce_str_list)]
OptionalStr = Annotated[str | None, BeforeValidator(_coerce_optional_str)]


class SupervisorDecision(BaseModel):
    """Supervisor routing decision for the user's natural-language request."""

    route: Literal["simple_query", "full_analysis", "clarify", "out_of_scope"]
    reason: str
    needs_schema_refresh: bool = False
    clarification_question: OptionalStr = None


class ColumnLookupTarget(BaseModel):
    """A categorical/status column to inspect via MCP before SQL generation."""

    schema_name: str
    table_name: str
    column_name: str


class SchemaUnderstandingOutput(BaseModel):
    """Candidate tables, columns, and uncertainties selected from discovered catalog."""

    selected_tables: StringList = Field(
        default_factory=list,
        description="Qualified schema.table names relevant to the question.",
    )
    candidate_columns: StringList = Field(default_factory=list)
    inspect_distinct_columns: Annotated[list[ColumnLookupTarget], BeforeValidator(_coerce_any_list)] = Field(
        default_factory=list,
        description="Up to 3 categorical columns whose distinct values help build accurate filters.",
    )
    uncertainties: StringList = Field(default_factory=list)


class QueryPlanOutput(BaseModel):
    """Structured analysis plan produced before SQL generation."""

    intent: str
    metrics: StringList = Field(default_factory=list)
    dimensions: StringList = Field(default_factory=list)
    filters: StringList = Field(default_factory=list)
    time_range: OptionalStr = None
    grouping: StringList = Field(default_factory=list)
    sorting: OptionalStr = None
    joins: StringList = Field(default_factory=list)
    assumptions: StringList = Field(default_factory=list)
    needs_clarification: bool = False
    clarification_question: OptionalStr = None


class SQLGenerationOutput(BaseModel):
    """Generated dialect-specific read-only SQL query and explanation."""

    sql: str
    explanation: str
    assumptions: StringList = Field(default_factory=list)


class DataValidationOutput(BaseModel):
    """Validation check on executed query results."""

    is_sufficient: bool
    issues: StringList = Field(default_factory=list)
    needs_retry: bool = False
    retry_guidance: OptionalStr = None
    caveats: StringList = Field(default_factory=list)


ChartType = Literal["bar", "line", "area", "pie", "kpi", "table", "none"]


class ChartSpecOutput(BaseModel):
    """Structured visualization spec for the UI right-bottom insight diagram panel."""

    chart_type: ChartType = "none"
    title: OptionalStr = None
    subtitle: OptionalStr = None
    x_key: OptionalStr = None
    y_keys: StringList = Field(default_factory=list)
    series_label: OptionalStr = None
    reason: str = ""


class InsightResponseOutput(BaseModel):
    """Final grounded narrative and visualization choice."""

    answer: str
    key_findings: StringList = Field(default_factory=list)
    assumptions: StringList = Field(default_factory=list)
    caveats: StringList = Field(default_factory=list)
    citations: StringList = Field(default_factory=list)
    chart: ChartSpecOutput = Field(default_factory=ChartSpecOutput)


class AgentTraceItem(BaseModel):
    """Safe execution trace item (never contains credentials)."""

    step: str
    status: Literal["completed", "skipped", "retry", "failed"]
    summary: str
    tools_called: StringList = Field(default_factory=list)


class AgentState(TypedDict, total=False):
    """Explicit typed LangGraph workflow state (no secrets stored)."""

    question: str
    max_rows: int
    connection_id: str
    database_variant: str
    database_dialect: str
    catalog_version: int

    route: str
    needs_schema_refresh: bool
    schema_context: dict[str, Any]
    candidate_resources: list[str]
    distinct_samples: dict[str, list[dict[str, Any]]]
    analysis_plan: dict[str, Any] | None

    generated_sql: str | None
    sql_explanation: str | None
    validation_result: dict[str, Any] | None

    query_id: str | None
    query_result: dict[str, Any] | None
    result_validation: dict[str, Any] | None

    sql_retries: int
    result_retries: int
    step_count: int

    assumptions: list[str]
    caveats: list[str]
    citations_or_evidence: list[str]
    key_findings: list[str]
    chart_spec: dict[str, Any] | None
    final_answer: str | None
    clarification_question: str | None
    status: str
    error_state: str | None
    trace: list[dict[str, Any]]
