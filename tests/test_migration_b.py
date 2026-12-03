from __future__ import annotations

import io
import re
import sqlite3
import sys
import tempfile
import unittest
from contextlib import closing, redirect_stdout
from pathlib import Path
from unittest.mock import patch

from postgres.B.file_store import PersistentFileStore
from postgres.B.make_sample import main as make_sample
from postgres.B.make_sample import select_days
from postgres.B.schema_contract import (
    TABLES,
    convert_table_row,
    insert_sql,
    parse_timestamp,
    source_select,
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

    def test_parent_before_child_order(self):
        order = [spec.target for spec in TABLES]
        self.assertLess(order.index("station"), order.index("edge"))
        self.assertLess(order.index("station"), order.index("station_flow"))
        self.assertLess(order.index("batch"), order.index("batch_day"))
        self.assertLess(order.index("batch_day"), order.index("od_flow"))
        self.assertLess(order.index("app_user"), order.index("session"))

    def test_date_window_selection(self):
        days = [f"2017-05-{day:02d}" for day in range(1, 32)]
        self.assertEqual(select_days(days, day=None, days=3, end_day=None), days[-3:])
        self.assertEqual(
            select_days(days, day=None, days=2, end_day="2017-05-10"),
            ["2017-05-09", "2017-05-10"],
        )
        self.assertEqual(
            select_days(days, day="2017-05-04", days=None, end_day=None),
            ["2017-05-04"],
        )

    def test_window_rebuilds_release_totals_from_selected_mapping(self):
        with tempfile.TemporaryDirectory() as temp:
            source = Path(temp) / "source.sqlite3"
            output = Path(temp) / "window.sqlite3"
            with closing(sqlite3.connect(source)) as db:
                db.executescript(SQLITE_SCHEMA)
                db.executescript("""
                    INSERT INTO station VALUES (1,'a',0,0),(2,'b',1,1);
                    INSERT INTO calendar VALUES ('2017-05-01',1),('2017-05-02',1);
                    INSERT INTO batch(id,kind,filename,source,sha256,demo,status,rows,errors,issues)
                    VALUES (1,'od','a','source','a',0,'ready',2,0,'[]'),
                           (2,'od','b','source','b',0,'ready',2,0,'[]');
                    INSERT INTO batch_day VALUES
                        (1,'2017-05-01',1),(1,'2017-05-02',1),(2,'2017-05-02',2);
                    INSERT INTO od_flow VALUES (1,'2017-05-01',420,1,2,3),
                        (1,'2017-05-02',420,1,2,5),(2,'2017-05-02',1020,1,2,9),
                        (2,'2017-05-02',0,2,1,0);
                    INSERT INTO od_daily SELECT batch,day,origin,destination,trips FROM od_flow;
                    INSERT INTO peak_daily VALUES (1,'2017-05-01','morning',1,2,3),
                        (1,'2017-05-02','morning',1,2,5),(2,'2017-05-02','evening',1,2,9);
                    INSERT INTO release(id,label,demo) VALUES (1,'v1',0),(2,'v2',0),(3,'v3',0);
                    INSERT INTO release_day VALUES
                        (1,'od','2017-05-01',1),(1,'od','2017-05-02',1),
                        (2,'od','2017-05-01',1),(2,'od','2017-05-02',2),
                        (3,'od','2017-05-01',1);
                    INSERT INTO release_od_pair VALUES (1,1,2,8),(2,1,2,12),(3,1,2,3);
                    INSERT INTO release_peak_flow VALUES (1,'morning',1,2,8),(2,'morning',1,2,3),
                        (2,'evening',1,2,9),(3,'morning',1,2,3);
                """)
            args = ["make_sample", "--source", str(source), "--output", str(output), "--days", "1"]
            with patch.object(sys, "argv", args), redirect_stdout(io.StringIO()):
                self.assertEqual(make_sample(), 0)
            with closing(sqlite3.connect(output)) as db:
                validate_source_columns(db)
                self.assertEqual(db.execute("PRAGMA foreign_key_check").fetchall(), [])
                self.assertEqual(db.execute("SELECT * FROM release_od_pair ORDER BY release_id").fetchall(), [
                    (1,1,2,5), (2,1,2,9),
                ])
                self.assertEqual(db.execute("SELECT * FROM release_peak_flow ORDER BY release_id").fetchall(), [
                    (1,"morning",1,2,5), (2,"evening",1,2,9),
                ])

    def test_force_rejects_source_aliases_before_writing(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            source = root / "source.sqlite3"
            source.write_bytes(b"original snapshot")
            alias = root / "alias.sqlite3"
            alias.hardlink_to(source)
            sample = root / "sample.sqlite3"
            sample.with_suffix(".json").hardlink_to(source)
            outputs = [source, alias, sample]
            link = root / "symlink.sqlite3"
            try:
                link.symlink_to(source)
            except OSError:
                pass  # Some Windows accounts cannot create symbolic links.
            else:
                outputs.append(link)
            for output in outputs:
                with self.subTest(output=output):
                    args = ["make_sample", "--source", str(source), "--output", str(output),
                            "--days", "1", "--force"]
                    with patch.object(sys, "argv", args), self.assertRaisesRegex(SystemExit, "distinct files"):
                        make_sample()
                    self.assertEqual(source.read_bytes(), b"original snapshot")
            self.assertTrue(alias.samefile(source))
            self.assertFalse(sample.exists())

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

    def test_source_resume_query_uses_primary_key_cursor(self):
        od_flow = next(
            item for item in TABLES if item.target == "od_flow"
        )
        query = source_select(
            od_flow, (2, "2017-06-25", 610, 2041, 2022)
        )
        self.assertIn("WHERE", query)
        self.assertIn("ORDER BY", query)
        self.assertEqual(query.count("?"), 5)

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
