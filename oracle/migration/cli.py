from __future__ import annotations

import argparse
import json
import os
import shutil
import sqlite3
import sys
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any

try:
    import oracledb
except ImportError:
    oracledb = None

from oracle.connection_check import connect_options
from oracle.migration.file_store import PersistentFileStore, atomic_write_json, hash_file, utc_now
from oracle.migration.schema_contract import (
    TABLES,
    convert_table_row,
    insert_sql,
    merge_sql,
    q,
    source_q,
    source_select,
    target_table,
    validate_source_columns,
)


ROOT = Path(__file__).resolve().parents[2]


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Migrate the 16-table MetroFlow repository baseline from SQLite to Oracle."
    )
    parser.add_argument("--state-dir", type=Path, default=os.environ.get("METROFLOW_STATE"))
    parser.add_argument("--snapshot-dir", type=Path)
    parser.add_argument("--persistent-root", type=Path, default=os.environ.get("METROFLOW_PERSIST_ROOT"))
    parser.add_argument("--report-dir", type=Path)
    parser.add_argument("--report-source", type=Path, action="append", default=[])
    parser.add_argument("--batch-size", type=int, default=5000)
    parser.add_argument("--include-sessions", action="store_true")
    parser.add_argument("--resume", action="store_true")
    parser.add_argument("--skip-files", action="store_true")
    parser.add_argument("--files-only", action="store_true")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--no-sequence-sync", action="store_true")
    return parser.parse_args()


def snapshot_database(source_database: Path, snapshot_dir: Path) -> tuple[Path, str, int]:
    if not source_database.is_file():
        raise FileNotFoundError(source_database)
    snapshot_dir.mkdir(parents=True, exist_ok=True)
    required = source_database.stat().st_size
    free = shutil.disk_usage(snapshot_dir).free
    if free < required * 1.05:
        raise RuntimeError(
            f"Insufficient snapshot disk space: required={required}, available={free}"
        )
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    snapshot = snapshot_dir / f"metroflow-pre-oracle-{stamp}.sqlite3"
    if snapshot.exists():
        raise FileExistsError(snapshot)
    source = sqlite3.connect(f"{source_database.resolve().as_uri()}?mode=ro", uri=True)
    destination = sqlite3.connect(snapshot)
    try:
        source.backup(destination)
        destination.commit()
        check = destination.execute("PRAGMA quick_check").fetchone()[0]
        if check != "ok":
            raise RuntimeError(f"Snapshot quick_check failed: {check}")
    finally:
        destination.close()
        source.close()
    return snapshot, hash_file(snapshot), snapshot.stat().st_size


def source_counts(connection: sqlite3.Connection, include_sessions: bool) -> dict[str, int]:
    counts = {}
    for spec in TABLES:
        if spec.source == "session" and not include_sessions:
            counts[spec.target] = 0
            continue
        counts[spec.target] = connection.execute(
            f"SELECT COUNT(*) FROM {source_q(spec.source)}"
        ).fetchone()[0]
    return counts


def session_source_rows(connection: sqlite3.Connection) -> int:
    return int(connection.execute("SELECT COUNT(*) FROM \"session\"").fetchone()[0])


def daily_source_counts(connection: sqlite3.Connection) -> dict[str, list[dict[str, Any]]]:
    result = {}
    for spec in TABLES:
        if not spec.day_column:
            continue
        expressions = ["COUNT(*) AS ROW_COUNT"]
        for name, expression in spec.day_metrics:
            if name == "row_count":
                continue
            expressions.append(f"COALESCE({expression}, 0) AS {name.upper()}")
        query = (
            f"SELECT {source_q(spec.day_column)} AS DAY, {', '.join(expressions)} "
            f"FROM {source_q(spec.source)} GROUP BY {source_q(spec.day_column)} "
            f"ORDER BY {source_q(spec.day_column)}"
        )
        rows = []
        for row in connection.execute(query):
            values = {
                "day": str(row[0]),
                "row_count": int(row[1]),
            }
            for index, (name, _) in enumerate(spec.day_metrics[1:], 2):
                values[name] = int(row[index])
            rows.append(values)
        result[spec.target] = rows
    return result


def default_reports(state_dir: Path, extra: list[Path]) -> list[Path]:
    candidates = [ROOT / "data" / "import_quality_report.json"]
    for directory in (state_dir, state_dir / "reports"):
        if directory.exists():
            candidates.extend(
                path for path in directory.rglob("*")
                if path.is_file()
                and any(token in path.name.lower() for token in ("report", "quality", "cleaning", "verification"))
            )
    candidates.extend(extra)
    return sorted({path.resolve() for path in candidates if path.is_file()})


def batch_ids_by_sha(connection: sqlite3.Connection) -> dict[str, list[int]]:
    result: dict[str, list[int]] = {}
    for batch_id, sha256 in connection.execute("SELECT id, sha256 FROM batch"):
        result.setdefault(sha256, []).append(int(batch_id))
    return result


def persist_files(
    state_dir: Path,
    persistent_root: Path,
    reports: list[Path],
    batch_map: dict[str, list[int]],
) -> dict[str, Any]:
    store = PersistentFileStore(persistent_root)
    source_dir = state_dir / "sources"
    source_files = sorted(path for path in source_dir.rglob("*") if path.is_file()) if source_dir.exists() else []
    inventory = [(path, "source") for path in source_files] + [(path, "report") for path in reports]
    required = sum(path.stat().st_size for path, _ in inventory)
    free = store.disk_free_bytes()
    if free < required * 1.05:
        raise RuntimeError(
            f"Insufficient persistent disk space: required={required}, available={free}"
        )
    records = []
    for path, category in inventory:
        ids = batch_map.get(path.name, []) if category == "source" else []
        records.append(
            store.persist(
                path,
                category,
                logical_name=path.name,
                batch_ids=ids,
                source_root=state_dir if path.is_relative_to(state_dir) else ROOT,
            )
        )
    verification = store.verify(check_hashes=True)
    return {
        "root": str(persistent_root.resolve()),
        "manifest": str(store.manifest_path),
        "required_bytes": required,
        "free_bytes_before": free,
        "files": records,
        "verification": verification,
    }


def oracle_counts(connection) -> dict[str, int]:
    result = {}
    with connection.cursor() as cursor:
        for spec in TABLES:
            cursor.execute(f"SELECT COUNT(*) FROM {target_table(spec)}")
            result[spec.target] = int(cursor.fetchone()[0])
    return result


def migrate_table(
    source_db: sqlite3.Connection,
    oracle_connection,
    spec,
    batch_size: int,
    resume: bool,
) -> dict[str, Any]:
    source_count = source_db.execute(
        f"SELECT COUNT(*) FROM {source_q(spec.source)}"
    ).fetchone()[0]
    sql = merge_sql(spec) if resume else insert_sql(spec)
    processed = 0
    reader = source_db.execute(source_select(spec))
    with oracle_connection.cursor() as cursor:
        while True:
            rows = reader.fetchmany(batch_size)
            if not rows:
                break
            converted = [
                convert_table_row(spec, dict(zip(spec.source_column_names, row)))
                for row in rows
            ]
            cursor.executemany(sql, converted)
            processed += len(converted)
            print(f"{spec.target}: {processed}/{source_count}", file=sys.stderr)
        oracle_connection.commit()
        cursor.execute(f"SELECT COUNT(*) FROM {target_table(spec)}")
        target_count = int(cursor.fetchone()[0])
    return {
        "table": spec.target,
        "source_rows": int(source_count),
        "migrated_rows": processed,
        "target_rows": target_count,
        "passed": processed == source_count == target_count,
    }


def oracle_daily_counts(connection) -> dict[str, list[dict[str, Any]]]:
    result = {}
    with connection.cursor() as cursor:
        for spec in TABLES:
            if not spec.day_column:
                continue
            expressions = ["COUNT(*) AS ROW_COUNT"]
            for name, expression in spec.day_metrics:
                if name != "row_count":
                    expressions.append(f"NVL({expression}, 0) AS {name.upper()}")
            query = (
                f"SELECT {q(spec.day_column)} AS DAY, {', '.join(expressions)} "
                f"FROM {target_table(spec)} GROUP BY {q(spec.day_column)} "
                f"ORDER BY {q(spec.day_column)}"
            )
            cursor.execute(query)
            rows = []
            for row in cursor.fetchall():
                day_value = row[0]
                values = {
                    "day": (
                        day_value.date().isoformat()
                        if isinstance(day_value, datetime)
                        else day_value.isoformat()
                        if isinstance(day_value, date)
                        else str(day_value)
                    ),
                    "row_count": int(row[1]),
                }
                for index, (name, _) in enumerate(spec.day_metrics[1:], 2):
                    values[name] = int(row[index])
                rows.append(values)
            result[spec.target] = rows
    return result


def sync_sequences(connection) -> None:
    block = """
    DECLARE
        PROCEDURE SYNC_SEQUENCE(P_SEQUENCE VARCHAR2, P_TABLE VARCHAR2, P_COLUMN VARCHAR2) IS
            V_MAX NUMBER;
            V_NEXT NUMBER;
        BEGIN
            EXECUTE IMMEDIATE 'SELECT NVL(MAX(' || DBMS_ASSERT.SIMPLE_SQL_NAME(P_COLUMN) ||
                              '), 0) FROM ' || DBMS_ASSERT.SIMPLE_SQL_NAME(P_TABLE) INTO V_MAX;
            LOOP
                EXECUTE IMMEDIATE 'SELECT ' || DBMS_ASSERT.SIMPLE_SQL_NAME(P_SEQUENCE) ||
                                  '.NEXTVAL FROM DUAL' INTO V_NEXT;
                EXIT WHEN V_NEXT > V_MAX;
            END LOOP;
        END;
    BEGIN
        SYNC_SEQUENCE('SEQ_STATION', 'STATION', 'ID');
        SYNC_SEQUENCE('SEQ_BATCH', 'BATCH', 'ID');
        SYNC_SEQUENCE('SEQ_RELEASE', 'RELEASE', 'ID');
        SYNC_SEQUENCE('SEQ_NETWORK_LOG', 'NETWORK_LOG', 'ID');
    END;
    """
    with connection.cursor() as cursor:
        cursor.execute(block)
    connection.commit()


def compare_daily(source: dict, target: dict) -> list[dict[str, Any]]:
    results = []
    for table, source_days in source.items():
        target_days = {row["day"]: row for row in target.get(table, [])}
        for source_row in source_days:
            target_row = target_days.get(source_row["day"])
            passed = target_row == source_row
            results.append({
                "table": table,
                "day": source_row["day"],
                "source": source_row,
                "target": target_row,
                "passed": passed,
            })
    return results


def write_report(report_dir: Path, report: dict[str, Any]) -> Path:
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    path = report_dir / f"migration-{stamp}.json"
    atomic_write_json(path, report)
    return path


def main() -> int:
    args = parse_args()
    if not args.state_dir:
        raise SystemExit("--state-dir or METROFLOW_STATE is required")
    state_dir = args.state_dir.resolve()
    snapshot_dir = (args.snapshot_dir or state_dir.parent / "backups").resolve()
    report_dir = (args.report_dir or state_dir.parent / "exports" / "migration").resolve()
    if args.batch_size < 1:
        raise SystemExit("--batch-size must be positive")

    report: dict[str, Any] = {
        "status": "running",
        "started_at": utc_now(),
        "source_state": str(state_dir),
        "oracle_baseline_tables": [spec.target for spec in TABLES],
        "session_policy": "included" if args.include_sessions else "skipped_active_sessions",
    }
    snapshot = None
    source = None
    try:
        snapshot, snapshot_hash, snapshot_size = snapshot_database(
            state_dir / "metroflow.sqlite3", snapshot_dir
        )
        report["snapshot"] = {
            "path": str(snapshot),
            "sha256": snapshot_hash,
            "size": snapshot_size,
        }
        source = sqlite3.connect(snapshot)
        source.row_factory = sqlite3.Row
        validate_source_columns(source)
        counts = source_counts(source, args.include_sessions)
        report["skipped_session_rows"] = (
            0 if args.include_sessions else session_source_rows(source)
        )
        daily = daily_source_counts(source)
        report["source_counts"] = counts
        report["source_daily_counts"] = daily

        if args.dry_run:
            report["status"] = "source_snapshot_validated"
            report["completed_at"] = utc_now()
            path = write_report(report_dir, report)
            print(path)
            return 0

        if not args.skip_files or args.files_only:
            if not args.persistent_root:
                raise RuntimeError("--persistent-root or METROFLOW_PERSIST_ROOT is required")
            reports = default_reports(state_dir, args.report_source)
            report["file_persistence"] = persist_files(
                state_dir,
                args.persistent_root.resolve(),
                reports,
                batch_ids_by_sha(source),
            )
            if args.files_only:
                file_status = report["file_persistence"]["verification"]["status"]
                report["status"] = "files_persisted" if file_status == "ok" else "file_verification_failed"
                report["completed_at"] = utc_now()
                path = write_report(report_dir, report)
                print(path)
                return 0 if file_status == "ok" else 1

        if oracledb is None:
            raise RuntimeError("python-oracledb is not installed")

        with oracledb.connect(**connect_options()) as connection:
            existing = oracle_counts(connection)
            nonempty = {name: count for name, count in existing.items() if count}
            if nonempty and not args.resume:
                raise RuntimeError(
                    "Target tables are not empty; use --resume to merge idempotently: "
                    + json.dumps(nonempty)
                )
            table_results = []
            for spec in TABLES:
                if spec.source == "session" and not args.include_sessions:
                    table_results.append({
                        "table": spec.target,
                        "source_rows": counts[spec.target],
                        "migrated_rows": 0,
                        "target_rows": int(existing[spec.target]),
                        "passed": int(existing[spec.target]) == 0,
                        "policy": "skipped_active_sessions",
                    })
                    continue
                table_results.append(
                    migrate_table(source, connection, spec, args.batch_size, args.resume)
                )
            if not args.no_sequence_sync:
                sync_sequences(connection)
            target_daily = oracle_daily_counts(connection)
            daily_results = compare_daily(daily, target_daily)
            report["table_reconciliation"] = table_results
            report["daily_reconciliation"] = daily_results
            report["all_table_counts_match"] = all(item["passed"] for item in table_results)
            report["all_daily_totals_match"] = all(item["passed"] for item in daily_results)
            report["status"] = (
                "passed"
                if report["all_table_counts_match"] and report["all_daily_totals_match"]
                else "failed_reconciliation"
            )
            report["completed_at"] = utc_now()
            path = write_report(report_dir, report)
            print(path)
            return 0 if report["status"] == "passed" else 1
    except Exception as error:
        report["status"] = "failed"
        report["error"] = f"{type(error).__name__}: {error}"
        report["completed_at"] = utc_now()
        path = write_report(report_dir, report)
        print(f"Migration failed; report: {path}", file=sys.stderr)
        raise
    finally:
        if source is not None:
            source.close()


if __name__ == "__main__":
    raise SystemExit(main())
