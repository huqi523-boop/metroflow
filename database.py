import ast
import csv
import gzip
import hashlib
import json
import os
import re
import shutil
import sqlite3
import tempfile
import zipfile
from contextlib import contextmanager
from io import TextIOWrapper
from collections import Counter
from datetime import date
from functools import lru_cache
from pathlib import Path

ROOT = Path(__file__).resolve().parent
STATE = Path(os.environ.get("METROFLOW_STATE", ROOT / "instance")).resolve()
SOURCE = "https://doi.org/10.6084/m9.figshare.33436675"
GITHUB = "https://github.com/Ariza-Sun/MetroFlow"
PAPER = "https://doi.org/10.1038/s41597-025-05416-8"
LOW_COVERAGE = {"2017-05-04", "2017-05-08", "2017-05-09", "2017-06-16", "2017-06-27", "2017-06-28"}


@contextmanager
def connect():
    db = sqlite3.connect(STATE / "metroflow.sqlite3", timeout=30)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys=ON")
    db.execute("PRAGMA cache_size=-65536")
    try:
        yield db
    except Exception:
        db.rollback()
        raise
    else:
        db.commit()
    finally:
        db.close()


def rows(db, sql, args=()):
    return [dict(row) for row in db.execute(sql, args)]


def initialize():
    STATE.mkdir(parents=True, exist_ok=True)
    with connect() as db:
        db.execute("PRAGMA journal_mode=WAL")
        db.executescript((ROOT / "schema.sql").read_text(encoding="utf-8"))
        db.execute("BEGIN IMMEDIATE")
        if not db.execute("SELECT 1 FROM station LIMIT 1").fetchone():
            with (ROOT / "data/stationInfo.csv").open(encoding="utf-8-sig", newline="") as f:
                stations = list(csv.DictReader(f))
            db.executemany("INSERT INTO station VALUES(?,?,?,?)",
                           [(int(r["stationID"]), r["name"], float(r["lon"]), float(r["lat"])) for r in stations])
            ids = {int(r["stationID"]) for r in stations}
            edges = {tuple(sorted((int(r["stationID"]), int(n)))) for r in stations
                     for n in ast.literal_eval(r["neighbour"]) if int(n) != int(r["stationID"]) and int(n) in ids}
            db.executemany("INSERT INTO edge VALUES(?,?)", sorted(edges))
            with (ROOT / "data/workday_calendar.csv").open(encoding="utf-8-sig", newline="") as f:
                db.executemany("INSERT INTO calendar VALUES(?,?)",
                               [(date.fromisoformat(r["date"]).isoformat(), int(r["isWorday"]))
                                for r in csv.DictReader(f)])
        seed_lines(db)
        migrate_users(db)
        migrate_derived_summaries(db)


LINE_META = {
    1: ("1号线", "#e4002b"), 2: ("2号线", "#97d700"), 3: ("3号线", "#ffd100"),
    4: ("4号线", "#5f259f"), 5: ("5号线", "#a05eb5"), 6: ("6号线", "#d22630"),
    7: ("7号线", "#ff6900"), 8: ("8号线", "#009fdf"), 9: ("9号线", "#71c5e8"),
    10: ("10号线", "#c1a7e2"), 11: ("11号线", "#76232f"), 12: ("12号线", "#007b5f"),
    13: ("13号线", "#ef95cf"), 16: ("16号线", "#98d600"),
}


def seed_lines(db):
    for line_id, (name, color) in LINE_META.items():
        db.execute("INSERT OR IGNORE INTO metro_line VALUES(?,?,?)", (line_id, name, color))
    with (ROOT / "data/station_lines_2017.csv").open(encoding="utf-8-sig", newline="") as handle:
        db.executemany(
            "INSERT OR IGNORE INTO station_line VALUES(?,?,?)",
            [(int(row["station_id"]), int(row["line_id"]), int(row["station_order"]))
             for row in csv.DictReader(handle)],
        )


def migrate_users(db):
    session_columns = {row["name"] for row in db.execute("PRAGMA table_info(session)")}
    if "user_id" not in session_columns:
        db.execute("ALTER TABLE session ADD COLUMN user_id INTEGER REFERENCES app_user(id)")
    legacy = db.execute("SELECT value FROM settings WHERE key='admin'").fetchone()
    if legacy and not db.execute("SELECT 1 FROM app_user WHERE username='admin'").fetchone():
        db.execute(
            "INSERT INTO app_user(username,password,role,active) VALUES('admin',?, 'admin',1)",
            (legacy["value"],),
        )
    db.execute("DELETE FROM session WHERE user_id IS NULL")


def migrate_derived_summaries(db):
    if not db.execute("SELECT 1 FROM settings WHERE key='derived_summaries_v1'").fetchone():
        station_batches = db.execute(
            "SELECT id FROM batch WHERE kind='station' AND status='ready' ORDER BY id"
        ).fetchall()
        for batch in station_batches:
            db.execute(
                """INSERT INTO station_daily
                   SELECT batch,day,station_id,SUM(entries),SUM(exits)
                   FROM station_flow WHERE batch=? GROUP BY day,station_id""",
                (batch["id"],),
            )
        releases = db.execute(
            """SELECT r.id FROM release r
               WHERE EXISTS (SELECT 1 FROM release_day d WHERE d.release_id=r.id AND d.kind='od')
               ORDER BY r.id"""
        ).fetchall()
        for release in releases:
            db.execute(
                """INSERT INTO release_od_pair
                   SELECT r.release_id,f.origin,f.destination,SUM(f.trips)
                   FROM release_day r JOIN od_daily f ON f.batch=r.batch AND f.day=r.day
                   WHERE r.release_id=? AND r.kind='od'
                   GROUP BY f.origin,f.destination HAVING SUM(f.trips)>0""",
                (release["id"],),
            )
        db.execute("INSERT OR REPLACE INTO settings VALUES('derived_summaries_v1','ready')")

    if not db.execute("SELECT 1 FROM settings WHERE key='peak_daily_v1'").fetchone():
        od_batches = db.execute(
            "SELECT id FROM batch WHERE kind='od' AND status='ready' ORDER BY id"
        ).fetchall()
        for batch in od_batches:
            db.execute(
                """INSERT INTO peak_daily
                   SELECT batch,day,
                          CASE WHEN minute>=420 AND minute<540 THEN 'morning' ELSE 'evening' END,
                          origin,destination,SUM(trips)
                   FROM od_flow WHERE batch=?
                     AND ((minute>=420 AND minute<540) OR (minute>=1020 AND minute<1140))
                   GROUP BY day,3,4,5 HAVING SUM(trips)>0""",
                (batch["id"],),
            )
        db.execute("INSERT OR REPLACE INTO settings VALUES('peak_daily_v1','ready')")

    if not db.execute("SELECT 1 FROM settings WHERE key='peak_summaries_v1'").fetchone():
        releases = db.execute(
            """SELECT r.id FROM release r
               WHERE EXISTS (SELECT 1 FROM release_day d WHERE d.release_id=r.id AND d.kind='od')
               ORDER BY r.id"""
        ).fetchall()
        for release in releases:
            add_peak_summary(db, release["id"])
        db.execute("INSERT OR REPLACE INTO settings VALUES('peak_summaries_v1','ready')")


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
            raise ValueError("时间格式应为 HH:MM 或 HHMMSS")
        hour, minute, second = (int(field or 0) for field in match.groups())
    if not (0 <= hour < 24 and 0 <= minute < 60 and minute % 10 == 0 and second == 0):
        raise ValueError("时间必须位于 10 分钟边界")
    return 60 * hour + minute


def count_of(value):
    value = value.strip()
    if not (value.isascii() and value.isdecimal() and len(value) <= 10):
        raise ValueError("客流必须为 0 到 2147483647 之间的整数")
    count = int(value)
    if count > 2147483647:
        raise ValueError("客流必须为 0 到 2147483647 之间的整数")
    return count


def save_source(stream, length=None):
    folder = STATE / "sources"
    folder.mkdir(exist_ok=True)
    digest = hashlib.sha256()
    with tempfile.NamedTemporaryFile(dir=folder, delete=False) as tmp:
        path = Path(tmp.name)
        try:
            while length is None or length:
                block = stream.read(1024 * 1024 if length is None else min(length, 1024 * 1024))
                if not block:
                    if length:
                        raise ValueError("文件传输中断")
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
                raise ValueError(f"ZIP 中匹配的数据文件有 {len(candidates)} 个，请解压后上传对应 CSV")
            with archive.open(candidates[0]) as raw:
                with TextIOWrapper(raw, encoding="utf-8-sig", newline="") as text:
                    yield text
    else:
        opener = gzip.open if filename.lower().endswith(".gz") else open
        with opener(path, "rt", encoding="utf-8-sig", newline="") as text:
            yield text


def inspect_import(path, filename, kind, source, demo=False, start=None, end=None):
    if kind not in FORMATS or not source.strip() or not filename.strip():
        raise ValueError("请填写有效的数据类型、文件名和来源")
    filename = filename.replace("\\", "/").split("/")[-1]
    start = normalize_day(start) if start else ""
    end = normalize_day(end) if end else ""
    if start and end and start > end:
        raise ValueError("开始日期不能晚于结束日期")
    issue_count = 0
    examples = []
    counts = Counter()
    source_total = 0
    buffer = []
    with connect() as db:
        db.execute("BEGIN IMMEDIATE")
        existing = db.execute("""SELECT b.id FROM batch b LEFT JOIN import_scope s ON s.batch=b.id
                                 WHERE b.kind=? AND b.sha256=? AND b.demo=? AND b.status='ready'
                                 AND COALESCE(s.start,'')=? AND COALESCE(s.end,'')=?
                                 ORDER BY b.id DESC LIMIT 1""", (kind, path.name, int(demo), start, end)).fetchone()
        if existing:
            return batch_info(db, existing["id"])
        batch = db.execute("""INSERT INTO batch(kind,filename,source,sha256,demo,status,rows,errors,issues)
                             VALUES(?,?,?,?,?,'rejected',0,0,'[]')""",
                           (kind, filename, source.strip(), path.name, int(demo))).lastrowid
        db.execute("INSERT INTO import_scope VALUES(?,?,?)", (batch, start, end))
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
                raise ValueError(f"未知站点编码 {code[:50]}")
            return station

        def flush():
            if not buffer:
                return
            db.execute("SAVEPOINT chunk")
            try:
                db.executemany(sql, (record for _, record in buffer))
            except sqlite3.IntegrityError:
                db.execute("ROLLBACK TO chunk")
                for line, record in buffer:
                    try:
                        db.execute(sql, record)
                    except sqlite3.IntegrityError:
                        issue(line, "站点与时段组合重复，或违反数据约束")
            db.execute("RELEASE chunk")
            buffer.clear()

        db.execute("SAVEPOINT facts")
        reader = None
        try:
            with import_text(path, filename, kind) as f:
                reader = csv.reader(f, strict=True)
                headers = [h.strip().lower() for h in next(reader, [])]
                fields = next((fmt for fmt in FORMATS[kind] if set(fmt).issubset(headers)), None)
                if fields is None or len(headers) != len(set(headers)):
                    raise ValueError("表头缺失或重复。请使用模板或 MetroFlow 原始 CSV 字段")
                indices = [headers.index(field) for field in fields]
                end_column = next((headers.index(h) for h in ("endtime", "end_time") if h in headers), None)
                for row in reader:
                    if not row:
                        continue
                    line = reader.line_num
                    try:
                        if len(row) != len(headers):
                            raise ValueError("列数与表头不一致")
                        day_raw, time_raw, *values = [row[i] for i in indices]
                        day = normalize_day(day_raw)
                        if (start and day < start) or (end and day > end):
                            continue
                        if day not in days:
                            raise ValueError(f"{day} 未配置工作日日历")
                        minute = minute_of(time_raw)
                        if end_column is not None and minute_of(row[end_column], end=True) != minute + 10:
                            raise ValueError("结束时间必须比开始时间晚 10 分钟")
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
            issue(1, "文件没有客流记录")
        if issue_count:
            db.execute("ROLLBACK TO facts")
        else:
            db.executemany("INSERT INTO batch_day VALUES(?,?,?)", [(batch, day, n) for day, n in counts.items()])
            table = "station_flow" if kind == "station" else "od_flow"
            total = "entries+exits" if kind == "station" else "trips"
            actual = db.execute(f"SELECT COUNT(*),COALESCE(SUM({total}),0) FROM {table} WHERE batch=?", (batch,)).fetchone()
            if actual[0] != sum(counts.values()) or actual[1] != source_total:
                raise ValueError("源文件与入库数据对账失败")
            db.execute("INSERT INTO import_audit VALUES(?,?,?,?,?)",
                       (batch, sum(counts.values()), actual[0], source_total, actual[1]))
            if kind == "station":
                db.execute("""INSERT INTO station_daily
                              SELECT batch,day,station_id,SUM(entries),SUM(exits)
                              FROM station_flow WHERE batch=? GROUP BY day,station_id""", (batch,))
            else:
                for day in sorted(counts):
                    db.execute("""INSERT INTO od_daily SELECT batch,day,origin,destination,SUM(trips)
                                  FROM od_flow WHERE batch=? AND day=? GROUP BY origin,destination""", (batch, day))
                db.execute(
                    """INSERT INTO peak_daily
                       SELECT batch,day,
                              CASE WHEN minute>=420 AND minute<540 THEN 'morning' ELSE 'evening' END,
                              origin,destination,SUM(trips)
                       FROM od_flow WHERE batch=?
                         AND ((minute>=420 AND minute<540) OR (minute>=1020 AND minute<1140))
                       GROUP BY day,3,4,5 HAVING SUM(trips)>0""",
                    (batch,),
                )
        db.execute("RELEASE facts")
        db.execute("UPDATE batch SET status=?,rows=?,errors=?,issues=? WHERE id=?",
                   ("rejected" if issue_count else "ready", 0 if issue_count else sum(counts.values()),
                    issue_count, json.dumps(examples, ensure_ascii=False), batch))
        return batch_info(db, batch)


def batch_info(db, batch):
    record = rows(db, "SELECT * FROM batch WHERE id=?", (batch,))[0]
    record["issues"] = json.loads(record["issues"])
    scope = db.execute("SELECT start,end FROM import_scope WHERE batch=?", (batch,)).fetchone()
    record["requested_start"] = scope["start"] if scope else ""
    record["requested_end"] = scope["end"] if scope else ""
    audit = db.execute("SELECT * FROM import_audit WHERE batch=?", (batch,)).fetchone()
    record["audit"] = dict(audit) if audit else None
    record.update(rows(db, "SELECT MIN(day) AS start,MAX(day) AS end,COUNT(*) AS days FROM batch_day WHERE batch=?",
                       (batch,))[0])
    return record


def publish(label, batch_ids):
    if not label.strip() or not batch_ids or len(set(batch_ids)) != len(batch_ids):
        raise ValueError("请填写版本名称并选择通过审核的批次")
    with connect() as db:
        db.execute("BEGIN IMMEDIATE")
        chosen = [db.execute("SELECT * FROM batch WHERE id=? AND status='ready'", (i,)).fetchone()
                  for i in batch_ids]
        if any(b is None for b in chosen) or len({b["demo"] for b in chosen}) != 1:
            raise ValueError("版本只能包含审核通过且属于同一数据环境的批次")
        demo = chosen[0]["demo"]
        old = db.execute("SELECT MAX(id) FROM release WHERE demo=?", (demo,)).fetchone()[0]
        release = db.execute("INSERT INTO release(label,demo) VALUES(?,?)", (label.strip(), demo)).lastrowid
        if old:
            db.execute("""INSERT INTO release_day SELECT ?,kind,day,batch FROM release_day WHERE release_id=?""",
                       (release, old))
        occupied = set()
        for batch in chosen:
            partitions = [(batch["kind"], r[0]) for r in db.execute("SELECT day FROM batch_day WHERE batch=?", (batch["id"],))]
            if occupied.intersection(partitions):
                raise ValueError("所选批次存在同类型、同日期的重叠")
            occupied.update(partitions)
            db.executemany("""INSERT INTO release_day VALUES(?,?,?,?)
                              ON CONFLICT(release_id,kind,day) DO UPDATE SET batch=excluded.batch""",
                           [(release, kind, day, batch["id"]) for kind, day in partitions])
        db.execute("""INSERT INTO release_od_pair
                      SELECT r.release_id,f.origin,f.destination,SUM(f.trips)
                      FROM release_day r JOIN od_daily f ON f.batch=r.batch AND f.day=r.day
                      WHERE r.release_id=? AND r.kind='od'
                      GROUP BY f.origin,f.destination HAVING SUM(f.trips)>0""", (release,))
        add_peak_summary(db, release)
        return release
