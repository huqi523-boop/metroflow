#!/usr/bin/env python3
"""Verify a MetroFlow Oracle connection without printing credentials."""

from __future__ import annotations

import argparse
import json
import os
import sys

try:
    import oracledb
except ImportError:
    print("python-oracledb is not installed; run: pip install -r oracle/A/requirements.txt", file=sys.stderr)
    raise SystemExit(2)


def required_env(name: str) -> str:
    value = os.environ.get(name, "").strip()
    if not value:
        raise RuntimeError(f"Missing required environment variable: {name}")
    return value


def connect_options() -> dict[str, str]:
    options = {
        "user": required_env("ORACLE_USER"),
        "password": required_env("ORACLE_PASSWORD"),
        "dsn": required_env("ORACLE_DSN"),
    }
    for env_name, option_name in (
        ("ORACLE_CONFIG_DIR", "config_dir"),
        ("ORACLE_WALLET_DIR", "wallet_location"),
        ("ORACLE_WALLET_PASSWORD", "wallet_password"),
    ):
        value = os.environ.get(env_name, "").strip()
        if value:
            options[option_name] = value
    return options


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--expect-tables",
        type=int,
        default=None,
        help="Require this number of tables in the connected schema.",
    )
    args = parser.parse_args()

    try:
        with oracledb.connect(**connect_options()) as connection:
            with connection.cursor() as cursor:
                cursor.execute(
                    """
                    SELECT USER,
                           SYS_CONTEXT('USERENV', 'DB_NAME'),
                           SYS_CONTEXT('USERENV', 'SERVER_HOST')
                      FROM DUAL
                    """
                )
                schema, database, host = cursor.fetchone()

                cursor.execute("SELECT COUNT(*) FROM USER_TABLES")
                table_count = cursor.fetchone()[0]

                if args.expect_tables is not None and table_count != args.expect_tables:
                    raise RuntimeError(
                        f"Expected {args.expect_tables} tables in {schema}, found {table_count}"
                    )

                print(json.dumps({
                    "status": "ok",
                    "schema": schema,
                    "database": database,
                    "host": host,
                    "table_count": table_count,
                }, ensure_ascii=False))
        return 0
    except Exception as exc:
        print(f"Oracle connection check failed: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
