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
    import psycopg
    from psycopg import sql
except ImportError:
    psycopg = None
    sql = None

from postgres.B.file_store import (
    PersistentFileStore,
    atomic_write_json,
    hash_file,
    utc_now,
)
from postgres.B.schema_contract import (
    TABLES,
    convert_table_row,
    insert_sql,
    q,
    source_q,
    source_select,
    target_table,
    upsert_sql,
    validate_source_columns,
)


ROOT = Path(__file__).resolve().parents[2]
IDENTITY_COLUMNS = (
    ("station", "id"),
    ("metro_line", "id"),
    ("batch", "id"),
    ("release", "id"),
    ("app_user", "id"),
    ("network_log", "id"),
)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Migrate the 23-table MetroFlow SQLite snapshot to PostgreSQL."
    )
    parser.add_argument("--state-dir", type=Path, default=os.environ.get("METROFLOW_STATE"))
    parser.add_argument("--snapshot-dir", type=Path)
    parser.add_argument("--snapshot-file", type=Path)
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
    parser.add_argument("--reset-target", action="store_true")
    return parser.parse_args()


def postgres_connect_options() -> dict[str, Any]:
    dsn = os.environ.get("METROFLOW_PG_DSN")
    if dsn:
        return {"conninfo": dsn}

    missing = [
        name
        for name in ("PGHOST", "PGDATABASE", "PGUSER")
        if not os.environ.get(name)
    ]
    if missing:
        raise RuntimeError(
            "Missing PostgreSQL environment variables: " + ", ".join(missing)
        )

    options: dict[str, Any] = {
        "host": os.environ["PGHOST"],
        "port": int(os.environ.get("PGPORT", "5432")),
        "dbname": os.environ["PGDATABASE"],
        "user": os.environ["PGUSER"],
        "sslmode": os.environ.get("PGSSLMODE", "prefer"),
        "connect_timeout": 15,
        "keepalives": 1,
        "keepalives_idle": 30,
        "keepalives_interval": 10,
        "keepalives_count": 5,
        "application_name": "metroflow_b_migration",
    }
    if os.environ.get("PGPASSWORD"):
        options["password"] = os.environ["PGPASSWORD"]
    return options


def snapshot_database(
    source_database: Path, snapshot_dir: Path
) -> tuple[Path, str, int]:
    if not source_database.is_file():
        raise FileNotFoundError(source_database)
    snapshot_dir.mkdir(parents=True, exist_ok=True)
    required = source_database.stat().st_size
    free = shutil.disk_usage(snapshot_dir).free
    if free < required * 1.05:
        raise RuntimeError(
            f"Insufficient snapshot disk space: required={required}, available={free}"
        )
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    snapshot = snapshot_dir / f"metroflow-pre-postgres-{stamp}.sqlite3"
    if snapshot.exists():
        raise FileExistsError(snapshot)
    source = sqlite3.connect(
        f"{source_database.resolve().as_uri()}?mode=ro", uri=True
    )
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


def resolve_snapshot(
    args: argparse.Namespace, state_dir: Path, snapshot_dir: Path
) -> tuple[Path, str, int]:
    if args.snapshot_file:
        snapshot = args.snapshot_file.resolve()
        if not snapshot.is_file():
            raise FileNotFoundError(snapshot)
        return snapshot, hash_file(snapshot), snapshot.stat().st_size

    if args.resume:
        candidates = sorted(
            snapshot_dir.glob("metroflow-pre-postgres-*.sqlite3"),
            key=lambda path: path.stat().st_mtime,
            reverse=True,
        )
        if candidates:
            snapshot = candidates[0].resolve()
            return snapshot, hash_file(snapshot), snapshot.stat().st_size

    return snapshot_database(state_dir / "metroflow.sqlite3", snapshot_dir)


def source_counts(
    connection: sqlite3.Connection, include_sessions: bool
) -> dict[str, int]:
    counts = {}
    for spec in TABLES:
        if spec.source == "session" and not include_sessions:
            counts[spec.target] = 0
            continue
        counts[spec.target] = int(
            connection.execute(
                f"SELECT COUNT(*) FROM {source_q(spec.source)}"
            ).fetchone()[0]
        )
    return counts


def session_source_rows(connection: sqlite3.Connection) -> int:
    return int(
        connection.execute('SELECT COUNT(*) FROM "session"').fetchone()[0]
    )


def grouped_metrics(cursor) -> dict[str, list[dict[str, Any]]]:
    """Read the same business partitions on SQLite and PostgreSQL."""
    result = {}
    for spec in TABLES:
        if not spec.day_column:
            continue
        groups = [col for col in ("batch", "day", "period") if col in spec.target_column_names]
        if spec.target == "release_day":
            groups = ["release_id", "kind", "day", "batch"]
        metrics = [f"COALESCE({expr}, 0)" for _, expr in spec.day_metrics]
        dimensions = ", ".join(q(col) for col in groups)
        cursor.execute(
            f"SELECT {dimensions}, {', '.join(metrics)} FROM {target_table(spec)} "
            f"GROUP BY {dimensions} ORDER BY {dimensions}"
        )
        names = [col.lower() for col in groups] + [name for name, _ in spec.day_metrics]
        result[spec.target] = [dict(zip(names, normalize_values(row))) for row in cursor]

    for table, dimensions, values in (
        ("batch", "id, kind, demo, sha256, status", ""),
        ("release", "id, label, demo", ""),
        ("release_od_pair", "release_id", ", COUNT(*), SUM(TRIPS)"),
        ("release_peak_flow", "release_id, period", ", COUNT(*), SUM(TRIPS)"),
    ):
        names = dimensions.lower().split(", ")
        sql = f"SELECT {dimensions}{values} FROM {table}"
        if values:
            sql += f" GROUP BY {dimensions}"
            names.extend(("row_count", "trips"))
        cursor.execute(sql + f" ORDER BY {dimensions}")
        result[table] = [dict(zip(names, row)) for row in cursor]
    return result


def normalize_values(row):
    for value in row:
        if isinstance(value, datetime):
            yield value.date().isoformat()
        elif isinstance(value, date):
            yield value.isoformat()
        else:
            yield value


def od_pair_mismatches(cursor, groups, *, postgres=False):
    """Match detail totals to daily totals per station pair, bounded to one partition."""
    partitions = {(row["batch"], row["day"]) for table in ("od_flow", "od_daily")
                  for row in groups[table]}
    failures = []
    batch_param, day_param = ("%(batch)s", "%(day)s") if postgres else (":batch", ":day")
    query = f"""
        SELECT COUNT(*) FROM (
            SELECT origin, destination
            FROM (
                SELECT origin, destination, trips, 1 AS detail_flag, 0 AS daily_flag
                FROM od_flow WHERE batch={batch_param} AND day={day_param}
                UNION ALL
                SELECT origin, destination, -trips, 0, 1
                FROM od_daily WHERE batch={batch_param} AND day={day_param}
            ) contributions
            GROUP BY origin, destination
            HAVING SUM(trips) <> 0 OR MAX(detail_flag) = 0 OR SUM(daily_flag) <> 1
        ) mismatches
    """
    for batch, day in sorted(partitions):
        cursor.execute(query, {"batch": batch, "day": date.fromisoformat(day) if postgres else day})
        count = int(cursor.fetchone()[0])
        if count:
            failures.append({"batch": batch, "day": day, "mismatched_pairs": count})
    return failures


def daily_source_counts(connection: sqlite3.Connection) -> dict[str, list[dict[str, Any]]]:
    cursor = connection.cursor()
    try:
        return grouped_metrics(cursor)
    finally:
        cursor.close()


def default_reports(state_dir: Path, extra: list[Path]) -> list[Path]:
    candidates = [ROOT / "data" / "import_quality_report.json"]
    for directory in (state_dir, state_dir / "reports"):
        if directory.exists():
            candidates.extend(
                path
                for path in directory.rglob("*")
                if path.is_file()
                and any(
                    token in path.name.lower()
                    for token in ("report", "quality", "cleaning", "verification")
                )
            )
    for directory in (state_dir / "cleaning", state_dir / "reports"):
        if directory.is_dir():
            candidates.extend(path for path in directory.rglob("*") if path.is_file())
    for path in extra:
        if not path.is_file():
            raise FileNotFoundError(path)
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
    source_files = (
        sorted(path for path in source_dir.rglob("*") if path.is_file())
        if source_dir.exists()
        else []
    )
    inventory = [(path, "source") for path in source_files] + [
        (path, "report") for path in reports
    ]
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
    persisted_hashes = {entry["sha256"] for entry in records if entry["category"] == "source"
                        and entry["logical_name"] == entry["sha256"]}
    for missing in sorted(batch_map.keys() - persisted_hashes):
        verification["errors"].append({
            "type": "missing_batch_source", "sha256": missing, "batch_ids": batch_map[missing],
        })
    if verification["errors"]:
        verification["status"] = "error"
    return {
        "root": str(persistent_root.resolve()),
        "manifest": str(store.manifest_path),
        "required_bytes": required,
        "free_bytes_before": free,
        "files": records,
        "verification": verification,
    }


def target_counts(connection) -> dict[str, int]:
    result = {}
    with connection.cursor() as cursor:
        for spec in TABLES:
            cursor.execute(f"SELECT COUNT(*) FROM {target_table(spec)}")
            result[spec.target] = int(cursor.fetchone()[0])
    return result


def target_identity(connection) -> dict[str, Any]:
    with connection.cursor() as cursor:
        cursor.execute(
            """
            SELECT current_database(),
                   current_user,
                   current_schema(),
                   current_setting('server_version')
            """
        )
        database, user, schema, version = cursor.fetchone()
    return {
        "database": database,
        "user": user,
        "schema": schema,
        "server_version": version,
    }


def migrate_table(
    source_db: sqlite3.Connection,
    target_connection,
    spec,
    batch_size: int,
    resume: bool,
    progress: dict[str, Any],
    checkpoint_callback,
) -> dict[str, Any]:
    source_count = int(
        source_db.execute(
            f"SELECT COUNT(*) FROM {source_q(spec.source)}"
        ).fetchone()[0]
    )
    statement = upsert_sql(spec) if resume else insert_sql(spec)
    processed = (
        int(progress.get("processed_rows", 0)) if resume else 0
    )
    after_key = (
        tuple(progress["last_key"])
        if resume and progress.get("last_key")
        else None
    )
    reader = source_db.execute(
        source_select(spec, after_key), after_key or ()
    )
    with target_connection.cursor() as cursor:
        while True:
            rows = reader.fetchmany(batch_size)
            if not rows:
                break
            converted = [
                convert_table_row(
                    spec, dict(zip(spec.source_column_names, row))
                )
                for row in rows
            ]
            cursor.executemany(statement, converted)
            target_connection.commit()
            processed += len(converted)
            last_row = rows[-1]
            last_record = dict(
                zip(spec.source_column_names, last_row)
            )
            progress.update(
                {
                    "processed_rows": processed,
                    "last_key": [
                        last_record[name] for name in spec.keys
                    ],
                    "committed_at": utc_now(),
                }
            )
            checkpoint_callback()
            print(f"{spec.target}: {processed}/{source_count}", file=sys.stderr)
        cursor.execute(f"SELECT COUNT(*) FROM {target_table(spec)}")
        target_count = int(cursor.fetchone()[0])
    return {
        "table": spec.target,
        "source_rows": source_count,
        "migrated_rows": processed,
        "target_rows": target_count,
        "passed": processed == source_count == target_count,
    }


def target_daily_counts(connection) -> dict[str, list[dict[str, Any]]]:
    with connection.cursor() as cursor:
        return grouped_metrics(cursor)


def sync_sequences(connection) -> None:
    with connection.cursor() as cursor:
        for table_name, column_name in IDENTITY_COLUMNS:
            statement = sql.SQL(
                """
                SELECT setval(
                    pg_get_serial_sequence(%s, %s),
                    COALESCE((SELECT max(id) FROM {}), 1),
                    EXISTS(SELECT 1 FROM {})
                )
                """
            ).format(
                sql.Identifier(table_name),
                sql.Identifier(table_name),
            )
            cursor.execute(statement, (table_name, column_name))
    connection.commit()


def compare_daily(source: dict, target: dict) -> list[dict[str, Any]]:
    results = []
    metric_names = {"row_count", "entries", "exits", "trips", "rows"}
    for table in sorted(source.keys() | target.keys()):
        def index_rows(rows):
            return {tuple((k, v) for k, v in row.items() if k not in metric_names): row
                    for row in rows}
        left = index_rows(source.get(table, []))
        right = index_rows(target.get(table, []))
        for key in sorted(left.keys() | right.keys()):
            results.append({
                "table": table, **dict(key),
                "source": left.get(key), "target": right.get(key),
                "passed": left.get(key) == right.get(key),
            })
    return results


def write_report(report_dir: Path, report: dict[str, Any]) -> Path:
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    path = report_dir / f"migration-{stamp}.json"
    atomic_write_json(path, report)
    return path


def write_checkpoint(report_dir: Path, report: dict[str, Any]) -> Path:
    path = report_dir / "migration-checkpoint.json"
    atomic_write_json(path, report)
    return path


def load_checkpoint(report_dir: Path) -> dict[str, Any]:
    path = report_dir / "migration-checkpoint.json"
    if not path.is_file():
        return {}
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    return value if isinstance(value, dict) else {}


def main() -> int:
    args = parse_args()
    if not args.state_dir:
        raise SystemExit("--state-dir or METROFLOW_STATE is required")
    state_dir = args.state_dir.resolve()
    snapshot_dir = (args.snapshot_dir or state_dir.parent / "backups").resolve()
    report_dir = (
        args.report_dir or state_dir.parent / "exports" / "migration"
    ).resolve()
    if args.batch_size < 1:
        raise SystemExit("--batch-size must be positive")

    previous = (
        load_checkpoint(report_dir)
        if args.resume and not args.reset_target
        else {}
    )
    completed_tables = list(previous.get("completed_tables", []))
    report: dict[str, Any] = {
        "status": "running",
        "started_at": utc_now(),
        "source_state": str(state_dir),
        "postgres_target_tables": [spec.target for spec in TABLES],
        "session_policy": (
            "included" if args.include_sessions else "skipped_active_sessions"
        ),
        "completed_tables": completed_tables,
        "resumed_from_checkpoint": bool(previous),
        "table_progress": previous.get("table_progress", {}),
    }
    source = None
    try:
        snapshot, snapshot_hash, snapshot_size = resolve_snapshot(
            args, state_dir, snapshot_dir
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
        cursor = source.cursor()
        try:
            report["source_od_pair_mismatches"] = od_pair_mismatches(cursor, daily)
        finally:
            cursor.close()
        report["source_counts"] = counts
        report["source_daily_counts"] = daily

        if args.dry_run or (report["source_od_pair_mismatches"] and not args.files_only):
            report["status"] = (
                "failed_reconciliation" if report["source_od_pair_mismatches"]
                else "source_snapshot_validated"
            )
            report["completed_at"] = utc_now()
            path = write_report(report_dir, report)
            print(path)
            return int(bool(report["source_od_pair_mismatches"]))

        if not args.skip_files or args.files_only:
            if not args.persistent_root:
                raise RuntimeError(
                    "--persistent-root or METROFLOW_PERSIST_ROOT is required"
                )
            reports = default_reports(state_dir, args.report_source)
            report["file_persistence"] = persist_files(
                state_dir,
                args.persistent_root.resolve(),
                reports,
                batch_ids_by_sha(source),
            )
            file_status = report["file_persistence"]["verification"]["status"]
            if args.files_only or file_status != "ok":
                report["status"] = (
                    "files_persisted"
                    if file_status == "ok"
                    else "file_verification_failed"
                )
                report["completed_at"] = utc_now()
                path = write_report(report_dir, report)
                print(path)
                return 0 if file_status == "ok" else 1

        if psycopg is None:
            raise RuntimeError("psycopg is not installed")

        with psycopg.connect(**postgres_connect_options()) as connection:
            report["postgres_environment"] = target_identity(connection)
            if args.reset_target:
                with connection.cursor() as cursor:
                    cursor.execute(
                        sql.SQL("TRUNCATE TABLE {} RESTART IDENTITY CASCADE").format(
                            sql.SQL(", ").join(
                                sql.Identifier(spec.target) for spec in TABLES
                            )
                        )
                    )
                connection.commit()
                report["target_reset"] = True
            write_checkpoint(report_dir, report)
            existing = target_counts(connection)
            nonempty = {
                name: count for name, count in existing.items() if count
            }
            if nonempty and not args.resume:
                raise RuntimeError(
                    "Target tables are not empty; use --resume to merge "
                    "idempotently: "
                    + json.dumps(nonempty)
                )

            table_results = []
            for spec in TABLES:
                if spec.source == "session" and not args.include_sessions:
                    result = {
                        "table": spec.target,
                        "source_rows": counts[spec.target],
                        "migrated_rows": 0,
                        "target_rows": int(existing[spec.target]),
                        "passed": int(existing[spec.target]) == 0,
                        "policy": "skipped_active_sessions",
                    }
                elif (
                    args.resume
                    and spec.target in completed_tables
                    and int(existing[spec.target]) == counts[spec.target]
                ):
                    result = {
                        "table": spec.target,
                        "source_rows": counts[spec.target],
                        "migrated_rows": 0,
                        "target_rows": int(existing[spec.target]),
                        "passed": True,
                        "policy": "resume_completed_table",
                    }
                else:
                    progress = report["table_progress"].setdefault(
                        spec.target, {}
                    )
                    result = migrate_table(
                        source,
                        connection,
                        spec,
                        args.batch_size,
                        args.resume,
                        progress,
                        lambda: write_checkpoint(report_dir, report),
                    )
                table_results.append(result)
                if spec.target not in report["completed_tables"]:
                    report["completed_tables"].append(spec.target)
                report["table_reconciliation"] = table_results
                write_checkpoint(report_dir, report)

            if not args.no_sequence_sync:
                sync_sequences(connection)
            target_daily = target_daily_counts(connection)
            with connection.cursor() as cursor:
                report["target_od_pair_mismatches"] = od_pair_mismatches(cursor, target_daily, postgres=True)
            daily_results = compare_daily(daily, target_daily)
            report["table_reconciliation"] = table_results
            report["daily_reconciliation"] = daily_results
            report["all_table_counts_match"] = all(
                item["passed"] for item in table_results
            )
            report["all_daily_totals_match"] = all(
                item["passed"] for item in daily_results
            )
            report["all_od_pairs_match"] = not (
                report["source_od_pair_mismatches"] or report["target_od_pair_mismatches"]
            )
            report["sequences_synced"] = not args.no_sequence_sync
            if not all((report["all_table_counts_match"], report["all_daily_totals_match"],
                        report["all_od_pairs_match"])):
                report["status"] = "failed_reconciliation"
            elif args.skip_files or args.no_sequence_sync:
                report["status"] = "partial_validation"
            else:
                report["status"] = "passed"
            report["completed_at"] = utc_now()
            path = write_report(report_dir, report)
            write_checkpoint(report_dir, report)
            print(path)
            return int(report["status"] == "failed_reconciliation")
    except Exception as error:
        report["status"] = "failed"
        report["error"] = f"{type(error).__name__}: {error}"
        report["completed_at"] = utc_now()
        path = write_report(report_dir, report)
        write_checkpoint(report_dir, report)
        print(f"Migration failed; report: {path}", file=sys.stderr)
        raise
    finally:
        if source is not None:
            source.close()


if __name__ == "__main__":
    raise SystemExit(main())
