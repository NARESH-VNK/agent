# DataPilot AI — Relational DB Connection Cache & MCP Server

Step 1 backend implementation: validates cloud relational database connection strings, caches the validated connection in memory until service restart, and runs a separate generic Relational DB MCP server on port `2000`.

## Allowed Database Variants (Strict)

Only these three cloud-hosted variants are accepted:

1. **PostgreSQL** (cloud-hosted) — `postgresql://...` / `postgres://...`
2. **Supabase** (cloud-hosted PostgreSQL) — e.g. `postgresql://postgres:<password>@db.<ref>.supabase.co:5432/postgres`
3. **Microsoft SQL Server** (cloud-hosted) — `mssql://...` / `sqlserver://...`

All other variants (MySQL, SQLite, Oracle, MongoDB, local hosts by default) are rejected.

## Project Layout (`src/`)

- `src/relationdb/`: Connection string validation, abstract `BaseRelationalConnector`, `PostgresRelationalConnector`, `SQLServerRelationalConnector`, `ConnectorRegistry`, SQLGlot AST safety validator, schema catalog, and in-memory connection cache
- `src/mcp/`: Separate FastMCP server on port `2000` exposing generic relational DB tools (`test_connection`, `get_database_overview`, `list_schemas`, `list_tables`, `describe_table`, `get_primary_keys`, `get_foreign_keys`, `get_unique_constraints`, `get_check_constraints`, `get_indexes`, `get_table_stats`, `preview_table`, `profile_table`, `search_schema`, `get_relationships`, `refresh_schema`, `validate_sql`, `explain_query`, `execute_readonly_sql`, `get_query_results`, `get_connection_status`)
- `src/routers/`: FastAPI HTTP routes (`/health`, `/api/v1/relationdb/*`)
- `src/services/`: Class-based service integrations (`RelationDBService`)
- `src/helpers/`: Service helpers (`RelationDBHelper`)
- `src/schemas/`: Pydantic request/response models
- `src/utils/`: Secret-redaction utilities
- `src/core/`: Configuration, exceptions, and secret-redacting logging

## Run locally

```powershell
.\.venv\Scripts\python.exe main.py
```

- FastAPI API: `http://localhost:5000` (Swagger docs at `http://localhost:5000/docs`)
- MCP server: `http://localhost:2000/mcp` (Health check at `http://localhost:2000/health`)

## Tests

```powershell
.\.venv\Scripts\pytest.exe src/tests -v
```
