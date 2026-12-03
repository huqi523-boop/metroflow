from __future__ import annotations

import sqlite3
import tempfile
import unittest
from pathlib import Path

from postgres.B.file_store import PersistentFileStore
from postgres.B.make_sample import select_days
from postgres.B.schema_contract import (
    TABLES,
    convert_table_row,
    insert_sql,
    source_select,
    upsert_sql,
    validate_source_columns,
)


ROOT = Path(__file__).resolve().parents[1]


class MigrationContractTests(unittest.TestCase):
    def test_source_contract_and_daily_metrics(self):
        db = sqlite3.connect(":memory:")
        db.executescript((ROOT / "schema.sql").read_text(encoding="utf-8"))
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
