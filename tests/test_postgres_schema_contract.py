from pathlib import Path
import re
import unittest


ROOT = Path(__file__).resolve().parents[1]
A_DIR = ROOT / "postgres" / "A"
SCHEMA_SQL = A_DIR / "01_schema.sql"
VERIFY_SQL = A_DIR / "02_verify_schema.sql"
INSTALL_PY = A_DIR / "install.py"


def table_names(sql: str) -> set[str]:
    pattern = r'(?im)^CREATE TABLE(?: IF NOT EXISTS)?\s+"?([a-z0-9_]+)"?'
    return {name.lower() for name in re.findall(pattern, sql)}


class PostgresSchemaContractTests(unittest.TestCase):
    def setUp(self):
        self.sql = SCHEMA_SQL.read_text(encoding="utf-8")

    def test_required_files_exist(self):
        for path in (
            SCHEMA_SQL,
            VERIFY_SQL,
            A_DIR / "03_sync_sequences.sql",
            A_DIR / "DATA_DICTIONARY.md",
            A_DIR / "README.md",
            A_DIR / "install.py",
            A_DIR / "install.bat",
            A_DIR / "requirements.txt",
            A_DIR / "VALIDATION_REPORT.md",
        ):
            self.assertTrue(path.is_file(), path)

    def test_table_set_matches_application_schema(self):
        self.assertEqual(table_names(self.sql), {
            "alias", "app_user", "batch", "batch_day", "calendar", "edge",
            "import_audit", "import_scope", "metro_line", "network_log",
            "od_daily", "od_flow", "peak_daily", "release", "release_day",
            "release_od_pair", "release_peak_flow", "session", "settings",
            "station", "station_daily", "station_flow", "station_line",
        })

    def test_constraint_inventory(self):
        self.assertEqual(len(re.findall(r"(?im)^CREATE TABLE\s", self.sql)), 23)
        self.assertEqual(len(re.findall(r"(?im)^\s*CONSTRAINT\s+pk_", self.sql)), 23)
        self.assertEqual(len(re.findall(r"(?im)^\s*CONSTRAINT\s+fk_", self.sql)), 31)
        self.assertEqual(len(re.findall(r"(?im)^\s*CONSTRAINT\s+uk_", self.sql)), 3)
        self.assertEqual(len(re.findall(r"(?im)^\s*CONSTRAINT\s+ck_", self.sql)), 37)

    def test_index_inventory(self):
        self.assertEqual(len(re.findall(r"(?im)^CREATE INDEX\s", self.sql)), 22)

    def test_no_oracle_only_syntax(self):
        forbidden = (
            "VARCHAR2",
            "NUMBER(",
            "CREATE SEQUENCE",
            "CREATE TRIGGER",
            "WHENEVER SQLERROR",
            "SYSTIMESTAMP",
        )
        for token in forbidden:
            self.assertNotIn(token, self.sql.upper())

    def test_verification_avoids_restricted_information_schema(self):
        text = VERIFY_SQL.read_text(encoding="utf-8").lower()
        self.assertNotIn("information_schema", text)
        self.assertIn("pg_catalog.pg_tables", text)

    def test_installer_has_no_plaintext_connection_values(self):
        text = INSTALL_PY.read_text(encoding="utf-8")
        self.assertIn("getpass.getpass", text)
        self.assertNotIn("ORACLE_PASSWORD", text)
        self.assertNotIn("postgresql://", text)


if __name__ == "__main__":
    unittest.main()
