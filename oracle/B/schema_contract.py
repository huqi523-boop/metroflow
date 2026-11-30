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
    def target_column_names(self):
        return tuple(column.target for column in self.columns)

    @property
    def source_column_names(self):
        return tuple(column.source for column in self.columns)


def q(identifier: str) -> str:
    reserved = {"SESSION", "ROWS", "START", "END", "KEY", "VALUE"}
    upper = identifier.upper()
    return f'"{upper}"' if upper in reserved else upper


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
    return parsed


CONVERTERS: dict[str, Callable[[Any], Any]] = {
    "date": parse_date,
    "timestamp": parse_timestamp,
    "text": lambda value: None if value is None else str(value),
    "clob": lambda value: None if value is None else str(value),
    "int": lambda value: int(value),
    "float": lambda value: float(value),
}


def convert_table_row(spec: TableSpec, row: dict[str, Any]) -> list[Any]:
    return [CONVERTERS[column.kind](row[column.source]) for column in spec.columns]


TABLES: tuple[TableSpec, ...] = (
    TableSpec(
        "station",
        "STATION",
        (
            ColumnSpec("id", "ID", "int"),
            ColumnSpec("name", "NAME", "text"),
            ColumnSpec("lon", "LON", "float"),
            ColumnSpec("lat", "LAT", "float"),
        ),
        ("ID",),
    ),
    TableSpec(
        "calendar",
        "CALENDAR",
        (
            ColumnSpec("day", "DAY", "date"),
            ColumnSpec("workday", "WORKDAY", "int"),
        ),
        ("DAY",),
        "DAY",
        (("row_count", "COUNT(*)"),),
    ),
    TableSpec(
        "batch",
        "BATCH",
        (
            ColumnSpec("id", "ID", "int"),
            ColumnSpec("kind", "KIND", "text"),
            ColumnSpec("filename", "FILENAME", "text"),
            ColumnSpec("source", "SOURCE", "text"),
            ColumnSpec("sha256", "SHA256", "text"),
            ColumnSpec("demo", "DEMO", "int"),
            ColumnSpec("status", "STATUS", "text"),
            ColumnSpec("rows", "ROWS", "int"),
            ColumnSpec("errors", "ERRORS", "int"),
            ColumnSpec("issues", "ISSUES", "clob"),
            ColumnSpec("created", "CREATED", "timestamp"),
        ),
        ("ID",),
    ),
    TableSpec(
        "release",
        "RELEASE",
        (
            ColumnSpec("id", "ID", "int"),
            ColumnSpec("label", "LABEL", "text"),
            ColumnSpec("demo", "DEMO", "int"),
            ColumnSpec("created", "CREATED", "timestamp"),
        ),
        ("ID",),
    ),
    TableSpec(
        "edge",
        "EDGE",
        (
            ColumnSpec("a", "A", "int"),
            ColumnSpec("b", "B", "int"),
        ),
        ("A", "B"),
    ),
    TableSpec(
        "alias",
        "ALIAS",
        (
            ColumnSpec("code", "CODE", "text"),
            ColumnSpec("station_id", "STATION_ID", "int"),
        ),
        ("CODE",),
    ),
    TableSpec(
        "batch_day",
        "BATCH_DAY",
        (
            ColumnSpec("batch", "BATCH", "int"),
            ColumnSpec("day", "DAY", "date"),
            ColumnSpec("rows", "ROWS", "int"),
        ),
        ("BATCH", "DAY"),
        "DAY",
        (("row_count", "COUNT(*)"), ("total", "SUM(\"ROWS\")")),
    ),
    TableSpec(
        "import_scope",
        "IMPORT_SCOPE",
        (
            ColumnSpec("batch", "BATCH", "int"),
            ColumnSpec("start", "START", "date"),
            ColumnSpec("end", "END", "date"),
        ),
        ("BATCH",),
    ),
    TableSpec(
        "import_audit",
        "IMPORT_AUDIT",
        (
            ColumnSpec("batch", "BATCH", "int"),
            ColumnSpec("source_rows", "SOURCE_ROWS", "int"),
            ColumnSpec("stored_rows", "STORED_ROWS", "int"),
            ColumnSpec("source_total", "SOURCE_TOTAL", "int"),
            ColumnSpec("stored_total", "STORED_TOTAL", "int"),
        ),
        ("BATCH",),
    ),
    TableSpec(
        "station_flow",
        "STATION_FLOW",
        (
            ColumnSpec("batch", "BATCH", "int"),
            ColumnSpec("day", "DAY", "date"),
            ColumnSpec("minute", "MINUTE", "int"),
            ColumnSpec("station_id", "STATION_ID", "int"),
            ColumnSpec("entries", "ENTRIES", "int"),
            ColumnSpec("exits", "EXITS", "int"),
        ),
        ("BATCH", "DAY", "MINUTE", "STATION_ID"),
        "DAY",
        (
            ("row_count", "COUNT(*)"),
            ("entries", "SUM(ENTRIES)"),
            ("exits", "SUM(EXITS)"),
        ),
    ),
    TableSpec(
        "od_flow",
        "OD_FLOW",
        (
            ColumnSpec("batch", "BATCH", "int"),
            ColumnSpec("day", "DAY", "date"),
            ColumnSpec("minute", "MINUTE", "int"),
            ColumnSpec("origin", "ORIGIN", "int"),
            ColumnSpec("destination", "DESTINATION", "int"),
            ColumnSpec("trips", "TRIPS", "int"),
        ),
        ("BATCH", "DAY", "MINUTE", "ORIGIN", "DESTINATION"),
        "DAY",
        (("row_count", "COUNT(*)"), ("trips", "SUM(TRIPS)")),
    ),
    TableSpec(
        "od_daily",
        "OD_DAILY",
        (
            ColumnSpec("batch", "BATCH", "int"),
            ColumnSpec("day", "DAY", "date"),
            ColumnSpec("origin", "ORIGIN", "int"),
            ColumnSpec("destination", "DESTINATION", "int"),
            ColumnSpec("trips", "TRIPS", "int"),
        ),
        ("BATCH", "DAY", "ORIGIN", "DESTINATION"),
        "DAY",
        (("row_count", "COUNT(*)"), ("trips", "SUM(TRIPS)")),
    ),
    TableSpec(
        "release_day",
        "RELEASE_DAY",
        (
            ColumnSpec("release_id", "RELEASE_ID", "int"),
            ColumnSpec("kind", "KIND", "text"),
            ColumnSpec("day", "DAY", "date"),
            ColumnSpec("batch", "BATCH", "int"),
        ),
        ("RELEASE_ID", "KIND", "DAY"),
        "DAY",
        (("row_count", "COUNT(*)"),),
    ),
    TableSpec(
        "settings",
        "SETTINGS",
        (
            ColumnSpec("key", "KEY", "text"),
            ColumnSpec("value", "VALUE", "text"),
        ),
        ("KEY",),
    ),
    TableSpec(
        "session",
        "SESSION",
        (
            ColumnSpec("token", "TOKEN", "text"),
            ColumnSpec("expires", "EXPIRES", "int"),
        ),
        ("TOKEN",),
    ),
    TableSpec(
        "network_log",
        "NETWORK_LOG",
        (
            ColumnSpec("id", "ID", "int"),
            ColumnSpec("detail", "DETAIL", "clob"),
            ColumnSpec("created", "CREATED", "timestamp"),
        ),
        ("ID",),
    ),
)


def target_table(spec: TableSpec) -> str:
    return q(spec.target)


def source_select(spec: TableSpec) -> str:
    columns = ", ".join(source_q(name) for name in spec.source_column_names)
    return f"SELECT {columns} FROM {source_q(spec.source)}"


def insert_sql(spec: TableSpec) -> str:
    columns = ", ".join(q(name) for name in spec.target_column_names)
    binds = ", ".join(f":{index}" for index in range(1, len(spec.columns) + 1))
    return f"INSERT INTO {target_table(spec)} ({columns}) VALUES ({binds})"


def merge_sql(spec: TableSpec) -> str:
    select_items = []
    for index, column in enumerate(spec.columns, 1):
        expression = f":{index}"
        if column.kind == "clob":
            expression = f"TO_CLOB({expression})"
        select_items.append(f"{expression} AS {q(column.target)}")
    using = ", ".join(select_items)
    matches = " AND ".join(
        f"dst.{q(key)} = src.{q(key)}" for key in spec.keys
    )
    columns = ", ".join(q(name) for name in spec.target_column_names)
    values = ", ".join(f"src.{q(name)}" for name in spec.target_column_names)
    return (
        f"MERGE INTO {target_table(spec)} dst "
        f"USING (SELECT {using} FROM DUAL) src "
        f"ON ({matches}) "
        f"WHEN NOT MATCHED THEN INSERT ({columns}) VALUES ({values})"
    )


def validate_source_columns(sqlite_connection) -> None:
    for spec in TABLES:
        existing = {
            row[1] for row in sqlite_connection.execute(
                f'PRAGMA table_info({source_q(spec.source)})'
            )
        }
        if not existing:
            raise RuntimeError(f"Missing source table: {spec.source}")
        required = set(spec.source_column_names)
        missing = required - existing
        if missing:
            raise RuntimeError(
                f"Source table {spec.source} is missing columns: {', '.join(sorted(missing))}"
            )
