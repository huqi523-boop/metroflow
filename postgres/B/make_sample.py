from __future__ import annotations

import argparse
import json
import sqlite3
from pathlib import Path

from postgres.B.file_store import hash_file, utc_now


ROOT = Path(__file__).resolve().parents[2]
SCHEMA = ROOT / "schema.sql"


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Create a date-window, 23-table closed MetroFlow SQLite sample."
    )
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    selection = parser.add_mutually_exclusive_group(required=True)
    selection.add_argument("--day")
    selection.add_argument("--days", type=int)
    parser.add_argument("--end-day")
    parser.add_argument("--force", action="store_true")
    return parser.parse_args()


def table_names(connection: sqlite3.Connection, schema: str = "main") -> set[str]:
    return {
        row[0]
        for row in connection.execute(
            f"SELECT name FROM {schema}.sqlite_master "
            "WHERE type = 'table' AND name NOT LIKE 'sqlite_%'"
        )
    }


def select_days(
    available_days: list[str],
    *,
    day: str | None,
    days: int | None,
    end_day: str | None,
) -> list[str]:
    if day:
        if end_day:
            raise ValueError("--end-day cannot be combined with --day")
        if day not in available_days:
            raise ValueError(f"No batch_day rows exist for {day}")
        return [day]
    if days is None or days < 1:
        raise ValueError("--days must be positive")
    candidates = available_days
    if end_day:
        candidates = [value for value in candidates if value <= end_day]
    if end_day and (not candidates or candidates[-1] != end_day):
        raise ValueError(f"No batch_day rows exist for {end_day}")
    if len(candidates) < days:
        raise ValueError(
            f"Requested {days} days, but only {len(candidates)} are available"
        )
    return candidates[-days:]


def main() -> int:
    args = parse_args()
    source_path = args.source.resolve()
    output_path = args.output.resolve()
    if not source_path.is_file():
        raise SystemExit(f"Source database not found: {source_path}")
    summary_path = output_path.with_suffix(".json")
    for left, right in ((source_path, output_path), (source_path, summary_path), (output_path, summary_path)):
        if left == right or (left.exists() and right.exists() and left.samefile(right)):
            raise SystemExit("Source database, sample database and JSON summary must be distinct files.")
    if output_path.exists() and not args.force:
        raise SystemExit(
            f"Output already exists: {output_path}. Use --force to replace it."
        )

    output_path.parent.mkdir(parents=True, exist_ok=True)
    if output_path.exists():
        output_path.unlink()

    output = sqlite3.connect(output_path, uri=True)
    source_uri = f"{source_path.as_uri()}?mode=ro"
    try:
        output.executescript(SCHEMA.read_text(encoding="utf-8"))
        output.execute("ATTACH DATABASE ? AS source", (source_uri,))
        expected = table_names(output)
        source_tables = table_names(output, "source")
        if expected != source_tables:
            raise RuntimeError(
                "Source and target table sets differ: "
                f"expected={sorted(expected)} source={sorted(source_tables)}"
            )

        available_days = [
            row[0]
            for row in output.execute(
                "SELECT DISTINCT day FROM source.batch_day ORDER BY day"
            )
        ]
        selected_days = select_days(
            available_days,
            day=args.day,
            days=args.days,
            end_day=args.end_day,
        )
        day_batches = [
            row[0]
            for row in output.execute(
                "SELECT DISTINCT batch FROM source.batch_day "
                f"WHERE day IN ({','.join('?' for _ in selected_days)}) "
                "ORDER BY batch",
                selected_days,
            )
        ]
        if not day_batches:
            raise RuntimeError("No batches exist for the selected dates")
        placeholders = ",".join("?" for _ in day_batches)
        day_placeholders = ",".join("?" for _ in selected_days)

        output.execute("PRAGMA foreign_keys = ON")
        output.execute("BEGIN")

        for table in (
            "station",
            "metro_line",
            "station_line",
            "edge",
            "alias",
            "calendar",
        ):
            output.execute(f"INSERT INTO {table} SELECT * FROM source.{table}")

        output.execute(
            f"INSERT INTO batch SELECT * FROM source.batch "
            f"WHERE id IN ({placeholders})",
            day_batches,
        )
        output.execute(
            "INSERT INTO batch_day SELECT * FROM source.batch_day "
            f"WHERE day IN ({day_placeholders})",
            selected_days,
        )
        output.execute(
            f"INSERT INTO import_scope SELECT * FROM source.import_scope "
            f"WHERE batch IN ({placeholders})",
            day_batches,
        )
        output.execute(
            f"INSERT INTO import_audit SELECT * FROM source.import_audit "
            f"WHERE batch IN ({placeholders})",
            day_batches,
        )

        output.execute(
            "INSERT INTO station_flow SELECT * FROM source.station_flow "
            f"WHERE day IN ({day_placeholders})",
            selected_days,
        )
        output.execute(
            "INSERT INTO station_daily SELECT * FROM source.station_daily "
            f"WHERE day IN ({day_placeholders})",
            selected_days,
        )
        output.execute(
            "INSERT INTO od_flow SELECT * FROM source.od_flow "
            f"WHERE day IN ({day_placeholders})",
            selected_days,
        )
        output.execute(
            "INSERT INTO od_daily SELECT * FROM source.od_daily "
            f"WHERE day IN ({day_placeholders})",
            selected_days,
        )
        output.execute(
            "INSERT INTO peak_daily SELECT * FROM source.peak_daily "
            f"WHERE day IN ({day_placeholders})",
            selected_days,
        )

        output.execute("INSERT INTO release SELECT * FROM source.release")
        output.execute(
            "INSERT INTO release_day SELECT * FROM source.release_day "
            f"WHERE day IN ({day_placeholders})",
            selected_days,
        )
        output.execute(
            """INSERT INTO release_od_pair
               SELECT r.release_id, f.origin, f.destination, SUM(f.trips)
               FROM release_day r JOIN od_daily f ON f.batch=r.batch AND f.day=r.day
               WHERE r.kind='od'
               GROUP BY r.release_id, f.origin, f.destination HAVING SUM(f.trips)>0"""
        )
        output.execute(
            """INSERT INTO release_peak_flow
               SELECT r.release_id, f.period, f.origin, f.destination, SUM(f.trips)
               FROM release_day r JOIN peak_daily f ON f.batch=r.batch AND f.day=r.day
               WHERE r.kind='od'
               GROUP BY r.release_id, f.period, f.origin, f.destination HAVING SUM(f.trips)>0"""
        )

        for table in (
            "settings",
            "app_user",
            "network_log",
        ):
            output.execute(f"INSERT INTO {table} SELECT * FROM source.{table}")

        output.commit()
        foreign_key_errors = output.execute("PRAGMA foreign_key_check").fetchall()
        if foreign_key_errors:
            raise RuntimeError(f"Foreign key errors: {foreign_key_errors[:10]}")
        quick_check = output.execute("PRAGMA quick_check").fetchone()[0]
        if quick_check != "ok":
            raise RuntimeError(f"quick_check failed: {quick_check}")

        counts = {
            table: output.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
            for table in sorted(expected)
        }
        output.execute("DETACH DATABASE source")
    finally:
        output.close()

    summary = {
        "created_at": utc_now(),
        "source": str(source_path),
        "output": str(output_path),
        "start_day": selected_days[0],
        "end_day": selected_days[-1],
        "day_count": len(selected_days),
        "size": output_path.stat().st_size,
        "sha256": hash_file(output_path),
        "quick_check": "ok",
        "foreign_key_check": "ok",
        "counts": counts,
    }
    summary_path.write_text(
        json.dumps(summary, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    print(summary_path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
