"""FastAPI routes for the LangGraph multi-agent database analyst."""

from fastapi import APIRouter, Query

from src.schemas.analyst import (
    AnalystHistoryResponse,
    AnalystQueryRequest,
    AnalystQueryResponse,
)
from src.services.analyst_service import AnalystService

router = APIRouter(prefix="/api/v1/analyst", tags=["analyst"])
_analyst_service = AnalystService()


@router.post("/ask", response_model=AnalystQueryResponse)
async def ask_analyst(payload: AnalystQueryRequest) -> AnalystQueryResponse:
    """Run the multi-agent workflow and return Answer, SQL, and Insight Diagram panels."""
    return await _analyst_service.ask(payload)


@router.get("/history", response_model=AnalystHistoryResponse)
async def get_analyst_history(
    session_id: str | None = Query(default=None, description="Optional chat session ID filter"),
) -> AnalystHistoryResponse:
    """Return recent in-memory analyst Q&A turns and generated SQL history."""
    return _analyst_service.get_history(session_id=session_id)
