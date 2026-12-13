"""Helper class transforming LangGraph state into the 3-panel UI response contract."""

from datetime import datetime, timezone

from src.agents.state import AgentState, AgentTraceItem
from src.relationdb.models import RelationalDBVariant, SQLDialect
from src.schemas.analyst import (
    AnalystQueryResponse,
    AnswerPanelData,
    InsightDiagramPanelData,
    SQLPanelData,
)


class AnalystHelper:
    """Formats LangGraph final state into Answer, SQL, and Insight Diagram panels."""

    @staticmethod
    def build_response(
        *,
        session_id: str,
        state: AgentState,
    ) -> AnalystQueryResponse:
        query_result = state.get("query_result") or {}
        chart_raw = state.get("chart_spec") or {}
        dialect: SQLDialect = state.get("database_dialect", "postgres")  # type: ignore[assignment]
        variant = RelationalDBVariant(state.get("database_variant", "supabase"))

        status_val = state.get("status")
        if status_val not in {"completed", "clarification_needed", "rejected", "failed"}:
            status_val = "completed" if state.get("final_answer") else "failed"

        answer_panel = AnswerPanelData(
            answer=state.get("final_answer") or "No answer was generated.",
            key_findings=list(state.get("key_findings") or []),
            assumptions=list(state.get("assumptions") or []),
            caveats=list(state.get("caveats") or []),
            citations=list(state.get("citations_or_evidence") or []),
            clarification_question=state.get("clarification_question"),
        )

        sql_panel = SQLPanelData(
            sql_query=state.get("generated_sql"),
            sql_explanation=state.get("sql_explanation"),
            dialect=dialect,
            query_id=state.get("query_id"),
            row_count=int(query_result.get("row_count", 0)),
            truncated=bool(query_result.get("truncated", False)),
            execution_ms=query_result.get("execution_ms"),
            columns=list(query_result.get("columns") or []),
            rows=list(query_result.get("rows") or []),
        )

        insight_panel = InsightDiagramPanelData(
            chart_type=chart_raw.get("chart_type", "none"),
            title=chart_raw.get("title"),
            subtitle=chart_raw.get("subtitle"),
            x_key=chart_raw.get("x_key"),
            y_keys=list(chart_raw.get("y_keys") or []),
            series_label=chart_raw.get("series_label"),
            data=list(chart_raw.get("data") or []),
            reason=chart_raw.get("reason"),
        )

        trace_items = [
            AgentTraceItem.model_validate(item)
            for item in (state.get("trace") or [])
        ]

        return AnalystQueryResponse(
            status=status_val,  # type: ignore[arg-type]
            session_id=session_id,
            question=state["question"],
            connection_id=state["connection_id"],
            database_variant=variant,
            database_dialect=dialect,
            catalog_version=int(state.get("catalog_version", 1)),
            answer_panel=answer_panel,
            sql_panel=sql_panel,
            insight_diagram_panel=insight_panel,
            agent_trace=trace_items,
            created_at=datetime.now(timezone.utc),
        )
