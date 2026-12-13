# DataPilot AI — Dynamic Multi-Agent Relational Database Analyst

FastAPI backend (`:5000`), generic Relational DB MCP server (`:2000`), and LangGraph multi-agent analyst powered by Async OpenAI.

## Supported Database Variants

1. **Supabase** (`supabase`) — Pooler (`*.pooler.supabase.com:5432` or `:6543`) or direct PostgreSQL
2. **PostgreSQL** (`postgresql`) — Cloud-hosted or local (`localhost`)
3. **Microsoft SQL Server** (`mssql`) — Cloud-hosted or local (`localhost`)

## Project Layout (`src/`)

- `src/config.py`: Single configuration file loading strictly from `src/.env`
- `src/relationdb/`: Connection URL validator, abstract `BaseRelationalConnector`, `PostgresRelationalConnector`, `SQLServerRelationalConnector`, `ConnectorRegistry`, `SQLSafetyValidator` (SQLGlot AST), `SchemaCatalog`, and `InMemoryRelationDBManager`
- `src/mcp/`: Separate FastMCP server on port `2000` exposing 28 generic, schema-agnostic relational DB tools (`src/mcp/tools/*`)
- `src/agents/`: LangGraph multi-agent workflow (`supervisor`, `schema_understanding`, `query_planning`, `sql_generation`, `sql_validation`, `mcp_execution`, `data_validation`, `insight_response`) + MCP Streamable HTTP bridge (`mcp_client.py`)
- `src/routers/`: FastAPI routes (`/health`, `/api/v1/relationdb/*`, `/api/v1/analyst/*`)
- `src/services/`: Class-based integrations (`RelationDBService`, `AnalystService`, `AsyncOpenAIService`)
- `src/helpers/`: Service helpers (`RelationDBHelper`, `AnalystHelper`)
- `src/schemas/`: Pydantic request/response models (including 3-panel UI contract: `answer_panel`, `sql_panel`, `insight_diagram_panel`)
- `src/tests/`: Pytest suite

## Run locally

1. Set `OPENAI_API_KEY` (and optional settings) in `src/.env`.
2. Start both FastAPI (`:5000`) and MCP server (`:2000`):

```powershell
.\.venv\Scripts\python.exe main.py
```

3. Start the Frontend UI (in a second terminal):

```powershell
cd frontend
npm install
npm run dev
```

Visit `http://localhost:3000`.

4. Connect a database (`POST /api/v1/relationdb/connect` or via the UI), then ask questions (`POST /api/v1/analyst/ask`).

## Tests

```powershell
.\.venv\Scripts\pytest.exe src/tests -v
```

## Docker Compose (UI + FastAPI + MCP)

```powershell
docker compose up --build
```

- Frontend UI: `http://localhost:3000`
- FastAPI API: `http://localhost:5000` (`http://localhost:5000/docs`)
- MCP Server: `http://localhost:2000/mcp` (`http://localhost:2000/health`)
