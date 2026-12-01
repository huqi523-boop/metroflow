import io
import json
import sqlite3
import sys
from contextlib import closing, redirect_stdout
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from postgres.B.cli import compare_daily, grouped_metrics, main, od_pair_mismatches, persist_files


class ReconciliationTests(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)
        self.db.execute("PRAGMA foreign_keys = ON")
        schema = Path(__file__).resolve().parents[1] / "schema.sql"
        self.db.executescript(schema.read_text(encoding="utf-8"))
        self.db.executescript("""
            INSERT INTO station VALUES (1, 'first', 0, 0), (2, 'second', 0, 0);
            INSERT INTO calendar VALUES ('2017-05-01', 1);
            INSERT INTO batch (id, kind, filename, source, sha256, demo, status, rows, errors, issues)
            VALUES (1, 'od', 'a', 'source', 'a', 0, 'ready', 1, 0, '[]'),
                   (2, 'od', 'b', 'source', 'b', 0, 'ready', 1, 0, '[]');
            INSERT INTO batch_day VALUES (1, '2017-05-01', 1), (2, '2017-05-01', 1);
            INSERT INTO release (id, label, demo) VALUES (1, 'v1', 0);
            INSERT INTO release_day VALUES (1, 'od', '2017-05-01', 1);
            INSERT INTO od_flow VALUES (1, '2017-05-01', 0, 1, 2, 5),
                                       (2, '2017-05-01', 0, 1, 2, 7);
            INSERT INTO od_daily SELECT batch, day, origin, destination, trips FROM od_flow;
        """)

    def test_batch_transfer_and_version_remapping_cannot_cancel(self):
        source = grouped_metrics(self.db.cursor())
        self.db.execute("UPDATE od_flow SET trips = 12-trips")
        self.db.execute("UPDATE release_day SET batch=2")
        target = grouped_metrics(self.db.cursor())
        differences = [row for row in compare_daily(source, target) if not row["passed"]]
        self.assertEqual([row["batch"] for row in differences if row["table"] == "od_flow"], [1, 2])
        mappings = [row for row in differences if row["table"] == "release_day"]
        self.assertEqual([row["batch"] for row in mappings], [1, 2])
        self.assertIsNone(mappings[0]["target"])
        self.assertIsNone(mappings[1]["source"])

    def test_changed_od_pair_with_same_daily_total_fails(self):
        cursor = self.db.cursor()
        groups = grouped_metrics(cursor)
        self.assertEqual(od_pair_mismatches(cursor, groups), [])
        cursor.execute("UPDATE od_daily SET origin=2, destination=1 WHERE batch=1")
        self.assertEqual(od_pair_mismatches(cursor, groups), [
            {"batch": 1, "day": "2017-05-01", "mismatched_pairs": 2}
        ])

    def test_zero_flow_aggregate_must_exist_for_observed_pair(self):
        self.db.execute("UPDATE od_flow SET trips=0 WHERE batch=1")
        self.db.execute("UPDATE od_daily SET trips=0 WHERE batch=1")
        with closing(self.db.cursor()) as cursor:
            groups = grouped_metrics(cursor)
            self.assertEqual(od_pair_mismatches(cursor, groups), [])
            self.db.execute("DELETE FROM od_daily WHERE batch=1")
            self.assertEqual(od_pair_mismatches(cursor, groups), [
                {"batch": 1, "day": "2017-05-01", "mismatched_pairs": 1}
            ])

    def test_full_migration_stops_on_missing_source_before_pg_connection(self):
        with TemporaryDirectory() as temp:
            root = Path(temp)
            state = root / "state"
            state.mkdir()
            with closing(sqlite3.connect(state / "metroflow.sqlite3")) as snapshot:
                self.db.backup(snapshot)
            args = ["cli", "--state-dir", str(state), "--persistent-root", str(root / "durable")]
            output = io.StringIO()
            with patch.object(sys, "argv", args), redirect_stdout(output):
                with patch("postgres.B.cli.psycopg") as driver:
                    self.assertEqual(main(), 1)
                    driver.connect.assert_not_called()
            report = json.loads(Path(output.getvalue().strip()).read_text(encoding="utf-8"))
            self.assertEqual(report["status"], "file_verification_failed")
            self.assertEqual(report["completed_tables"], [])

    def test_missing_batch_file_fails_even_with_readable_manifest(self):
        with TemporaryDirectory() as temp:
            root = Path(temp)
            report = root / "quality.json"
            report.write_text("{}", encoding="utf-8")
            result = persist_files(root, root / "durable", [report], {"a" * 64: [1]})
            verification = result["verification"]
            self.assertEqual(verification["status"], "error")
            self.assertIn("missing_batch_source", [error["type"] for error in verification["errors"]])
