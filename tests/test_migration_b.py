from __future__ import annotations

import sqlite3
import tempfile
import unittest
from pathlib import Path

from oracle.migration.file_store import PersistentFileStore
from oracle.migration.schema_contract import (
    TABLES,
    convert_table_row,
    insert_sql,
    merge_sql,
    validate_source_columns,
)


BASELINE_SCHEMA = """
CREATE TABLE station(id INTEGER PRIMARY KEY, name TEXT, lon REAL, lat REAL);
CREATE TABLE edge(a INTEGER, b INTEGER, PRIMARY KEY(a,b));
CREATE TABLE alias(code TEXT PRIMARY KEY, station_id INTEGER);
CREATE TABLE calendar(day TEXT PRIMARY KEY, workday INTEGER);
CREATE TABLE batch(id INTEGER PRIMARY KEY, kind TEXT, filename TEXT, source TEXT, sha256 TEXT,
                   demo INTEGER, status TEXT, rows INTEGER, errors INTEGER, issues TEXT, created TEXT);
CREATE TABLE batch_day(batch INTEGER, day TEXT, rows INTEGER, PRIMARY KEY(batch,day));
CREATE TABLE import_scope(batch INTEGER PRIMARY KEY, start TEXT, end TEXT);
CREATE TABLE import_audit(batch INTEGER PRIMARY KEY, source_rows INTEGER, stored_rows INTEGER,
                          source_total INTEGER, stored_total INTEGER);
CREATE TABLE station_flow(batch INTEGER, day TEXT, minute INTEGER, station_id INTEGER,
                          entries INTEGER, exits INTEGER,
                          PRIMARY KEY(batch,day,minute,station_id));
CREATE TABLE od_flow(batch INTEGER, day TEXT, minute INTEGER, origin INTEGER, destination INTEGER,
                     trips INTEGER, PRIMARY KEY(batch,day,minute,origin,destination));
CREATE TABLE od_daily(batch INTEGER, day TEXT, origin INTEGER, destination INTEGER, trips INTEGER,
                      PRIMARY KEY(batch,day,origin,destination));
CREATE TABLE release(id INTEGER PRIMARY KEY, label TEXT, demo INTEGER, created TEXT);
CREATE TABLE release_day(release_id INTEGER, kind TEXT, day TEXT, batch INTEGER,
                         PRIMARY KEY(release_id,kind,day));
CREATE TABLE settings(key TEXT PRIMARY KEY, value TEXT);
CREATE TABLE session(token TEXT PRIMARY KEY, expires INTEGER);
CREATE TABLE network_log(id INTEGER PRIMARY KEY, detail TEXT, created TEXT);
"""


class MigrationContractTests(unittest.TestCase):
    def test_source_contract_and_daily_metrics(self):
        with tempfile.TemporaryDirectory() as temp:
            db = sqlite3.connect(Path(temp) / "source.sqlite3")
            db.executescript(BASELINE_SCHEMA)
            validate_source_columns(db)
            self.assertEqual(len(TABLES), 16)
            daily_tables = {spec.target for spec in TABLES if spec.day_column}
            self.assertEqual(
                daily_tables,
                {"CALENDAR", "BATCH_DAY", "STATION_FLOW", "OD_FLOW", "OD_DAILY", "RELEASE_DAY"},
            )
            db.close()

    def test_date_and_null_boundary_conversion(self):
        spec = next(item for item in TABLES if item.target == "IMPORT_SCOPE")
        converted = convert_table_row(
            spec,
            {"batch": 1, "start": "", "end": "2017-08-31"},
        )
        self.assertEqual(converted[0], 1)
        self.assertIsNone(converted[1])
        self.assertEqual(converted[2].isoformat(), "2017-08-31")

    def test_merge_sql_keeps_reserved_column_names(self):
        batch = next(item for item in TABLES if item.target == "BATCH")
        session = next(item for item in TABLES if item.target == "SESSION")
        self.assertIn('"ROWS"', insert_sql(batch))
        self.assertIn('MERGE INTO BATCH', merge_sql(batch))
        self.assertIn('MERGE INTO "SESSION"', merge_sql(session))

    def test_persistent_store_survives_recreation(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            source = root / "upload.csv"
            source.write_text("date,station,entries\n2017-05-01,1,10\n", encoding="utf-8")
            store = PersistentFileStore(root / "durable")
            record = store.persist(source, "source", batch_ids=[7], source_root=root)
            source.write_text("changed after persistence", encoding="utf-8")
            reopened = PersistentFileStore(root / "durable")
            result = reopened.verify(check_hashes=True)
            self.assertEqual(result["status"], "ok")
            self.assertEqual(result["checked_files"], 1)
            object_path = reopened.root / record["relative_path"]
            self.assertIn("2017-05-01", object_path.read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
