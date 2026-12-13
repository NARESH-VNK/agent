"""Unified codebase verification script for DataPilot AI.

Tests configuration (src/.env), AsyncOpenAIService, InMemoryRelationDBManager,
MCP tools, and (optionally) the full LangGraph multi-agent workflow.

Usage examples:
    .\.venv\Scripts\python.exe verify_system.py
    .\.venv\Scripts\python.exe verify_system.py --only openai
    .\.venv\Scripts\python.exe verify_system.py --only db --db-url "postgresql://..."
    .\.venv\Scripts\python.exe verify_system.py --db-url "postgresql://..." --question "How many customers exist?"
"""

import argparse
import asyncio
import os
import time
from getpass import getpass

from openai import APIStatusError, AuthenticationError, RateLimitError

from src.agents.graph import run_analysis_workflow
from src.agents.mcp_client import MCPToolBridge
from src.config import settings
from src.helpers.analyst_helper import AnalystHelper
from src.mcp.server import create_mcp_server
from src.relationdb.cache import InMemoryRelationDBManager
from src.services.llm_service import AsyncOpenAIService


def _mask_secret(value: str | None) -> str:
    if not value or not value.strip():
        return "<not set>"
    cleaned = value.strip()
    if len(cleaned) <= 10:
        return "***"
    return f"{cleaned[:6]}...{cleaned[-4:]} (len={len(cleaned)})"


async def check_openai_via_service() -> bool:
    print("\n[1] AsyncOpenAIService Check (src/services/llm_service.py)")
    llm = AsyncOpenAIService(max_retries=0)
    print(f"  Model : {settings.OPENAI_MODEL}")
    print(f"  Key   : {_mask_secret(settings.OPENAI_API_KEY)}")

    if not llm.is_configured:
        print("  Status: NOT CONFIGURED (set OPENAI_API_KEY in src/.env)")
        return False

    start = time.perf_counter()
    try:
        model = llm.get_chat_model()
        resp = await model.ainvoke("Reply with OK")
        elapsed_ms = round((time.perf_counter() - start) * 1000, 2)
        print(f"  Status: OK ({elapsed_ms} ms) -> {str(resp.content).strip()}")
        return True
    except AuthenticationError as exc:
        print(f"  Status: AUTH FAILED (HTTP {exc.status_code}) -> {exc.message}")
        return False
    except RateLimitError as exc:
        body = exc.body if isinstance(exc.body, dict) else {}
        err_info = body.get("error") if isinstance(body.get("error"), dict) else body
        code = err_info.get("code") or getattr(exc, "code", None) or "rate_limit"
        err_type = err_info.get("type") or getattr(exc, "type", None) or "unknown"
        msg = err_info.get("message") or exc.message
        print(f"  Status: HTTP 429 (code={code}, type={err_type})")
        print(f"  Detail: {msg}")
        return False
    except APIStatusError as exc:
        print(f"  Status: API ERROR (HTTP {exc.status_code}) -> {exc.message}")
        return False
    except Exception as exc:
        print(f"  Status: FAILED ({type(exc).__name__}) -> {exc}")
        return False


async def check_db_and_mcp(
    manager: InMemoryRelationDBManager,
    connection_url: str,
) -> bool:
    print("\n[2] RelationDB & InMemoryRelationDBManager Check (src/relationdb/cache.py)")
    start = time.perf_counter()
    try:
        summary = await manager.connect_and_cache(connection_url, discover_schema=True)
        entry = manager.get_active_entry(summary.connection_id)
        elapsed_ms = round((time.perf_counter() - start) * 1000, 2)

        print(f"  Status  : CONNECTED ({elapsed_ms} ms)")
        print(f"  Variant : {summary.variant.value} | Dialect: {summary.dialect}")
        print(f"  Target  : {summary.redacted_url}")
        print(f"  Version : {summary.server_version}")
        print(f"  Schemas : {[s.schema_name for s in entry.catalog.schemas]}")
        print(f"  Tables  : {len(entry.catalog.tables)}")
        for tbl in entry.catalog.tables:
            print(f"    - {tbl.schema_name}.{tbl.table_name} ({tbl.table_type}, est_rows={tbl.estimated_rows})")

        print("\n[3] MCP Server Tools Check (src/mcp/server.py)")
        mcp = create_mcp_server(manager)
        tools = await mcp.list_tools()
        print(f"  Registered MCP Tools: {len(tools)} (port {settings.MCP_PORT})")

        bridge = MCPToolBridge(inprocess_server=mcp, prefer_inprocess=True)
        async with bridge.session():
            overview = await bridge.call_tool("get_database_overview", {})
            print(
                f"  MCP get_database_overview -> db={overview.get('database_name')}, "
                f"tables={overview.get('total_tables')}, views={overview.get('total_views')}"
            )
        return True
    except Exception as exc:
        cause = exc.__cause__ or exc
        print(f"  Status: FAILED -> {exc}")
        print(f"  Cause : {type(cause).__name__}: {cause}")
        return False


async def check_analyst_workflow(
    manager: InMemoryRelationDBManager,
    question: str,
) -> bool:
    print("\n[4] LangGraph Multi-Agent Workflow Check (src/agents/graph.py)")
    entry = manager.get_active_entry()
    catalog = await manager.ensure_catalog_loaded(entry)
    mcp = create_mcp_server(manager)
    bridge = MCPToolBridge(inprocess_server=mcp, prefer_inprocess=True)

    try:
        final_state = await run_analysis_workflow(
            question=question,
            connection_id=entry.connection_id,
            database_variant=entry.connector.variant.value,
            database_dialect=entry.connector.dialect,
            catalog_version=catalog.version,
            max_rows=50,
            llm=AsyncOpenAIService(),
            mcp=bridge,
        )
        response = AnalystHelper.build_response(session_id="verify-cli", state=final_state)
        print(f"  Status       : {response.status}")
        print(f"  SQL Panel    : {response.sql_panel.sql_query}")
        print(f"  Rows Returned: {response.sql_panel.row_count}")
        print(f"  Chart Panel  : {response.insight_diagram_panel.chart_type} ({response.insight_diagram_panel.title})")
        print(f"  Answer Panel : {response.answer_panel.answer}")
        print(f"  Trace Steps  : {[step.step for step in response.agent_trace]}")
        return response.status == "completed"
    except Exception as exc:
        print(f"  Status: FAILED ({type(exc).__name__}) -> {exc}")
        return False


def _resolve_db_url(cli_url: str | None, *, prompt_if_missing: bool) -> str | None:
    if cli_url and cli_url.strip():
        return cli_url.strip()
    if os.environ.get("TEST_CONNECTION_URL"):
        return os.environ["TEST_CONNECTION_URL"].strip()
    if settings.DEFAULT_CONNECTION_URL and settings.DEFAULT_CONNECTION_URL.strip():
        return settings.DEFAULT_CONNECTION_URL.strip()
    if prompt_if_missing:
        entered = getpass("Enter relational DB connection URL (hidden, or Enter to skip): ").strip()
        return entered or None
    return None


async def async_main(args: argparse.Namespace) -> int:
    print("=" * 64)
    print("DATAPILOT AI - UNIFIED CODEBASE DIAGNOSTIC")
    print("=" * 64)
    print(f"API Port: {settings.PORT} | MCP Port: {settings.MCP_PORT} | Env file: src/.env")

    manager = InMemoryRelationDBManager()
    overall_ok = True

    try:
        openai_ok = True
        if args.only in ("all", "openai"):
            openai_ok = await check_openai_via_service()
            overall_ok = overall_ok and openai_ok

        db_ok = True
        if args.only in ("all", "db"):
            db_url = _resolve_db_url(args.db_url, prompt_if_missing=not args.no_prompt)
            if db_url:
                db_ok = await check_db_and_mcp(manager, db_url)
                overall_ok = overall_ok and db_ok
            else:
                print("\n[2] RelationDB Check: SKIPPED (no --db-url, TEST_CONNECTION_URL, or DEFAULT_CONNECTION_URL)")

        if args.question:
            if manager.get_status() is None:
                print("\n[4] LangGraph Check: SKIPPED (connect a database first)")
                overall_ok = False
            elif not openai_ok:
                print("\n[4] LangGraph Check: SKIPPED (OpenAI check did not pass)")
                overall_ok = False
            else:
                agent_ok = await check_analyst_workflow(manager, args.question)
                overall_ok = overall_ok and agent_ok
    finally:
        await manager.disconnect()

    print("\n" + "=" * 64)
    print("OVERALL RESULT:", "PASS" if overall_ok else "NEEDS ATTENTION")
    print("=" * 64)
    return 0 if overall_ok else 1


def main() -> None:
    parser = argparse.ArgumentParser(description="Verify DataPilot AI OpenAI, DB, MCP, and LangGraph stack.")
    parser.add_argument("--only", choices=["all", "openai", "db"], default="all", help="Select checks to run.")
    parser.add_argument("--db-url", default=None, help="Relational DB connection string to validate and inspect.")
    parser.add_argument("--question", default=None, help="Optional natural-language question to test LangGraph flow.")
    parser.add_argument("--no-prompt", action="store_true", help="Do not prompt interactively for a DB URL.")
    args = parser.parse_args()
    raise SystemExit(asyncio.run(async_main(args)))


if __name__ == "__main__":
    main()
