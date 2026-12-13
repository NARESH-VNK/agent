"""Tests for SQLGlot AST read-only SQL safety validation."""

import pytest

from src.relationdb.sql_safety import SQLSafetyValidator

ALLOWED_PG = {("public", "customers"), ("public", "orders")}
ALLOWED_TSQL = {("dbo", "employees"), ("dbo", "departments")}


def test_allows_valid_select_and_cte_queries() -> None:
    validator = SQLSafetyValidator()

    pg_res = validator.validate(
        """
        WITH recent_orders AS (
            SELECT customer_id, total_amount
            FROM public.orders
        )
        SELECT c.id, SUM(r.total_amount) AS total
        FROM public.customers c
        JOIN recent_orders r ON r.customer_id = c.id
        GROUP BY c.id
        """,
        dialect="postgres",
        allowed_tables=ALLOWED_PG,
    )
    assert pg_res.is_valid is True
    assert pg_res.errors == []
    assert "public.orders" in pg_res.referenced_tables
    assert "public.customers" in pg_res.referenced_tables

    tsql_res = validator.validate(
        "SELECT TOP 10 e.id, d.name FROM dbo.employees e JOIN dbo.departments d ON e.dept_id = d.id",
        dialect="tsql",
        allowed_tables=ALLOWED_TSQL,
    )
    assert tsql_res.is_valid is True
    assert tsql_res.errors == []


@pytest.mark.parametrize(
    "sql,dialect,allowed",
    [
        ("INSERT INTO public.orders (id) VALUES (1)", "postgres", ALLOWED_PG),
        ("UPDATE public.orders SET total_amount = 0", "postgres", ALLOWED_PG),
        ("DELETE FROM public.orders", "postgres", ALLOWED_PG),
        ("DROP TABLE public.orders", "postgres", ALLOWED_PG),
        ("ALTER TABLE public.orders ADD COLUMN x INT", "postgres", ALLOWED_PG),
        ("TRUNCATE TABLE public.orders", "postgres", ALLOWED_PG),
        ("SELECT * FROM public.orders; DROP TABLE public.orders", "postgres", ALLOWED_PG),
        ("SELECT pg_sleep(10)", "postgres", ALLOWED_PG),
        ("SELECT * FROM pg_catalog.pg_tables", "postgres", ALLOWED_PG),
        ("SELECT * FROM public.secret_table", "postgres", ALLOWED_PG),
        ("SELECT * INTO dbo.backup_emp FROM dbo.employees", "tsql", ALLOWED_TSQL),
        ("EXEC xp_cmdshell 'dir'", "tsql", ALLOWED_TSQL),
        ("SELECT * FROM sys.tables", "tsql", ALLOWED_TSQL),
    ],
)
def test_rejects_unsafe_or_unauthorized_sql(
    sql: str,
    dialect: str,
    allowed: set[tuple[str, str]],
) -> None:
    validator = SQLSafetyValidator()
    result = validator.validate(
        sql,
        dialect=dialect,  # type: ignore[arg-type]
        allowed_tables=allowed,
    )
    assert result.is_valid is False
    assert len(result.errors) >= 1
