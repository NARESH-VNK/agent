"""Standalone diagnostic script to test a cloud relational DB connection string.

Usage:
    .\.venv\Scripts\python.exe check_connection.py "postgresql://user:pass@host:5432/db"
    # or set TEST_CONNECTION_URL in your shell environment and run:
    .\.venv\Scripts\python.exe check_connection.py
"""

import asyncio
import os
import socket
import sys
from getpass import getpass

from src.relationdb.cache import InMemoryRelationDBManager
from src.relationdb.validator import parse_and_validate_connection_url


def check_dns_and_tcp(host: str, port: int) -> None:
    print(f"\n[1] DNS & TCP Check for {host}:{port}")

    for label, family in (("IPv4 (A)", socket.AF_INET), ("IPv6 (AAAA)", socket.AF_INET6)):
        try:
            infos = socket.getaddrinfo(host, port, family, socket.SOCK_STREAM)
            ips = sorted({info[4][0] for info in infos})
            print(f"  {label}: resolved -> {', '.join(ips)}")
            for ip in ips:
                sock = socket.socket(family, socket.SOCK_STREAM)
                sock.settimeout(5)
                try:
                    sock.connect((ip, port))
                    print(f"    TCP {ip}:{port} -> REACHABLE")
                except OSError as exc:
                    print(f"    TCP {ip}:{port} -> UNREACHABLE ({exc})")
                finally:
                    sock.close()
        except socket.gaierror as exc:
            print(f"  {label}: no usable address ({exc})")


async def check_relationdb(connection_url: str) -> int:
    try:
        creds = parse_and_validate_connection_url(connection_url)
    except Exception as exc:
        print(f"[Validation Failed] {exc}")
        return 1

    print(f"Validated URL: {creds.redacted_url}")
    print(f"Variant: {creds.variant.value} | Dialect: {creds.dialect}")

    check_dns_and_tcp(creds.host, creds.port)

    print("\n[2] Running InMemoryRelationDBManager.connect_and_cache(...)")
    manager = InMemoryRelationDBManager()
    try:
        summary = await manager.connect_and_cache(connection_url, discover_schema=True)
        entry = manager.get_active_entry()
        overview = entry.catalog.overview
        tables = entry.catalog.tables

        print("  Connection: SUCCESS")
        print(f"  Server Version: {summary.server_version}")
        if overview:
            print(f"  Schemas ({len(overview.schemas)}): {[s.schema_name for s in overview.schemas]}")
            print(f"  Total Tables: {overview.total_tables}")
            print(f"  Total Views:  {overview.total_views}")
        if tables:
            print("  Discovered Objects:")
            for tbl in tables:
                print(f"    - {tbl.schema_name}.{tbl.table_name} ({tbl.table_type}, est_rows={tbl.estimated_rows})")
        return 0
    except Exception as exc:
        cause = exc.__cause__ or exc
        print(f"  Connection: FAILED -> {exc}")
        print(f"  Underlying cause: {type(cause).__name__}: {cause}")
        if creds.variant.value == "supabase" and not creds.host.endswith(".pooler.supabase.com"):
            print(
                "\n[Hint] Supabase direct hosts (db.<ref>.supabase.co) are often IPv6-only.\n"
                "       If IPv4 failed or IPv6 is unreachable, copy the 'Session pooler' URL\n"
                "       (*.pooler.supabase.com:5432) from Supabase Dashboard -> Connect."
            )
        return 1
    finally:
        await manager.disconnect()


def main() -> None:
    # if len(sys.argv) > 1:
    #     url = sys.argv[1]
    # elif os.environ.get("TEST_CONNECTION_URL"):
    #     url = os.environ["TEST_CONNECTION_URL"]
    # else:
    url = getpass("Enter connection URL (hidden): ")

    raise SystemExit(asyncio.run(check_relationdb(url)))


if __name__ == "__main__":
    main()
