from __future__ import annotations

import getpass
from pathlib import Path
import sys

try:
    import psycopg
except ImportError:
    print("Missing psycopg. Run install.bat instead.")
    raise SystemExit(2)


BASE = Path(__file__).resolve().parent
SCHEMA = BASE / "01_schema.sql"
TABLE_NAMES = (
    "station",
    "metro_line",
    "station_line",
    "edge",
    "alias",
    "calendar",
    "batch",
    "batch_day",
    "import_scope",
    "import_audit",
    "station_flow",
    "station_daily",
    "od_flow",
    "od_daily",
    "peak_daily",
    "release",
    "release_day",
    "release_od_pair",
    "release_peak_flow",
    "settings",
    "app_user",
    "session",
    "network_log",
)


def ask(label: str, default: str | None = None) -> str:
    value = input(f"{label}" + (f" [{default}]" if default else "") + ": ").strip()
    return value or (default or "")


def get_table_count(cursor) -> int:
    cursor.execute(
        """
        SELECT count(*)
        FROM pg_catalog.pg_tables
        WHERE schemaname = 'public'
          AND tablename = ANY(%s)
        """,
        (list(TABLE_NAMES),),
    )
    return cursor.fetchone()[0]


def main() -> int:
    print("MetroFlow PostgreSQL 23-table installer")
    print("Enter the RDS connection values. The password is hidden.\n")

    connection_options = {
        "host": ask("RDS address"),
        "port": int(ask("Port", "5432")),
        "dbname": ask("Database", "postgres"),
        "user": ask("Database user", "metroflow_app"),
        "password": getpass.getpass("Database password: "),
        "sslmode": ask("SSL mode", "prefer"),
        "connect_timeout": 15,
        "autocommit": True,
        "application_name": "metroflow_schema_installer",
    }

    try:
        with psycopg.connect(**connection_options) as connection:
            with connection.cursor() as cursor:
                before = get_table_count(cursor)
                if before == 0:
                    cursor.execute(SCHEMA.read_text(encoding="utf-8"))
                    print("Schema installation executed.")
                elif before == len(TABLE_NAMES):
                    print("All 23 tables already exist; installation skipped.")
                else:
                    print(
                        f"Partial schema detected: {before}/23 tables. "
                        "Use an empty database or inspect the existing tables."
                    )
                    return 1

                cursor.execute("SELECT current_database(), current_user")
                database, user = cursor.fetchone()
                after = get_table_count(cursor)

        print(f"\nDatabase: {database}")
        print(f"User: {user}")
        print(f"MetroFlow tables: {after}/23")
        return 0 if after == len(TABLE_NAMES) else 1
    except psycopg.Error as error:
        print("\nDatabase error:")
        print(error)
        print(
            "\nCheck the RDS address, account, password, whitelist and "
            "whether this account can create tables in schema public."
        )
        return 1
    except (OSError, ValueError) as error:
        print(f"\nInput or file error: {error}")
        return 2


if __name__ == "__main__":
    sys.exit(main())
