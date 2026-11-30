from __future__ import annotations

import re
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
ORACLE = ROOT / "oracle" / "A"

EXPECTED_TABLES = {
    "STATION", "EDGE", "ALIAS", "CALENDAR", "BATCH", "BATCH_DAY",
    "IMPORT_SCOPE", "IMPORT_AUDIT", "STATION_FLOW", "OD_FLOW",
    "OD_DAILY", "RELEASE", "RELEASE_DAY", "SETTINGS", "SESSION",
    "NETWORK_LOG",
}

EXPECTED_INDEXES = {
    "IDX_CALENDAR_WORKDAY", "IDX_BATCH_KIND_STATUS", "IDX_BATCH_DAY_DAY",
    "IDX_EDGE_B", "IDX_ALIAS_STATION", "IDX_STATION_FLOW_STATION",
    "IDX_OD_FLOW_ORIGIN", "IDX_OD_FLOW_DESTINATION", "IDX_OD_DAILY_ORIGIN",
    "IDX_OD_DAILY_DESTINATION", "IDX_RELEASE_DAY_BATCH",
    "IDX_SESSION_EXPIRES", "IDX_NETWORK_LOG_CREATED",
}


class OracleSchemaContractTests(unittest.TestCase):
    def test_schema_has_repository_baseline_tables(self):
        text = (ORACLE / "01_schema.sql").read_text(encoding="utf-8")
        tables = set(re.findall(r"CREATE TABLE\s+(?:\"([A-Z_]+)\"|([A-Z_]+))\s*\(", text))
        tables = {quoted or plain for quoted, plain in tables}
        self.assertEqual(tables, EXPECTED_TABLES)

    def test_reserved_identifiers_are_quoted(self):
        text = (ORACLE / "01_schema.sql").read_text(encoding="utf-8")
        self.assertIn('CREATE TABLE "SESSION"', text)
        self.assertIn('"ROWS"', text)
        self.assertIn('"START"', text)
        self.assertIn('"END"', text)

    def test_index_inventory(self):
        text = (ORACLE / "03_indexes.sql").read_text(encoding="utf-8")
        indexes = set(re.findall(r"CREATE INDEX\s+([A-Z_]+)", text))
        self.assertEqual(indexes, EXPECTED_INDEXES)

    def test_user_script_requires_hidden_password(self):
        text = (ORACLE / "00_create_app_user.sql").read_text(encoding="utf-8")
        self.assertIn("ACCEPT APP_PASSWORD", text)
        self.assertIn(" HIDE", text)
        self.assertIn('IDENTIFIED BY "&APP_PASSWORD"', text)
        self.assertNotIn("GRANT DBA", text)
        self.assertNotIn("SYSDBA", text)

    def test_deliverables_exist(self):
        for name in (
            "README.md", "DATA_DICTIONARY.md",
            "VALIDATION_REPORT.md", "connection_check.py", "smoke_test.py",
        ):
            self.assertTrue((ORACLE / name).is_file(), name)


if __name__ == "__main__":
    unittest.main()
