"""AST-based SQL safety validation using SQLGlot for postgres and tsql dialects."""

from collections.abc import Iterable

import sqlglot
from sqlglot import exp
from sqlglot.errors import ParseError

from src.relationdb.models import SQLDialect, SQLValidationResult

_ALLOWED_ROOT_TYPES = (
    exp.Select,
    exp.Union,
    exp.Intersect,
    exp.Except,
)

_FORBIDDEN_NODE_TYPES = tuple(
    node_cls
    for node_cls in (
        getattr(exp, "Insert", None),
        getattr(exp, "Update", None),
        getattr(exp, "Delete", None),
        getattr(exp, "Merge", None),
        getattr(exp, "Create", None),
        getattr(exp, "Drop", None),
        getattr(exp, "Alter", None),
        getattr(exp, "TruncateTable", None),
        getattr(exp, "Command", None),
        getattr(exp, "Into", None),
        getattr(exp, "Grant", None),
        getattr(exp, "Revoke", None),
        getattr(exp, "Transaction", None),
        getattr(exp, "Commit", None),
        getattr(exp, "Rollback", None),
        getattr(exp, "Set", None),
        getattr(exp, "Use", None),
        getattr(exp, "Pragma", None),
        getattr(exp, "Lock", None),
        getattr(exp, "Copy", None),
        getattr(exp, "Execute", None),
    )
    if node_cls is not None
)

_FORBIDDEN_FUNCTIONS = {
    "pg_sleep",
    "pg_terminate_backend",
    "pg_cancel_backend",
    "pg_reload_conf",
    "pg_rotate_logfile",
    "pg_read_file",
    "pg_read_binary_file",
    "pg_ls_dir",
    "pg_stat_file",
    "lo_import",
    "lo_export",
    "lo_get",
    "lo_put",
    "dblink",
    "dblink_exec",
    "dblink_connect",
    "query_to_xml",
    "xp_cmdshell",
    "sp_executesql",
    "sp_configure",
    "sp_oacreate",
    "openrowset",
    "opendatasource",
    "openquery",
    "bulk_insert",
}

_BLOCKED_SYSTEM_SCHEMAS = {
    "pg_catalog",
    "information_schema",
    "pg_toast",
    "sys",
    "master",
    "msdb",
    "tempdb",
}


class SQLSafetyValidator:
    """Validates SQL queries via SQLGlot AST inspection before execution."""

    def validate(
        self,
        sql: str,
        *,
        dialect: SQLDialect,
        allowed_tables: Iterable[tuple[str, str]] | None = None,
        default_schema: str | None = None,
    ) -> SQLValidationResult:
        """Parse and validate a single read-only SQL query against dialect and table allowlist."""
        cleaned = (sql or "").strip()
        if not cleaned:
            return SQLValidationResult(
                is_valid=False,
                dialect=dialect,
                errors=["SQL query cannot be empty."],
            )

        try:
            statements = sqlglot.parse(cleaned, read=dialect)
        except ParseError as exc:
            return SQLValidationResult(
                is_valid=False,
                dialect=dialect,
                errors=[f"Malformed SQL for dialect '{dialect}': {exc}"],
            )

        non_null_statements = [stmt for stmt in statements if stmt is not None]
        if len(non_null_statements) != 1:
            return SQLValidationResult(
                is_valid=False,
                dialect=dialect,
                errors=["Exactly one SQL statement is allowed; multiple statements are rejected."],
            )

        tree = non_null_statements[0]
        statement_type = type(tree).__name__.upper()
        errors: list[str] = []
        warnings: list[str] = []

        if not isinstance(tree, _ALLOWED_ROOT_TYPES):
            errors.append(
                f"Statement type '{statement_type}' is not allowed. Only read-only SELECT queries are permitted."
            )

        for node in tree.walk():
            if isinstance(node, _FORBIDDEN_NODE_TYPES):
                errors.append(
                    f"Forbidden SQL operation '{type(node).__name__}' detected inside query."
                )
            elif isinstance(node, exp.Anonymous):
                fn_name = (node.name or "").strip().lower()
                if fn_name in _FORBIDDEN_FUNCTIONS:
                    errors.append(f"Forbidden function '{fn_name}' is not allowed.")
            elif isinstance(node, exp.Func):
                fn_name = (node.sql_name() or "").strip().lower()
                if fn_name in _FORBIDDEN_FUNCTIONS:
                    errors.append(f"Forbidden function '{fn_name}' is not allowed.")

        cte_names = {
            cte.alias_or_name.lower()
            for cte in tree.find_all(exp.CTE)
            if cte.alias_or_name
        }

        referenced_tables: list[str] = []
        allowed_set = (
            {(s.lower(), t.lower()) for s, t in allowed_tables}
            if allowed_tables is not None
            else None
        )
        allowed_by_table: dict[str, set[str]] = {}
        if allowed_set is not None:
            for s, t in allowed_set:
                allowed_by_table.setdefault(t, set()).add(s)

        resolved_default_schema = default_schema or ("public" if dialect == "postgres" else "dbo")

        for tbl in tree.find_all(exp.Table):
            tbl_name = (tbl.name or "").strip()
            schema_name = (tbl.db or "").strip()
            if not tbl_name:
                continue

            if not schema_name and tbl_name.lower() in cte_names:
                continue

            qualified = f"{schema_name}.{tbl_name}" if schema_name else tbl_name
            if qualified not in referenced_tables:
                referenced_tables.append(qualified)

            if schema_name and schema_name.lower() in _BLOCKED_SYSTEM_SCHEMAS:
                errors.append(f"Direct queries against system schema '{schema_name}' are not permitted.")
                continue

            if allowed_set is not None:
                if schema_name:
                    if (schema_name.lower(), tbl_name.lower()) not in allowed_set:
                        errors.append(
                            f"Referenced table '{schema_name}.{tbl_name}' does not exist in the discovered catalog."
                        )
                else:
                    matching_schemas = allowed_by_table.get(tbl_name.lower(), set())
                    if not matching_schemas:
                        errors.append(
                            f"Referenced table '{tbl_name}' does not exist in the discovered catalog."
                        )
                    elif len(matching_schemas) > 1 and resolved_default_schema.lower() not in matching_schemas:
                        warnings.append(
                            f"Table '{tbl_name}' exists in multiple schemas; consider schema-qualifying it."
                        )

        return SQLValidationResult(
            is_valid=len(errors) == 0,
            dialect=dialect,
            statement_type=statement_type,
            referenced_tables=referenced_tables,
            normalized_sql=tree.sql(dialect=dialect) if not errors else None,
            errors=errors,
            warnings=warnings,
        )
