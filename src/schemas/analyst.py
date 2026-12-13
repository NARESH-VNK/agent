"""Pydantic request and response schemas for the 3-panel AI Analyst API."""

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field

from src.agents.state import AgentTraceItem, ChartType
from src.relationdb.models import RelationalDBVariant, SQLDialect


class AnalystQueryRequest(BaseModel):
    """Natural-language question submitted from the UI left-top input panel."""

    question: str = Field(min_length=2, max_length=2000)
    session_id: str | None = Field(default=None, max_length=64)
    max_rows: int = Field(default=100, ge=1, le=500)


class AnswerPanelData(BaseModel):
    """Left-bottom UI panel: LLM natural-language answer, assumptions, and citations."""

    answer: str
    key_findings: list[str] = Field(default_factory=list)
    assumptions: list[str] = Field(default_factory=list)
    caveats: list[str] = Field(default_factory=list)
    citations: list[str] = Field(default_factory=list)
    clarification_question: str | None = None


class SQLPanelData(BaseModel):
    """Right-top UI panel: executed SQL command and bounded result table."""

    sql_query: str | None = None
    sql_explanation: str | None = None
    dialect: SQLDialect
    query_id: str | None = None
    row_count: int = 0
    truncated: bool = False
    execution_ms: float | None = None
    columns: list[str] = Field(default_factory=list)
    rows: list[dict[str, Any]] = Field(default_factory=list)


class InsightDiagramPanelData(BaseModel):
    """Right-bottom UI panel: structured chart/diagram specification."""

    chart_type: ChartType = "none"
    title: str | None = None
    subtitle: str | None = None
    x_key: str | None = None
    y_keys: list[str] = Field(default_factory=list)
    series_label: str | None = None
    data: list[dict[str, Any]] = Field(default_factory=list)
    reason: str | None = None


class AnalystQueryResponse(BaseModel):
    """Complete 3-panel response returned by the LangGraph multi-agent analyst."""

    status: Literal["completed", "clarification_needed", "rejected", "failed"]
    session_id: str
    question: str
    connection_id: str
    database_variant: RelationalDBVariant
    database_dialect: SQLDialect
    catalog_version: int
    answer_panel: AnswerPanelData
    sql_panel: SQLPanelData
    insight_diagram_panel: InsightDiagramPanelData
    agent_trace: list[AgentTraceItem] = Field(default_factory=list)
    created_at: datetime


class AnalystHistoryResponse(BaseModel):
    """In-memory history of recent analyst Q&A turns."""

    session_id: str | None = None
    count: int
    items: list[AnalystQueryResponse]
