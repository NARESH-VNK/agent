"""Service class orchestrating LangGraph analysis runs and in-memory history."""

import uuid
from collections import deque

from src.agents.graph import run_analysis_workflow
from src.agents.mcp_client import MCPToolBridge
from src.config import settings
from src.core.exceptions import ConfigurationError
from src.helpers.analyst_helper import AnalystHelper
from src.relationdb.cache import InMemoryRelationDBManager, relationdb_manager
from src.schemas.analyst import (
    AnalystHistoryResponse,
    AnalystQueryRequest,
    AnalystQueryResponse,
)
from src.services.llm_service import AsyncOpenAIService, llm_service


class AnalystService:
    """Runs natural-language analysis via LangGraph + MCP against the cached DB."""

    def __init__(
        self,
        *,
        manager: InMemoryRelationDBManager | None = None,
        llm: AsyncOpenAIService | None = None,
        mcp_bridge: MCPToolBridge | None = None,
        helper: AnalystHelper | None = None,
    ) -> None:
        self._manager = manager or relationdb_manager
        self._llm = llm or llm_service
        self._mcp_bridge = mcp_bridge
        self._helper = helper or AnalystHelper()
        self._history: deque[AnalystQueryResponse] = deque(
            maxlen=settings.MAX_CHAT_HISTORY_ITEMS
        )

    async def ask(self, payload: AnalystQueryRequest) -> AnalystQueryResponse:
        """Execute multi-agent analysis for a natural-language question."""
        entry = self._manager.get_active_entry()
        if not self._llm.is_configured:
            raise ConfigurationError(
                "OPENAI_API_KEY is not configured in src/.env. Add your OpenAI API key to run the AI Analyst."
            )

        catalog = await self._manager.ensure_catalog_loaded(entry)
        session_id = (payload.session_id or "").strip() or str(uuid.uuid4())

        final_state = await run_analysis_workflow(
            question=payload.question.strip(),
            connection_id=entry.connection_id,
            database_variant=entry.connector.variant.value,
            database_dialect=entry.connector.dialect,
            catalog_version=catalog.version,
            max_rows=payload.max_rows,
            llm=self._llm,
            mcp=self._mcp_bridge,
        )

        response = self._helper.build_response(session_id=session_id, state=final_state)
        self._history.append(response)
        return response

    def get_history(self, *, session_id: str | None = None) -> AnalystHistoryResponse:
        """Return recent in-memory analysis turns, optionally filtered by session_id."""
        items = list(self._history)
        if session_id:
            items = [item for item in items if item.session_id == session_id]
        items.reverse()
        return AnalystHistoryResponse(
            session_id=session_id,
            count=len(items),
            items=items,
        )
