import csv
import gzip
import hashlib
import json
import os
import re
import shutil
import tempfile
import zipfile
from contextlib import contextmanager
from io import TextIOWrapper
from collections import Counter
from datetime import date, datetime
from decimal import Decimal
from functools import lru_cache
from pathlib import Path

import psycopg

ROOT = Path(__file__).resolve().parent
STATE = Path(os.environ.get("METROFLOW_STATE", ROOT / "instance")).resolve()
SOURCE = "https://doi.org/10.6084/m9.figshare.33436675"
GITHUB = "https://github.com/Ariza-Sun/MetroFlow"
PAPER = "https://doi.org/10.1038/s41597-025-05416-8"
LOW_COVERAGE = {"2017-05-04", "2017-05-08", "2017-05-09", "2017-06-16", "2017-06-27", "2017-06-28"}


class DatabaseRow(tuple):
    """Keep the existing SQL callers' numeric and named row access."""
    def __new__(cls, names, values):
        row = super().__new__(cls, map(json_value, values))
        row.names = names
        return row

    def __getitem__(self, key):
        return super().__getitem__(self.names.index(key) if isinstance(key, str) else key)

    def keys(self):
        return self.names


def json_value(value):
    if isinstance(value, datetime):
        return value.isoformat(sep=" ")
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, Decimal):
        return int(value) if value == value.to_integral_value() else float(value)
    return value


def database_row(cursor):
    names = tuple(column.name for column in (cursor.description or ()))
    return lambda values: DatabaseRow(names, values)


class DatabaseConnection:
    def __init__(self, connection):
        self.connection = connection

    def execute(self, statement, args=()):
        # Existing static SQL uses qmark placeholders and no literal question marks.
        return self.connection.execute(statement.replace("?", "%s"), args or None)

    def executemany(self, statement, args):
        with self.connection.cursor() as cursor:
            cursor.executemany(statement.replace("?", "%s"), args)

    def commit(self):
        self.connection.commit()


@contextmanager
def connect(*, read_only=False):
    password = os.environ.get("METROFLOW_DB_PASSWORD")
    if not password:
        raise ValueError("Set the METROFLOW_DB_PASSWORD environment variable")
    options = "-c search_path=public -c timezone=Asia/Shanghai"
    if read_only:
        options += " -c default_transaction_read_only=on"
    with psycopg.connect(
        host=os.environ.get("METROFLOW_DB_HOST", "pgm-j6cqjtw57e54k1s6vo.pg.cnhk.rds.aliyuncs.com"),
        port=os.environ.get("METROFLOW_DB_PORT", "5432"),
        dbname=os.environ.get("METROFLOW_DB_NAME", "metroflow"),
        user=os.environ.get("METROFLOW_DB_USER", "metroflow_app"),
        password=password,
        sslmode=os.environ.get("METROFLOW_DB_SSLMODE", "prefer"),
        connect_timeout=10,
        options=options,
        row_factory=database_row,
    ) as connection:
        yield DatabaseConnection(connection)


def rows(db, sql, args=()):
    return [dict(row) for row in db.execute(sql, args)]


def initialize():
    with connect(read_only=True) as db:
        db.execute("SELECT id FROM station LIMIT 1")
        db.execute("SELECT id FROM release LIMIT 1")


def add_peak_summary(db, release):
    db.execute(
        """INSERT INTO release_peak_flow
           SELECT ?,f.period,f.origin,f.destination,SUM(f.trips)
           FROM release_day r JOIN peak_daily f ON f.batch=r.batch AND f.day=r.day
           WHERE r.release_id=? AND r.kind='od'
           GROUP BY 2,3,4 HAVING SUM(f.trips)>0""",
        (release, release),
    )


@lru_cache(maxsize=1024)
def normalize_day(value):
    return date.fromisoformat(value.strip()).isoformat()


@lru_cache(maxsize=1024)
def minute_of(value, end=False):
    value = value.strip()
    if end and value in {"24:00", "240000"}:
        return 1440
    if value.isascii() and value.isdecimal() and len(value) <= 6:
        hhmmss = value.zfill(6)
        hour, minute, second = int(hhmmss[:2]), int(hhmmss[2:4]), int(hhmmss[4:])
    else:
        match = re.fullmatch(r"(\d{1,2}):(\d{2})(?::(\d{2}))?", value)
        if not match:
            raise ValueError("Use HH:MM or HHMMSS time format")
        hour, minute, second = (int(field or 0) for field in match.groups())
    if not (0 <= hour < 24 and 0 <= minute < 60 and minute % 10 == 0 and second == 0):
        raise ValueError("Times must fall on 10-minute boundaries")
    return 60 * hour + minute


def count_of(value):
    value = value.strip()
    if not (value.isascii() and value.isdecimal() and len(value) <= 10):
        raise ValueError("Trip counts must be integers between 0 and 2147483647")
    count = int(value)
    if count > 2147483647:
        raise ValueError("Trip counts must be integers between 0 and 2147483647")
    return count


def save_source(stream, length=None):
    folder = STATE / "sources"
    folder.mkdir(parents=True, exist_ok=True)
    digest = hashlib.sha256()
    with tempfile.NamedTemporaryFile(dir=folder, delete=False) as tmp:
        path = Path(tmp.name)
        try:
            while length is None or length:
                block = stream.read(1024 * 1024 if length is None else min(length, 1024 * 1024))
                if not block:
                    if length:
                        raise ValueError("File transfer interrupted")
                    break
                digest.update(block)
                tmp.write(block)
                if length is not None:
                    length -= len(block)
            tmp.close()
            target = folder / digest.hexdigest()
            os.replace(path, target)
            return target
        finally:
            path.unlink(missing_ok=True)


FORMATS = {
    "station": (("date", "start_time", "station_id", "entries", "exits"),
                ("date", "starttime", "station", "if", "of"),
                ("date", "starttime", "station", "inflow", "outflow")),
    "od": (("date", "start_time", "origin_id", "destination_id", "trips"),
           ("date", "starttime", "o-station", "d-station", "flow"),
           ("date", "starttime", "originstation", "destinationstation", "flow")),
}


@contextmanager
def import_text(path, filename, kind):
    if filename.lower().endswith(".zip"):
        with zipfile.ZipFile(path) as archive:
            candidates = []
            for member in archive.infolist():
                if member.is_dir() or not member.filename.lower().endswith(".csv") or "__MACOSX/" in member.filename:
                    continue
                with archive.open(member) as raw:
                    with TextIOWrapper(raw, encoding="utf-8-sig", newline="") as text:
                        headers = {field.strip().lower() for field in next(csv.reader(text), [])}
                if any(set(fmt).issubset(headers) for fmt in FORMATS[kind]):
                    candidates.append(member)
            if len(candidates) != 1:
                raise ValueError(f"Found {len(candidates)} matching files in the ZIP. Extract and upload the matching CSV.")
            with archive.open(candidates[0]) as raw:
                with TextIOWrapper(raw, encoding="utf-8-sig", newline="") as text:
                    yield text
    else:
        opener = gzip.open if filename.lower().endswith(".gz") else open
        with opener(path, "rt", encoding="utf-8-sig", newline="") as text:
            yield text


def inspect_import(path, filename, kind, source, demo=False, start=None, end=None):
    if kind not in FORMATS or not source.strip() or not filename.strip():
        raise ValueError("Provide a valid data type, filename, and source")
    filename = filename.replace("\\", "/").split("/")[-1]
    start = normalize_day(start) if start else None
    end = normalize_day(end) if end else None
    if start and end and start > end:
        raise ValueError("The start date must be on or before the end date")
    issue_count = 0
    examples = []
    counts = Counter()
    source_total = 0
    buffer = []
    with connect() as db:
        db.execute("SELECT pg_advisory_xact_lock(129738, hashtext(?))", (path.name,))
        existing = db.execute("""SELECT b.id FROM batch b LEFT JOIN import_scope s ON s.batch=b.id
                                 WHERE b.kind=? AND b.sha256=? AND b.demo=? AND b.status='ready'
                                 AND s."start" IS NOT DISTINCT FROM ? AND s."end" IS NOT DISTINCT FROM ?
                                 ORDER BY b.id DESC LIMIT 1""", (kind, path.name, int(demo), start, end)).fetchone()
        if existing:
            return batch_info(db, existing["id"])
        batch = db.execute("""INSERT INTO batch(kind,filename,source,sha256,demo,status,"rows",errors,issues)
                             VALUES(?,?,?,?,?,'rejected',0,0,'[]') RETURNING id""",
                           (kind, filename, source.strip(), path.name, int(demo))).fetchone()[0]
        db.execute('INSERT INTO import_scope(batch,"start","end") VALUES(?,?,?)', (batch, start, end))
        ids = {str(r[0]): r[0] for r in db.execute("SELECT id FROM station")}
        aliases = dict(db.execute("SELECT code,station_id FROM alias"))
        days = {r[0] for r in db.execute("SELECT day FROM calendar")}
        sql = "INSERT INTO station_flow VALUES(?,?,?,?,?,?)" if kind == "station" else "INSERT INTO od_flow VALUES(?,?,?,?,?,?)"

        def issue(line, message):
            nonlocal issue_count
            issue_count += 1
            if len(examples) < 100:
                examples.append({"line": line, "message": message})

        def match_station(value):
            code = value.strip()
            station = ids.get(code, aliases.get(code))
            if station is None:
                raise ValueError(f"Unknown station code {code[:50]}")
            return station

        def flush():
            if not buffer:
                return
            try:
                with db.connection.transaction():
                    db.executemany(sql, (record for _, record in buffer))
            except psycopg.IntegrityError:
                for line, record in buffer:
                    try:
                        with db.connection.transaction():
                            db.execute(sql, record)
                    except psycopg.IntegrityError:
                        issue(line, "Duplicate station and time combination, or a data constraint was violated")
            buffer.clear()

        db.execute("SAVEPOINT facts")
        reader = None
        try:
            with import_text(path, filename, kind) as f:
                reader = csv.reader(f, strict=True)
                headers = [h.strip().lower() for h in next(reader, [])]
                fields = next((fmt for fmt in FORMATS[kind] if set(fmt).issubset(headers)), None)
                if fields is None or len(headers) != len(set(headers)):
                    raise ValueError("Missing or duplicate column headers. Use the template or the original MetroFlow CSV headers.")
                indices = [headers.index(field) for field in fields]
                end_column = next((headers.index(h) for h in ("endtime", "end_time") if h in headers), None)
                for row in reader:
                    if not row:
                        continue
                    line = reader.line_num
                    try:
                        if len(row) != len(headers):
                            raise ValueError("The column count does not match the header")
                        day_raw, time_raw, *values = [row[i] for i in indices]
                        day = normalize_day(day_raw)
                        if (start and day < start) or (end and day > end):
                            continue
                        if day not in days:
                            raise ValueError(f"{day} is missing from the workday calendar")
                        minute = minute_of(time_raw)
                        if end_column is not None and minute_of(row[end_column], end=True) != minute + 10:
                            raise ValueError("The end time must be 10 minutes after the start time")
                        a, b, c = values
                        values = ((match_station(a), count_of(b), count_of(c)) if kind == "station"
                                  else (match_station(a), match_station(b), count_of(c)))
                        buffer.append((line, (batch, day, minute, *values)))
                        counts[day] += 1
                        source_total += values[1] + values[2] if kind == "station" else values[2]
                    except ValueError as error:
                        issue(line, str(error))
                    if len(buffer) >= 20000:
                        flush()
                flush()
        except (ValueError, OSError, EOFError, csv.Error, zipfile.BadZipFile, RuntimeError, NotImplementedError) as error:
            issue(reader.line_num if reader else 0, str(error))
        if not counts and not issue_count:
            issue(1, "The file contains no ridership records")
        if issue_count:
            db.execute("ROLLBACK TO facts")
        else:
            db.executemany("INSERT INTO batch_day VALUES(?,?,?)", [(batch, day, n) for day, n in counts.items()])
            table = "station_flow" if kind == "station" else "od_flow"
            total = "CAST(entries AS bigint)+exits" if kind == "station" else "trips"
            actual = db.execute(f"SELECT COUNT(*),COALESCE(SUM({total}),0) FROM {table} WHERE batch=?", (batch,)).fetchone()
            if actual[0] != sum(counts.values()) or actual[1] != source_total:
                raise ValueError("The source file does not reconcile with the imported data")
            db.execute("INSERT INTO import_audit VALUES(?,?,?,?,?)",
                       (batch, sum(counts.values()), actual[0], source_total, actual[1]))
            if kind == "station":
                db.execute("""INSERT INTO station_daily
                              SELECT batch,day,station_id,SUM(entries),SUM(exits)
                              FROM station_flow WHERE batch=? GROUP BY batch,day,station_id""", (batch,))
            else:
                for day in sorted(counts):
                    db.execute("""INSERT INTO od_daily SELECT batch,day,origin,destination,SUM(trips)
                                  FROM od_flow WHERE batch=? AND day=? GROUP BY batch,day,origin,destination""", (batch, day))
                db.execute(
                    """INSERT INTO peak_daily
                       SELECT batch,day,
                              CASE WHEN minute>=420 AND minute<540 THEN 'morning' ELSE 'evening' END,
                              origin,destination,SUM(trips)
                       FROM od_flow WHERE batch=?
                         AND ((minute>=420 AND minute<540) OR (minute>=1020 AND minute<1140))
                       GROUP BY batch,day,3,4,5 HAVING SUM(trips)>0""",
                    (batch,),
                )
        db.execute("RELEASE facts")
        db.execute('UPDATE batch SET status=?,"rows"=?,errors=?,issues=? WHERE id=?',
                   ("rejected" if issue_count else "ready", 0 if issue_count else sum(counts.values()),
                    issue_count, json.dumps(examples, ensure_ascii=False), batch))
        return batch_info(db, batch)


def batch_info(db, batch):
    record = rows(db, "SELECT * FROM batch WHERE id=?", (batch,))[0]
    record["issues"] = json.loads(record["issues"])
    scope = db.execute('SELECT "start","end" FROM import_scope WHERE batch=?', (batch,)).fetchone()
    record["requested_start"] = (scope["start"] or "") if scope else ""
    record["requested_end"] = (scope["end"] or "") if scope else ""
    audit = db.execute("SELECT * FROM import_audit WHERE batch=?", (batch,)).fetchone()
    record["audit"] = dict(audit) if audit else None
    record.update(rows(db, "SELECT MIN(day) AS start,MAX(day) AS end,COUNT(*) AS days FROM batch_day WHERE batch=?",
                       (batch,))[0])
    return record


def publish(label, batch_ids):
    if not label.strip() or not batch_ids or len(set(batch_ids)) != len(batch_ids):
        raise ValueError("Enter a release name and select validated batches")
    with connect() as db:
        chosen = [db.execute("SELECT * FROM batch WHERE id=? AND status='ready'", (i,)).fetchone()
                  for i in batch_ids]
        if any(b is None for b in chosen) or len({b["demo"] for b in chosen}) != 1:
            raise ValueError("A release can only include validated batches from the same data environment")
        demo = chosen[0]["demo"]
        db.execute("SELECT pg_advisory_xact_lock(129739, ?::integer)", (demo,))
        old = db.execute("SELECT MAX(id) FROM release WHERE demo=?", (demo,)).fetchone()[0]
        release = db.execute("INSERT INTO release(label,demo) VALUES(?,?) RETURNING id",
                             (label.strip(), demo)).fetchone()[0]
        if old:
            db.execute("""INSERT INTO release_day SELECT ?,kind,day,batch FROM release_day WHERE release_id=?""",
                       (release, old))
        occupied = set()
        for batch in chosen:
            partitions = [(batch["kind"], r[0]) for r in db.execute("SELECT day FROM batch_day WHERE batch=?", (batch["id"],))]
            if occupied.intersection(partitions):
                raise ValueError("The selected batches overlap on dates for the same data type")
            occupied.update(partitions)
            db.executemany("""INSERT INTO release_day VALUES(?,?,?,?)
                              ON CONFLICT(release_id,kind,day) DO UPDATE SET batch=excluded.batch""",
                           [(release, kind, day, batch["id"]) for kind, day in partitions])
        db.execute("""INSERT INTO release_od_pair
                      SELECT r.release_id,f.origin,f.destination,SUM(f.trips)
                      FROM release_day r JOIN od_daily f ON f.batch=r.batch AND f.day=r.day
                      WHERE r.release_id=? AND r.kind='od'
                      GROUP BY r.release_id,f.origin,f.destination HAVING SUM(f.trips)>0""", (release,))
        add_peak_summary(db, release)
        return release
