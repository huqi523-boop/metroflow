from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, timezone
from typing import Any, Callable


@dataclass(frozen=True)
class ColumnSpec:
    source: str
    target: str
    kind: str


@dataclass(frozen=True)
class TableSpec:
    source: str
    target: str
    columns: tuple[ColumnSpec, ...]
    keys: tuple[str, ...]
    day_column: str | None = None
    day_metrics: tuple[tuple[str, str], ...] = ()

    @property
    def target_column_names(self) -> tuple[str, ...]:
        return tuple(column.target for column in self.columns)

    @property
    def source_column_names(self) -> tuple[str, ...]:
        return tuple(column.source for column in self.columns)


RESERVED_TARGETS = {"rows", "start", "end", "key", "value", "session"}


def q(identifier: str) -> str:
    if identifier.lower() in RESERVED_TARGETS:
        return f'"{identifier.lower()}"'
    return identifier.lower()


def source_q(identifier: str) -> str:
    return '"' + identifier.replace('"', '""') + '"'


def parse_date(value: Any) -> date | None:
    if value in (None, ""):
        return None
    if isinstance(value, date) and not isinstance(value, datetime):
        return value
    text = str(value).strip()
    if len(text) == 8 and text.isdigit():
        return datetime.strptime(text, "%Y%m%d").date()
    return date.fromisoformat(text[:10])


def parse_timestamp(value: Any) -> datetime | None:
    if value in (None, ""):
        return None
    if isinstance(value, datetime):
        parsed = value
    else:
        parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


CONVERTERS: dict[str, Callable[[Any], Any]] = {
    "date": parse_date,
    "timestamp": parse_timestamp,
    "text": lambda value: None if value is None else str(value),
    "int": int,
    "nullable_int": lambda value: None if value is None else int(value),
    "float": lambda value: float(value),
}


def convert_table_row(spec: TableSpec, row: dict[str, Any]) -> list[Any]:
    return [CONVERTERS[column.kind](row[column.source]) for column in spec.columns]


TABLES: tuple[TableSpec, ...] = (
    TableSpec(
        "station",
        "station",
        (
            ColumnSpec("id", "id", "int"),
            ColumnSpec("name", "name", "text"),
            ColumnSpec("lon", "lon", "float"),
            ColumnSpec("lat", "lat", "float"),
        ),
        ("id",),
    ),
    TableSpec(
        "metro_line",
        "metro_line",
        (
            ColumnSpec("id", "id", "int"),
            ColumnSpec("name", "name", "text"),
            ColumnSpec("color", "color", "text"),
        ),
        ("id",),
    ),
    TableSpec(
        "edge",
        "edge",
        (
            ColumnSpec("a", "a", "int"),
            ColumnSpec("b", "b", "int"),
        ),
        ("a", "b"),
    ),
    TableSpec(
        "station_line",
        "station_line",
        (
            ColumnSpec("station_id", "station_id", "int"),
            ColumnSpec("line_id", "line_id", "int"),
            ColumnSpec("station_order", "station_order", "int"),
        ),
        ("station_id", "line_id"),
    ),
    TableSpec(
        "alias",
        "alias",
        (
            ColumnSpec("code", "code", "text"),
            ColumnSpec("station_id", "station_id", "int"),
        ),
        ("code",),
    ),
    TableSpec(
        "calendar",
        "calendar",
        (
            ColumnSpec("day", "day", "date"),
            ColumnSpec("workday", "workday", "int"),
        ),
        ("day",),
        "day",
        (("row_count", "COUNT(*)"),),
    ),
    TableSpec(
        "batch",
        "batch",
        (
            ColumnSpec("id", "id", "int"),
            ColumnSpec("kind", "kind", "text"),
            ColumnSpec("filename", "filename", "text"),
            ColumnSpec("source", "source", "text"),
            ColumnSpec("sha256", "sha256", "text"),
            ColumnSpec("demo", "demo", "int"),
            ColumnSpec("status", "status", "text"),
            ColumnSpec("rows", "rows", "int"),
            ColumnSpec("errors", "errors", "int"),
            ColumnSpec("issues", "issues", "text"),
            ColumnSpec("created", "created", "timestamp"),
        ),
        ("id",),
    ),
    TableSpec(
        "batch_day",
        "batch_day",
        (
            ColumnSpec("batch", "batch", "int"),
            ColumnSpec("day", "day", "date"),
            ColumnSpec("rows", "rows", "int"),
        ),
        ("batch", "day"),
        "day",
        (("row_count", "COUNT(*)"), ("rows", 'SUM("rows")')),
    ),
    TableSpec(
        "import_scope",
        "import_scope",
        (
            ColumnSpec("batch", "batch", "int"),
            ColumnSpec("start", "start", "date"),
            ColumnSpec("end", "end", "date"),
        ),
        ("batch",),
    ),
    TableSpec(
        "import_audit",
        "import_audit",
        (
            ColumnSpec("batch", "batch", "int"),
            ColumnSpec("source_rows", "source_rows", "int"),
            ColumnSpec("stored_rows", "stored_rows", "int"),
            ColumnSpec("source_total", "source_total", "int"),
            ColumnSpec("stored_total", "stored_total", "int"),
        ),
        ("batch",),
    ),
    TableSpec(
        "station_flow",
        "station_flow",
        (
            ColumnSpec("batch", "batch", "int"),
            ColumnSpec("day", "day", "date"),
            ColumnSpec("minute", "minute", "int"),
            ColumnSpec("station_id", "station_id", "int"),
            ColumnSpec("entries", "entries", "int"),
            ColumnSpec("exits", "exits", "int"),
        ),
        ("batch", "day", "minute", "station_id"),
        "day",
        (
            ("row_count", "COUNT(*)"),
            ("entries", "SUM(entries)"),
            ("exits", "SUM(exits)"),
        ),
    ),
    TableSpec(
        "station_daily",
        "station_daily",
        (
            ColumnSpec("batch", "batch", "int"),
            ColumnSpec("day", "day", "date"),
            ColumnSpec("station_id", "station_id", "int"),
            ColumnSpec("entries", "entries", "int"),
            ColumnSpec("exits", "exits", "int"),
        ),
        ("batch", "day", "station_id"),
        "day",
        (
            ("row_count", "COUNT(*)"),
            ("entries", "SUM(entries)"),
            ("exits", "SUM(exits)"),
        ),
    ),
    TableSpec(
        "od_flow",
        "od_flow",
        (
            ColumnSpec("batch", "batch", "int"),
            ColumnSpec("day", "day", "date"),
            ColumnSpec("minute", "minute", "int"),
            ColumnSpec("origin", "origin", "int"),
            ColumnSpec("destination", "destination", "int"),
            ColumnSpec("trips", "trips", "int"),
        ),
        ("batch", "day", "minute", "origin", "destination"),
        "day",
        (("row_count", "COUNT(*)"), ("trips", "SUM(trips)")),
    ),
    TableSpec(
        "od_daily",
        "od_daily",
        (
            ColumnSpec("batch", "batch", "int"),
            ColumnSpec("day", "day", "date"),
            ColumnSpec("origin", "origin", "int"),
            ColumnSpec("destination", "destination", "int"),
            ColumnSpec("trips", "trips", "int"),
        ),
        ("batch", "day", "origin", "destination"),
        "day",
        (("row_count", "COUNT(*)"), ("trips", "SUM(trips)")),
    ),
    TableSpec(
        "peak_daily",
        "peak_daily",
        (
            ColumnSpec("batch", "batch", "int"),
            ColumnSpec("day", "day", "date"),
            ColumnSpec("period", "period", "text"),
            ColumnSpec("origin", "origin", "int"),
            ColumnSpec("destination", "destination", "int"),
            ColumnSpec("trips", "trips", "int"),
        ),
        ("batch", "day", "period", "origin", "destination"),
        "day",
        (("row_count", "COUNT(*)"), ("trips", "SUM(trips)")),
    ),
    TableSpec(
        "release",
        "release",
        (
            ColumnSpec("id", "id", "int"),
            ColumnSpec("label", "label", "text"),
            ColumnSpec("demo", "demo", "int"),
            ColumnSpec("created", "created", "timestamp"),
        ),
        ("id",),
    ),
    TableSpec(
        "release_day",
        "release_day",
        (
            ColumnSpec("release_id", "release_id", "int"),
            ColumnSpec("kind", "kind", "text"),
            ColumnSpec("day", "day", "date"),
            ColumnSpec("batch", "batch", "int"),
        ),
        ("release_id", "kind", "day"),
        "day",
        (("row_count", "COUNT(*)"),),
    ),
    TableSpec(
        "release_od_pair",
        "release_od_pair",
        (
            ColumnSpec("release_id", "release_id", "int"),
            ColumnSpec("origin", "origin", "int"),
            ColumnSpec("destination", "destination", "int"),
            ColumnSpec("trips", "trips", "int"),
        ),
        ("release_id", "origin", "destination"),
    ),
    TableSpec(
        "release_peak_flow",
        "release_peak_flow",
        (
            ColumnSpec("release_id", "release_id", "int"),
            ColumnSpec("period", "period", "text"),
            ColumnSpec("origin", "origin", "int"),
            ColumnSpec("destination", "destination", "int"),
            ColumnSpec("trips", "trips", "int"),
        ),
        ("release_id", "period", "origin", "destination"),
    ),
    TableSpec(
        "settings",
        "settings",
        (
            ColumnSpec("key", "key", "text"),
            ColumnSpec("value", "value", "text"),
        ),
        ("key",),
    ),
    TableSpec(
        "app_user",
        "app_user",
        (
            ColumnSpec("id", "id", "int"),
            ColumnSpec("username", "username", "text"),
            ColumnSpec("password", "password", "text"),
            ColumnSpec("role", "role", "text"),
            ColumnSpec("active", "active", "int"),
            ColumnSpec("created", "created", "timestamp"),
        ),
        ("id",),
    ),
    TableSpec(
        "session",
        "session",
        (
            ColumnSpec("token", "token", "text"),
            ColumnSpec("user_id", "user_id", "nullable_int"),
            ColumnSpec("expires", "expires", "int"),
        ),
        ("token",),
    ),
    TableSpec(
        "network_log",
        "network_log",
        (
            ColumnSpec("id", "id", "int"),
            ColumnSpec("detail", "detail", "text"),
            ColumnSpec("created", "created", "timestamp"),
        ),
        ("id",),
    ),
)


def target_table(spec: TableSpec) -> str:
    return q(spec.target)


def source_select(
    spec: TableSpec, after_key: tuple[Any, ...] | None = None
) -> str:
    columns = ", ".join(source_q(name) for name in spec.source_column_names)
    key_columns = ", ".join(source_q(name) for name in spec.keys)
    where = ""
    if after_key is not None:
        placeholders = ", ".join("?" for _ in after_key)
        where = f" WHERE ({key_columns}) > ({placeholders})"
    return (
        f"SELECT {columns} FROM {source_q(spec.source)}"
        f"{where} ORDER BY {key_columns}"
    )


def insert_sql(spec: TableSpec) -> str:
    columns = ", ".join(q(name) for name in spec.target_column_names)
    binds = ", ".join("%s" for _ in spec.columns)
    return f"INSERT INTO {target_table(spec)} ({columns}) VALUES ({binds})"


def upsert_sql(spec: TableSpec) -> str:
    columns = ", ".join(q(name) for name in spec.target_column_names)
    binds = ", ".join("%s" for _ in spec.columns)
    keys = ", ".join(q(name) for name in spec.keys)
    updatable = [
        column.target
        for column in spec.columns
        if column.target not in spec.keys
    ]
    if updatable:
        assignments = ", ".join(
            f"{q(name)} = EXCLUDED.{q(name)}" for name in updatable
        )
        action = f"DO UPDATE SET {assignments}"
    else:
        action = "DO NOTHING"
    return (
        f"INSERT INTO {target_table(spec)} ({columns}) VALUES ({binds}) "
        f"ON CONFLICT ({keys}) {action}"
    )


def validate_source_columns(sqlite_connection) -> None:
    """Refuse to migrate a partial or newer schema until every field is accounted for."""
    expected_tables = {spec.source for spec in TABLES}
    existing_tables = {
        row[0].lower()
        for row in sqlite_connection.execute(
            "SELECT name FROM main.sqlite_schema WHERE type = 'table' AND name NOT GLOB 'sqlite_*'"
        )
    }
    errors = []
    missing = expected_tables - existing_tables
    if missing:
        errors.append("missing tables: " + ", ".join(sorted(missing)))
    extra = existing_tables - expected_tables
    if extra:
        errors.append("unmapped tables: " + ", ".join(sorted(extra)))
    for spec in TABLES:
        if spec.source not in existing_tables:
            continue
        existing = {
            row[1].lower() for row in sqlite_connection.execute(
                f'PRAGMA main.table_xinfo({source_q(spec.source)})'
            )
        }
        required = set(spec.source_column_names)
        if required - existing:
            errors.append(f"{spec.source} missing columns: " + ", ".join(sorted(required - existing)))
        if existing - required:
            errors.append(f"{spec.source} unmapped columns: " + ", ".join(sorted(existing - required)))
    if errors:
        details = "; ".join(errors)
        raise RuntimeError(f"SQLite snapshot differs from the {len(TABLES)}-table migration contract: {details}")
