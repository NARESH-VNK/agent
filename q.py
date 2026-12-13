
import psycopg
from urllib.parse import quote

# Paste your Supabase SESSION POOLER connection string here.
DATABASE_URL = "postgresql://postgres.tksxutgdcznosxyjcubc:N123N123P123P12@aws-0-ap-south-1.pooler.supabase.com:5432/postgres"


def test_connection():

    print("=" * 60)
    print("       SUPABASE SESSION POOLER TEST")
    print("=" * 60)

    try:
        with psycopg.connect(
            DATABASE_URL,
            connect_timeout=15,
            sslmode="require"
        ) as conn:

            with conn.cursor() as cur:

                # 1. Test connection
                cur.execute("""
                    SELECT current_database(), current_user,
                           version();
                """)

                database, user, version = cur.fetchone()

                print("\n[CONNECTION SUCCESSFUL]")
                print("Database:", database)
                print("User:", user)
                print("Version:", version.split(",")[0])

                # 2. Discover schemas
                cur.execute("""
                    SELECT schema_name
                    FROM information_schema.schemata
                    WHERE schema_name NOT IN (
                        'information_schema',
                        'pg_catalog'
                    )
                    ORDER BY schema_name;
                """)

                schemas = [row[0] for row in cur.fetchall()]

                print("\n" + "=" * 60)
                print("DISCOVERED SCHEMAS")
                print("=" * 60)

                total_tables = 0

                # 3. Discover tables and views
                for schema in schemas:

                    cur.execute("""
                        SELECT table_name, table_type
                        FROM information_schema.tables
                        WHERE table_schema = 'public'
                        AND table_type = 'BASE TABLE'
                        ORDER BY table_name;
                    """)

                    tables = cur.fetchall()

                    # print(f"\nSCHEMA: {schema}")

                    if not tables:
                        print("  No accessible tables/views")
                        continue

                    for table_name, table_type in tables:
                        print(f"  - {table_name} [{table_type}]")

                        if table_type == "BASE TABLE":
                            total_tables += 1

                print("\n" + "=" * 60)
                print("TOTAL ACCESSIBLE TABLES:", total_tables)
                print("=" * 60)

    except psycopg.OperationalError as e:
        print("\n[CONNECTION FAILED]")
        print("Reason:", e)

    except Exception as e:
        print("\n[ERROR]")
        print("Reason:", e)


if __name__ == "__main__":
    test_connection()
