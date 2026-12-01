from __future__ import annotations

import re
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path

from postgres.B.file_store import PersistentFileStore
from postgres.B.schema_contract import (
    TABLES,
    convert_table_row,
    insert_sql,
    parse_timestamp,
    upsert_sql,
    validate_source_columns,
)


ROOT = Path(__file__).resolve().parents[1]
SQLITE_SCHEMA = (ROOT / "schema.sql").read_text(encoding="utf-8")


class MigrationContractTests(unittest.TestCase):
    def test_source_contract_and_daily_metrics(self):
        db = sqlite3.connect(":memory:")
        db.executescript(SQLITE_SCHEMA)
        validate_source_columns(db)
        self.assertEqual(len(TABLES), 23)
        source_tables = {
            row[0]
            for row in db.execute(
                "SELECT name FROM sqlite_master "
                "WHERE type = 'table' AND name NOT LIKE 'sqlite_%'"
            )
        }
        self.assertEqual({spec.source for spec in TABLES}, source_tables)
        self.assertEqual(
            {spec.target for spec in TABLES},
            {name.lower() for name in source_tables},
        )
        daily_tables = {
            spec.target for spec in TABLES if spec.day_column
        }
        self.assertEqual(
            daily_tables,
            {
                "calendar",
                "batch_day",
                "station_flow",
                "station_daily",
                "od_flow",
                "od_daily",
                "peak_daily",
                "release_day",
            },
        )
        db.close()

    def test_postgres_schema_matches_migration_columns_keys_and_order(self):
        ddl = (ROOT / "postgres" / "A" / "01_schema.sql").read_text(encoding="utf-8")
        blocks = dict(re.findall(r'CREATE TABLE "?([a-z_]+)"? \((.*?)\n\);', ddl, re.S))
        self.assertEqual(set(blocks), {spec.target for spec in TABLES})
        with closing(sqlite3.connect(":memory:")) as db:
            db.executescript(SQLITE_SCHEMA)
            migrated = set()
            for spec in TABLES:
                with self.subTest(table=spec.target):
                    body = blocks[spec.target]
                    pg_columns = re.findall(
                        r'^    "?([a-z][a-z0-9_]*)"?[ \t]+'
                        r'(?:smallint|integer|bigint|date|timestamptz|varchar|char|text|double precision)\b',
                        body, re.M,
                    )
                    self.assertCountEqual(spec.target_column_names, pg_columns)
                    keys = re.search(r"PRIMARY KEY \(([^)]+)\)", body).group(1)
                    self.assertEqual(spec.keys, tuple(name.strip(' "') for name in keys.split(",")))
                    parents = {row[2] for row in db.execute(f'PRAGMA foreign_key_list("{spec.source}")')}
                    self.assertEqual(set(re.findall(r"REFERENCES ([a-z_]+)\(", body)), parents)
                    self.assertTrue(parents <= migrated, parents - migrated)
                    migrated.add(spec.target)

    def test_source_schema_drift_is_reported_together(self):
        with closing(sqlite3.connect(":memory:")) as db:
            db.executescript(SQLITE_SCHEMA)
            db.executescript("""
                DROP TABLE peak_daily;
                CREATE TABLE cleaning_run(id INTEGER PRIMARY KEY);
                ALTER TABLE station ADD COLUMN district TEXT;
                ALTER TABLE app_user RENAME COLUMN role TO legacy_role;
            """)
            with self.assertRaises(RuntimeError) as raised:
                validate_source_columns(db)
        for issue in ("missing tables: peak_daily", "unmapped tables: cleaning_run",
                      "station unmapped columns: district", "app_user missing columns: role"):
            self.assertIn(issue, str(raised.exception))

    def test_nullable_session_owner_is_preserved(self):
        session = next(item for item in TABLES if item.target == "session")
        for owner in (None, 7):
            with self.subTest(owner=owner):
                row = {"token": "t" * 64, "user_id": owner, "expires": 3600}
                converted = dict(zip(session.target_column_names, convert_table_row(session, row)))
                self.assertEqual(converted["user_id"], owner)

    def test_timestamp_preserves_the_instant_across_midnight(self):
        timestamp = parse_timestamp("2017-05-01T02:30:00.123456+08:00")
        self.assertEqual(timestamp.isoformat(), "2017-04-30T18:30:00.123456+00:00")
        self.assertEqual(timestamp, parse_timestamp("2017-04-30 18:30:00.123456"))

    def test_missing_manifest_fails_restart_verification(self):
        with tempfile.TemporaryDirectory() as temp:
            status = PersistentFileStore(Path(temp)).verify()
        self.assertEqual(status["status"], "error")
        self.assertEqual(status["checked_files"], 0)
        self.assertIn({"type": "missing_manifest"}, status["errors"])

    def test_date_and_null_boundary_conversion(self):
        spec = next(
            item for item in TABLES if item.target == "import_scope"
        )
        converted = convert_table_row(
            spec,
            {"batch": 1, "start": "", "end": "2017-08-31"},
        )
        self.assertEqual(converted[0], 1)
        self.assertIsNone(converted[1])
        self.assertEqual(converted[2].isoformat(), "2017-08-31")

    def test_postgres_statements_quote_reserved_names(self):
        batch = next(item for item in TABLES if item.target == "batch")
        session = next(item for item in TABLES if item.target == "session")
        self.assertIn('"rows"', insert_sql(batch))
        self.assertIn("ON CONFLICT", upsert_sql(batch))
        self.assertIn('INTO "session"', upsert_sql(session))
        self.assertIn("%s", insert_sql(batch))
        self.assertNotIn(":1", insert_sql(batch))

    def test_persistent_store_survives_recreation(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            source = root / "upload.csv"
            source.write_text(
                "date,station,entries\n2017-05-01,1,10\n",
                encoding="utf-8",
            )
            store = PersistentFileStore(root / "durable")
            record = store.persist(
                source, "source", batch_ids=[7], source_root=root
            )
            source.write_text(
                "changed after persistence", encoding="utf-8"
            )
            reopened = PersistentFileStore(root / "durable")
            result = reopened.verify(check_hashes=True)
            self.assertEqual(result["status"], "ok")
            self.assertEqual(result["checked_files"], 1)
            object_path = reopened.root / record["relative_path"]
            self.assertIn(
                "2017-05-01",
                object_path.read_text(encoding="utf-8"),
            )


if __name__ == "__main__":
    unittest.main()
