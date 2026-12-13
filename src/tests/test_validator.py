"""Tests for relational DB variant acceptance across Supabase, PostgreSQL, and SQL Server."""

import pytest

from src.config import settings
from src.core.exceptions import UnsupportedVariantError, ValidationError
from src.relationdb.models import RelationalDBVariant
from src.relationdb.validator import parse_and_validate_connection_url


def test_accepts_supabase_pooler_and_direct_urls() -> None:
    session_url = "postgresql://postgres.tksxutgdcznosxyjcubc:MySecretPass123@aws-0-ap-south-1.pooler.supabase.com:5432/postgres"
    session_creds = parse_and_validate_connection_url(session_url)
    assert session_creds.variant == RelationalDBVariant.SUPABASE
    assert session_creds.dialect == "postgres"
    assert session_creds.port == 5432
    assert session_creds.ssl_enabled is True
    assert "MySecretPass123" not in session_creds.redacted_url
    assert "prepare_threshold" not in session_creds.connect_args

    tx_url = "postgresql://postgres.tksxutgdcznosxyjcubc:MySecretPass123@aws-0-ap-south-1.pooler.supabase.com:6543/postgres"
    tx_creds = parse_and_validate_connection_url(tx_url)
    assert tx_creds.variant == RelationalDBVariant.SUPABASE
    assert tx_creds.port == 6543
    assert tx_creds.connect_args.get("prepare_threshold") is None


def test_accepts_cloud_and_local_postgresql_and_mssql_urls() -> None:
    pg_cloud = parse_and_validate_connection_url(
        "postgres://analyst:Pass123@analytics-db.c9akciq32.us-east-1.rds.amazonaws.com:5432/prod"
    )
    assert pg_cloud.variant == RelationalDBVariant.POSTGRESQL
    assert pg_cloud.dialect == "postgres"
    assert pg_cloud.ssl_enabled is True

    pg_local = parse_and_validate_connection_url(
        "postgresql://postgres:localpass@localhost:5432/devdb"
    )
    assert pg_local.variant == RelationalDBVariant.POSTGRESQL
    assert pg_local.host == "localhost"
    assert "sslmode=prefer" in pg_local.driver_url

    pg_local_ip = parse_and_validate_connection_url(
        "postgresql://postgres@127.0.0.1:5432/devdb"
    )
    assert pg_local_ip.variant == RelationalDBVariant.POSTGRESQL
    assert pg_local_ip.host == "127.0.0.1"

    mssql_cloud = parse_and_validate_connection_url(
        "mssql://reader:Pass123@corp-sql.database.windows.net:1433/warehouse"
    )
    assert mssql_cloud.variant == RelationalDBVariant.MSSQL
    assert mssql_cloud.dialect == "tsql"
    assert mssql_cloud.port == 1433
    assert mssql_cloud.ssl_enabled is True

    mssql_local = parse_and_validate_connection_url(
        "sqlserver://sa:StrongLocalPass1!@localhost:1433/master"
    )
    assert mssql_local.variant == RelationalDBVariant.MSSQL
    assert mssql_local.host == "localhost"
    assert mssql_local.port == 1433
    assert mssql_local.ssl_enabled is False


@pytest.mark.parametrize(
    "bad_url",
    [
        "mysql://user:pass@mysql.cloud.example.com:3306/appdb",
        "mariadb://user:pass@mariadb.cloud.example.com:3306/appdb",
        "sqlite:///./local.db",
        "oracle://user:pass@oracle.cloud.example.com:1521/orcl",
        "mongodb://user:pass@cluster.mongodb.net/mydb",
    ],
)
def test_rejects_unsupported_database_variants(bad_url: str) -> None:
    with pytest.raises(UnsupportedVariantError):
        parse_and_validate_connection_url(bad_url)


def test_rejects_variant_mismatch_and_optional_local_block(monkeypatch: pytest.MonkeyPatch) -> None:
    with pytest.raises(UnsupportedVariantError):
        parse_and_validate_connection_url(
            "postgresql://u:p@db.example.com:5432/mydb",
            requested_variant=RelationalDBVariant.MSSQL,
        )

    with pytest.raises(UnsupportedVariantError):
        parse_and_validate_connection_url(
            "mssql://u:p@sql.example.com:1433/mydb",
            requested_variant=RelationalDBVariant.SUPABASE,
        )

    monkeypatch.setattr(settings, "ALLOW_LOCAL_DB_HOSTS", False)
    for local_url in (
        "postgresql://u:p@localhost:5432/mydb",
        "postgresql://u:p@127.0.0.1:5432/mydb",
        "mssql://u:p@0.0.0.0:1433/mydb",
    ):
        with pytest.raises(ValidationError):
            parse_and_validate_connection_url(local_url)


def test_rejects_missing_cloud_credentials() -> None:
    with pytest.raises(ValidationError):
        parse_and_validate_connection_url("postgresql://postgres@db.example.supabase.co:5432/postgres")

    with pytest.raises(ValidationError):
        parse_and_validate_connection_url("postgresql://postgres:secret@db.example.supabase.co:5432/")
