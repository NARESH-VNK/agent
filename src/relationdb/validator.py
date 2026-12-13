"""Strict connection string parser and validator for allowed relational DB variants."""

import ipaddress
import re
from urllib.parse import unquote

from sqlalchemy.engine import URL, make_url

from src.config import settings
from src.core.exceptions import UnsupportedVariantError, ValidationError
from src.relationdb.models import ConnectionCredentials, RelationalDBVariant, SQLDialect

_POSTGRES_SCHEMES = {
    "postgres",
    "postgresql",
    "postgresql+psycopg",
    "postgresql+psycopg2",
    "postgresql+asyncpg",
}
_MSSQL_SCHEMES = {
    "mssql",
    "mssql+pymssql",
    "mssql+pyodbc",
    "sqlserver",
}
_SUPABASE_HOST_SUFFIXES = (".supabase.co", ".supabase.com", ".pooler.supabase.com")
_LOCAL_HOSTNAMES = {"localhost", "localhost.localdomain", "host.docker.internal", "0.0.0.0"}
_SCHEME_PREFIX_RE = re.compile(r"^([a-zA-Z0-9+._-]+)://")


def _extract_raw_scheme(connection_url: str) -> str:
    match = _SCHEME_PREFIX_RE.match(connection_url.strip())
    if not match:
        raise ValidationError(
            "Connection string must be a valid database URL starting with a scheme "
            "(e.g. postgresql://, postgres://, or mssql://)."
        )
    return match.group(1).lower()


def _is_supabase_host(host: str) -> bool:
    lowered = host.lower().strip(".")
    return any(lowered.endswith(suffix) for suffix in _SUPABASE_HOST_SUFFIXES)


def _is_local_host(host: str) -> bool:
    cleaned = host.strip().lower()
    if cleaned in _LOCAL_HOSTNAMES or cleaned.endswith(".local") or cleaned.endswith(".localhost"):
        return True
    try:
        ip_obj = ipaddress.ip_address(cleaned)
        return ip_obj.is_loopback or ip_obj.is_link_local or ip_obj.is_unspecified or ip_obj.is_private
    except ValueError:
        return "." not in cleaned


def _validate_host(host: str | None) -> tuple[str, bool]:
    if not host or not host.strip():
        raise ValidationError("Connection URL must include a valid database host.")
    cleaned = host.strip().lower()
    is_local = _is_local_host(cleaned)

    if is_local and not settings.ALLOW_LOCAL_DB_HOSTS:
        raise ValidationError(
            f"Local database host '{host}' is disabled by configuration (ALLOW_LOCAL_DB_HOSTS=false)."
        )
    return cleaned, is_local


def parse_and_validate_connection_url(
    connection_url: str,
    *,
    requested_variant: RelationalDBVariant | None = None,
) -> ConnectionCredentials:
    """Validate that a connection string belongs strictly to Supabase, PostgreSQL, or SQL Server."""
    raw = connection_url.strip()
    if not raw:
        raise ValidationError("Connection URL cannot be empty.")

    raw_scheme = _extract_raw_scheme(raw)

    if raw_scheme in _POSTGRES_SCHEMES:
        scheme_family = "postgres"
        normalized_for_parse = raw
    elif raw_scheme in _MSSQL_SCHEMES:
        scheme_family = "mssql"
        # SQLAlchemy does not know bare `sqlserver://`; normalize prefix before make_url.
        normalized_for_parse = _SCHEME_PREFIX_RE.sub("mssql+pymssql://", raw, count=1)
    else:
        raise UnsupportedVariantError(
            f"Unsupported database variant '{raw_scheme}'. Only Supabase, PostgreSQL "
            "(cloud or local), and Microsoft SQL Server (cloud or local) are allowed."
        )

    try:
        parsed = make_url(normalized_for_parse)
    except Exception as exc:
        raise ValidationError("Invalid relational database connection URL format.") from exc

    host, is_local = _validate_host(parsed.host)

    if not parsed.database or not parsed.database.strip():
        raise ValidationError("Connection URL must specify a database name.")
    if not parsed.username or not parsed.username.strip():
        raise ValidationError("Connection URL must include a database username.")

    database = parsed.database.strip()
    username = unquote(parsed.username)
    password = unquote(parsed.password) if parsed.password is not None else ""

    if not is_local and not password:
        raise ValidationError("Cloud database connection URL must include a password.")

    if scheme_family == "mssql":
        if requested_variant in {RelationalDBVariant.POSTGRESQL, RelationalDBVariant.SUPABASE}:
            raise UnsupportedVariantError(
                f"Connection URL scheme '{raw_scheme}' is Microsoft SQL Server, which conflicts "
                f"with requested variant '{requested_variant.value}'."
            )
        variant = RelationalDBVariant.MSSQL
        dialect: SQLDialect = "tsql"
        port = parsed.port or 1433
        query = dict(parsed.query)
        default_encrypt = "false" if is_local else "true"
        ssl_enabled = str(query.get("encrypt", default_encrypt)).lower() not in {"false", "0", "no", "off"}

        driver_url_obj = URL.create(
            drivername="mssql+pymssql",
            username=username,
            password=password or None,
            host=host,
            port=port,
            database=database,
        )
        redacted_url = driver_url_obj.render_as_string(hide_password=True)
        connect_args: dict[str, object] = {
            "login_timeout": settings.CONNECTION_TEST_TIMEOUT_SECONDS,
            "timeout": settings.QUERY_TIMEOUT_SECONDS,
        }
    else:
        if requested_variant == RelationalDBVariant.MSSQL:
            raise UnsupportedVariantError(
                f"Connection URL scheme '{raw_scheme}' is PostgreSQL, which conflicts "
                "with requested variant 'mssql'."
            )
        if requested_variant is not None:
            variant = requested_variant
        elif _is_supabase_host(host):
            variant = RelationalDBVariant.SUPABASE
        else:
            variant = RelationalDBVariant.POSTGRESQL

        dialect = "postgres"
        port = parsed.port or 5432
        query = dict(parsed.query)
        default_sslmode = "prefer" if is_local and variant != RelationalDBVariant.SUPABASE else "require"
        sslmode = str(query.get("sslmode", default_sslmode))
        ssl_enabled = sslmode.lower() != "disable"

        driver_url_obj = URL.create(
            drivername="postgresql+psycopg",
            username=username,
            password=password or None,
            host=host,
            port=port,
            database=database,
            query={"sslmode": sslmode},
        )
        redacted_url = driver_url_obj.render_as_string(hide_password=True)
        connect_args = {
            "connect_timeout": settings.CONNECTION_TEST_TIMEOUT_SECONDS,
        }
        # Supavisor transaction pooler (port 6543) does not support server-side prepared statements.
        if variant == RelationalDBVariant.SUPABASE and port == 6543:
            connect_args["prepare_threshold"] = None

    return ConnectionCredentials(
        variant=variant,
        dialect=dialect,
        host=host,
        port=port,
        database=database,
        username=username,
        password=password,
        driver_url=driver_url_obj.render_as_string(hide_password=False),
        redacted_url=redacted_url,
        ssl_enabled=ssl_enabled,
        connect_args=connect_args,
    )
