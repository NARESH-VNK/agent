"""Tests for the LangGraph multi-agent analyst, SQL retry loop, and FastAPI 3-panel response."""

from typing import Any

import httpx
import pytest

from main import create_app
from src.agents.mcp_client import MCPToolBridge
from src.agents.state import (
    ChartSpecOutput,
    ColumnLookupTarget,
    DataValidationOutput,
    InsightResponseOutput,
    QueryPlanOutput,
    SQLGenerationOutput,
    SchemaUnderstandingOutput,
    SupervisorDecision,
)
from src.mcp.server import create_mcp_server
from src.relationdb.cache import InMemoryRelationDBManager, relationdb_manager
from src.relationdb.models import RelationalDBVariant
from src.relationdb.registry import ConnectorRegistry
from src.routers import analyst as analyst_router_module
from src.services.analyst_service import AnalystService
from src.services.llm_service import AsyncOpenAIService
from src.tests.test_api_and_mcp import FakeRelationalConnector


class ScriptedLLMService(AsyncOpenAIService):
    """Deterministic async LLM stub returning structured Pydantic outputs per schema."""

    def __init__(self, responses: dict[type[Any], list[Any]]) -> None:
        super().__init__(api_key="sk-test-scripted-key", model="gpt-4o-mini")
        self._responses = {k: list(v) for k, v in responses.items()}

    async def structured_invoke(
        self,
        schema: type[Any],
        *,
        system_prompt: str,
        user_prompt: str,
    ) -> Any:
        queue = self._responses.get(schema)
        if not queue:
            raise AssertionError(f"No scripted response left for {schema.__name__}")
        return queue.pop(0)


@pytest.fixture
def mock_connectors(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        ConnectorRegistry,
        "_REGISTRY",
        {
            RelationalDBVariant.POSTGRESQL: FakeRelationalConnector,
            RelationalDBVariant.SUPABASE: FakeRelationalConnector,
            RelationalDBVariant.MSSQL: FakeRelationalConnector,
        },
    )


@pytest.mark.asyncio
async def test_analyst_requires_openai_api_key(
    mock_connectors: None,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    await relationdb_manager.disconnect()
    monkeypatch.setattr(analyst_router_module._analyst_service, "_llm", AsyncOpenAIService(api_key=""))

    app = create_app()
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app),
        base_url="http://testserver",
    ) as client:
        conn = await client.post(
            "/api/v1/relationdb/connect",
            json={
                "connection_url": "postgresql://postgres.abc:Secret@aws-0-ap-south-1.pooler.supabase.com:5432/postgres"
            },
        )
        assert conn.status_code == 200

        ask = await client.post(
            "/api/v1/analyst/ask",
            json={"question": "How many orders do we have?"},
        )
        assert ask.status_code == 503
        assert ask.json()["error_code"] == "configuration_error"

    await relationdb_manager.disconnect()


@pytest.mark.asyncio
async def test_full_multi_agent_workflow_with_sql_retry_and_3panel_response(
    mock_connectors: None,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    await relationdb_manager.disconnect()
    test_mcp = create_mcp_server(relationdb_manager)
    bridge = MCPToolBridge(inprocess_server=test_mcp, prefer_inprocess=True)

    scripted_llm = ScriptedLLMService(
        {
            SupervisorDecision: [
                SupervisorDecision(
                    route="full_analysis",
                    reason="Needs aggregation over orders.",
                )
            ],
            SchemaUnderstandingOutput: [
                SchemaUnderstandingOutput(
                    selected_tables=["public.orders", "public.customers"],
                    candidate_columns=["public.orders.id", "public.orders.amount"],
                    inspect_distinct_columns=[
                        ColumnLookupTarget(
                            schema_name="public",
                            table_name="orders",
                            column_name="amount",
                        )
                    ],
                )
            ],
            QueryPlanOutput: [
                QueryPlanOutput(
                    intent="Count total orders",
                    metrics=["COUNT(*) AS total"],
                    assumptions=["Counts all rows in public.orders"],
                )
            ],
            SQLGenerationOutput: [
                # 1st attempt intentionally invalid to test bounded SQL self-correction
                SQLGenerationOutput(
                    sql="DROP TABLE public.orders",
                    explanation="Invalid attempt",
                ),
                # 2nd attempt valid read-only query
                SQLGenerationOutput(
                    sql="SELECT COUNT(*) AS total FROM public.orders",
                    explanation="Counts total rows in public.orders.",
                ),
            ],
            DataValidationOutput: [
                DataValidationOutput(
                    is_sufficient=True,
                    issues=[],
                    needs_retry=False,
                    caveats=[],
                )
            ],
            InsightResponseOutput: [
                InsightResponseOutput(
                    answer="There are 250 orders in public.orders.",
                    key_findings=["Total order count is 250."],
                    assumptions=["All records in public.orders are included."],
                    citations=["public.orders"],
                    chart=ChartSpecOutput(
                        chart_type="kpi",
                        title="Total Orders",
                        y_keys=["total"],
                        reason="Single scalar metric fits a KPI card.",
                    ),
                )
            ],
        }
    )

    test_service = AnalystService(
        manager=relationdb_manager,
        llm=scripted_llm,
        mcp_bridge=bridge,
    )
    monkeypatch.setattr(analyst_router_module, "_analyst_service", test_service)

    app = create_app()
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app),
        base_url="http://testserver",
    ) as client:
        await client.post(
            "/api/v1/relationdb/connect",
            json={
                "connection_url": "postgresql://postgres.abc:Secret@aws-0-ap-south-1.pooler.supabase.com:5432/postgres"
            },
        )

        resp = await client.post(
            "/api/v1/analyst/ask",
            json={"question": "How many orders do we have?", "session_id": "sess-1"},
        )
        assert resp.status_code == 200
        body = resp.json()

        assert body["status"] == "completed"
        assert body["database_variant"] == "supabase"
        assert body["database_dialect"] == "postgres"

        # Left bottom panel: Answer + citations
        assert "250" in body["answer_panel"]["answer"]
        assert any("query_id:exec-query-1" in c for c in body["answer_panel"]["citations"])

        # Right top panel: SQL query + rows
        assert body["sql_panel"]["sql_query"] == "SELECT COUNT(*) AS total FROM public.orders"
        assert body["sql_panel"]["query_id"] == "exec-query-1"
        assert body["sql_panel"]["rows"] == [{"total": 250}]

        # Right bottom panel: Insight diagram spec
        assert body["insight_diagram_panel"]["chart_type"] == "kpi"
        assert body["insight_diagram_panel"]["y_keys"] == ["total"]
        assert body["insight_diagram_panel"]["data"] == [{"total": 250}]

        # Agent trace includes validation retry
        steps = [t["step"] for t in body["agent_trace"]]
        assert "supervisor" in steps
        assert "schema_understanding" in steps
        assert "query_planning" in steps
        assert steps.count("sql_generation") == 2
        assert "mcp_execution" in steps
        assert "data_validation" in steps
        assert "insight_response" in steps

        # History endpoint
        hist = await client.get("/api/v1/analyst/history?session_id=sess-1")
        assert hist.status_code == 200
        assert hist.json()["count"] == 1

    await relationdb_manager.disconnect()


@pytest.mark.asyncio
async def test_supervisor_rejects_write_request_and_supports_mssql_dialect(
    mock_connectors: None,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    await relationdb_manager.disconnect()
    test_mcp = create_mcp_server(relationdb_manager)
    bridge = MCPToolBridge(inprocess_server=test_mcp, prefer_inprocess=True)

    scripted_llm = ScriptedLLMService(
        {
            SupervisorDecision: [
                SupervisorDecision(
                    route="out_of_scope",
                    reason="Read-only mode: data modification requests are not permitted.",
                ),
                SupervisorDecision(
                    route="simple_query",
                    reason="Simple employee count lookup.",
                ),
            ],
            SQLGenerationOutput: [
                SQLGenerationOutput(
                    sql="SELECT COUNT(*) AS total FROM dbo.employees",
                    explanation="Counts employees in dbo.employees using T-SQL.",
                )
            ],
            DataValidationOutput: [
                DataValidationOutput(is_sufficient=True, issues=[], needs_retry=False)
            ],
            InsightResponseOutput: [
                InsightResponseOutput(
                    answer="There are 250 employees in dbo.employees.",
                    citations=["dbo.employees"],
                    chart=ChartSpecOutput(
                        chart_type="bar",
                        # Invalid x_key should safely downgrade to table
                        x_key="nonexistent_col",
                        y_keys=["total"],
                        reason="Bar chart requested.",
                    ),
                )
            ],
        }
    )

    test_service = AnalystService(
        manager=relationdb_manager,
        llm=scripted_llm,
        mcp_bridge=bridge,
    )
    monkeypatch.setattr(analyst_router_module, "_analyst_service", test_service)

    app = create_app()
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app),
        base_url="http://testserver",
    ) as client:
        await client.post(
            "/api/v1/relationdb/connect",
            json={"connection_url": "mssql://reader:Secret2@corp-sql.database.windows.net:1433/hrdb"},
        )

        rejected = await client.post(
            "/api/v1/analyst/ask",
            json={"question": "Delete all records from employees"},
        )
        assert rejected.status_code == 200
        assert rejected.json()["status"] == "rejected"
        assert rejected.json()["sql_panel"]["sql_query"] is None
        assert rejected.json()["insight_diagram_panel"]["chart_type"] == "none"

        ok_resp = await client.post(
            "/api/v1/analyst/ask",
            json={"question": "How many employees exist?"},
        )
        assert ok_resp.status_code == 200
        ok_data = ok_resp.json()
        assert ok_data["status"] == "completed"
        assert ok_data["database_dialect"] == "tsql"
        assert ok_data["sql_panel"]["sql_query"] == "SELECT COUNT(*) AS total FROM dbo.employees"
        # Invalid x_key safely downgraded from bar -> table
        assert ok_data["insight_diagram_panel"]["chart_type"] == "table"

    await relationdb_manager.disconnect()


def test_structured_output_coerces_empty_strings_for_lists() -> None:
    schema_out = SchemaUnderstandingOutput.model_validate(
        {
            "selected_tables": "public.customers",
            "candidate_columns": "",
            "inspect_distinct_columns": "",
            "uncertainties": "",
        }
    )
    assert schema_out.selected_tables == ["public.customers"]
    assert schema_out.candidate_columns == []
    assert schema_out.inspect_distinct_columns == []
    assert schema_out.uncertainties == []

    chart_out = ChartSpecOutput.model_validate(
        {
            "chart_type": "kpi",
            "title": "",
            "x_key": "",
            "y_keys": "",
        }
    )
    assert chart_out.title is None
    assert chart_out.x_key is None
    assert chart_out.y_keys == []
