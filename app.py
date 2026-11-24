import argparse
import csv
import getpass
import hashlib
import hmac
import json
import math
import random
import secrets
import sqlite3
import tempfile
import time
from datetime import date, timedelta
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlsplit

from database import (FORMATS, GITHUB, LOW_COVERAGE, PAPER, ROOT, SOURCE, STATE, batch_info,
                      connect, initialize, inspect_import, minute_of, normalize_day, publish, rows, save_source)


def demo():
    with connect() as db:
        if db.execute("SELECT 1 FROM release WHERE demo=1").fetchone():
            return
        ids = [r[0] for r in db.execute("SELECT id FROM station ORDER BY id")]
        edges = [tuple(r) for r in db.execute("SELECT a,b FROM edge")]
        days = list(db.execute("SELECT day,workday FROM calendar ORDER BY day LIMIT 14"))
    rng = random.Random(703)
    weights = {sid: rng.uniform(.3, 2.8) for sid in ids}
    batches = []
    for kind in FORMATS:
        with tempfile.TemporaryFile(mode="w+", encoding="utf-8", newline="") as f:
            writer = csv.writer(f)
            writer.writerow(FORMATS[kind][0])
            for day, workday in days:
                for minute in range(360, 1380, 10):
                    clock = f"{minute // 60:02d}:{minute % 60:02d}"
                    morning = math.exp(-((minute - 480) / 79) ** 2)
                    evening = math.exp(-((minute - 1080) / 94) ** 2)
                    volume = (25 + 104 * morning + 121 * evening) if workday else (28 + 53 * math.exp(-((minute - 860) / 215) ** 2))
                    if kind == "station":
                        writer.writerows((day, clock, sid, int(volume * weights[sid] * rng.uniform(.70, 1.28)),
                                          int(volume * weights[sid] * rng.uniform(.67, 1.25))) for sid in ids)
                    else:
                        writer.writerows((day, clock, a, b, int(volume * weights[a] * weights[b] * rng.uniform(.04, .12)))
                                         for a, b in edges)
            f.flush()
            f.seek(0)
            path = save_source(f.buffer)
        record = inspect_import(path, f"demo_{kind}.csv", kind, "平台内置模拟数据", demo=True)
        if record["status"] != "ready":
            raise ValueError(record["issues"])
        batches.append(record["id"])
    try:
        publish("DEMO · 模拟客流", batches)
    except sqlite3.IntegrityError:
        with connect() as db:
            if not db.execute("SELECT 1 FROM release WHERE demo=1").fetchone():
                raise


def dashboard(db, params):
    release_id = int(params["version"])
    start, end = normalize_day(params["start"]), normalize_day(params["end"])
    after = minute_of(params.get("after", "00:00"))
    before = minute_of(params.get("before", "24:00"), end=True)
    if end < start or before <= after or (date.fromisoformat(end) - date.fromisoformat(start)).days > 366:
        raise ValueError("日期或时段范围无效，日期范围最多 367 天")
    day_type = params.get("type", "all")
    if day_type not in ("all", "work", "off"):
        raise ValueError("无效的日历筛选")
    station = int(params.get("station", 0))
    if station and not db.execute("SELECT 1 FROM station WHERE id=?", (station,)).fetchone():
        raise ValueError("无效的车站")
    if not db.execute("SELECT 1 FROM release WHERE id=?", (release_id,)).fetchone():
        raise ValueError("版本不存在")
    extra = ""
    args = [release_id, start, end]
    if day_type != "all":
        extra += " AND c.workday=?"
        args.append(int(day_type == "work"))
    if params.get("exclude") == "1":
        extra += " AND r.day NOT IN (" + ",".join("?" for _ in LOW_COVERAGE) + ")"
        args.extend(sorted(LOW_COVERAGE))
    scope = " FROM release_day r JOIN calendar c ON c.day=r.day WHERE r.release_id=? AND r.day BETWEEN ? AND ?" + extra
    cte = ("WITH days AS (SELECT r.day,r.batch,c.workday" + scope + " AND r.kind='station'), "
           "flow AS (SELECT f.* ,d.workday FROM days d JOIN station_flow f ON f.batch=d.batch AND f.day=d.day"
           " WHERE f.minute>=? AND f.minute<?" + (" AND f.station_id=?" if station else "") + ") ")
    flow_args = args + [after, before] + ([station] if station else [])
    trend = rows(db, cte + """SELECT day,workday,SUM(entries) AS entries,SUM(exits) AS exits
                               FROM flow GROUP BY day,workday ORDER BY day""", flow_args)
    profile = rows(db, cte + """SELECT minute,SUM(entries) AS entries,SUM(exits) AS exits
                                 FROM flow GROUP BY minute ORDER BY minute""", flow_args)
    ranking = rows(db, cte + """SELECT s.id,s.name,SUM(f.entries) AS entries,SUM(f.exits) AS exits
                                 FROM flow f JOIN station s ON f.station_id=s.id GROUP BY s.id
                                 ORDER BY SUM(f.entries+f.exits) DESC,s.id LIMIT 20""", flow_args)
    comparison = [{"workday": flag, "days": len(subset),
                   "entries": sum(r["entries"] for r in subset) / len(subset) if subset else None,
                   "exits": sum(r["exits"] for r in subset) / len(subset) if subset else None}
                  for flag in (1, 0) for subset in [[r for r in trend if r["workday"] == flag]]]
    lineage = rows(db, """SELECT b.id,b.filename,b.source,b.sha256,r.kind,MIN(r.day) AS start,
                          MAX(r.day) AS end,COUNT(*) AS days
                          FROM release_day r JOIN calendar c ON c.day=r.day JOIN batch b ON r.batch=b.id
                          WHERE r.release_id=? AND r.day BETWEEN ? AND ?""" + extra +
                   " GROUP BY b.id,r.kind ORDER BY r.kind,b.id", args)
    od = []
    if params.get("od") == "1":
        od_args = list(args)
        full_day = after == 0 and before == 1440
        detail = "od_daily" if full_day else "od_flow"
        where = ""
        if not full_day:
            where += " AND f.minute>=? AND f.minute<?"
            od_args.extend([after, before])
        if station:
            where += " AND (f.origin=? OR f.destination=?)"
            od_args.extend([station, station])
        od = rows(db, "WITH days AS (SELECT r.day,r.batch" + scope + """ AND r.kind='od'), top AS (
                  SELECT f.origin,f.destination,SUM(f.trips) AS trips
                  FROM days d JOIN """ + detail + """ f ON f.batch=d.batch AND f.day=d.day WHERE 1=1""" + where +
                  """ GROUP BY f.origin,f.destination HAVING SUM(f.trips)>0 ORDER BY trips DESC,f.origin,f.destination LIMIT 20)
                  SELECT a.name AS origin,b.name AS destination,top.trips FROM top
                  JOIN station a ON a.id=top.origin JOIN station b ON b.id=top.destination
                  ORDER BY top.trips DESC,top.origin,top.destination""", od_args)
    return {"trend": trend, "profile": profile, "ranking": ranking, "comparison": comparison, "od": od,
            "lineage": lineage, "low_coverage": [d for d in sorted(LOW_COVERAGE)
                                                if start <= d <= end and params.get("exclude") != "1"]}


def catalog(db):
    return {
        "stations": rows(db, "SELECT * FROM station ORDER BY name,id"),
        "edges": rows(db, "SELECT * FROM edge ORDER BY a,b"),
        "calendar": rows(db, "SELECT * FROM calendar ORDER BY day"),
        "versions": rows(db, """SELECT v.*,MIN(r.day) AS start,MAX(r.day) AS end,
                              MIN(CASE WHEN r.kind='station' THEN r.day END) AS station_start,
                              MAX(CASE WHEN r.kind='station' THEN r.day END) AS station_end,
                              MIN(CASE WHEN r.kind='od' THEN r.day END) AS od_start,
                              MAX(CASE WHEN r.kind='od' THEN r.day END) AS od_end,
                              COUNT(DISTINCT r.day) AS days FROM release v
                              JOIN release_day r ON r.release_id=v.id GROUP BY v.id ORDER BY demo,v.id DESC"""),
        "sources": {"dataset": SOURCE, "github": GITHUB, "paper": PAPER},
    }


def edit_network(data):
    action = data["action"]
    with connect() as db:
        db.execute("BEGIN IMMEDIATE")
        if action == "station":
            sid, name, lon, lat = int(data["id"]), data["name"].strip(), float(data["lon"]), float(data["lat"])
            if db.execute("SELECT 1 FROM alias WHERE code=? AND station_id<>?", (str(sid), sid)).fetchone():
                raise ValueError("此站点 ID 已作为其他车站的别名")
            db.execute("""INSERT INTO station VALUES(?,?,?,?) ON CONFLICT(id) DO UPDATE SET
                       name=excluded.name,lon=excluded.lon,lat=excluded.lat""", (sid, name, lon, lat))
        elif action == "edge":
            a, b = sorted((int(data["a"]), int(data["b"])))
            if data.get("remove"):
                db.execute("DELETE FROM edge WHERE a=? AND b=?", (a, b))
            else:
                db.execute("INSERT OR IGNORE INTO edge VALUES(?,?)", (a, b))
                if a == b:
                    raise ValueError("连接的两端必须是不同站点")
        elif action == "alias":
            code, sid = data["code"].strip(), int(data["id"])
            if not code or db.execute("SELECT 1 FROM station WHERE CAST(id AS TEXT)=?", (code,)).fetchone():
                raise ValueError("别名不能为空或与正式站点 ID 冲突")
            db.execute("INSERT INTO alias VALUES(?,?) ON CONFLICT(code) DO UPDATE SET station_id=excluded.station_id", (code, sid))
        elif action == "calendar":
            first = date.fromisoformat(data["start"])
            last = date.fromisoformat(data["end"])
            workday = int(data["workday"])
            if last < first or (last-first).days > 366 or workday not in (0, 1):
                raise ValueError("日历区间无效")
            for offset in range((last-first).days + 1):
                day = (first + timedelta(days=offset)).isoformat()
                if db.execute("""SELECT 1 FROM release_day r JOIN calendar c ON c.day=r.day
                                  WHERE r.day=? AND c.workday<>? LIMIT 1""", (day, workday)).fetchone():
                    raise ValueError(f"{day} 已发布，不能改变工作日口径")
                db.execute("INSERT INTO calendar VALUES(?,?) ON CONFLICT(day) DO UPDATE SET workday=excluded.workday",
                           (day, workday))
        else:
            raise ValueError("未知线网操作")
        db.execute("INSERT INTO network_log(detail) VALUES(?)", (json.dumps(data, ensure_ascii=False),))


def password_hash(password, salt):
    return hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt), 600_000).hex()


def set_admin():
    password = getpass.getpass("设置管理员密码（至少 10 个字符）: ")
    if len(password) < 10 or getpass.getpass("再次输入: ") != password:
        raise ValueError("密码太短或两次输入不一致")
    salt = secrets.token_hex(16)
    with connect() as db:
        db.execute("INSERT OR REPLACE INTO settings VALUES('admin',?)", (salt + ":" + password_hash(password, salt),))
        db.execute("DELETE FROM session")
    print("管理员密码已设置。")


class Handler(BaseHTTPRequestHandler):
    STATIC = {"/": ("index.html", "text/html"), "/app.js": ("app.js", "text/javascript"),
              "/style.css": ("style.css", "text/css")}

    def respond(self, body, status=200, media="application/json", headers=()):
        raw = body if isinstance(body, bytes) else json.dumps(body, ensure_ascii=False).encode()
        self.send_response(status)
        self.send_header("Content-Type", media + "; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Security-Policy", "default-src 'self'; img-src 'self' https://tile.openstreetmap.org; style-src 'self' 'unsafe-inline'; object-src 'none'; frame-ancestors 'self'")
        for key, value in headers:
            self.send_header(key, value)
        self.end_headers()
        self.wfile.write(raw)

    def token(self):
        cookie = SimpleCookie(self.headers.get("Cookie", ""))
        return hashlib.sha256(cookie["metro_session"].value.encode()).hexdigest() if "metro_session" in cookie else ""

    def authenticated(self, db):
        return bool(db.execute("SELECT 1 FROM session WHERE token=? AND expires>?", (self.token(), int(time.time()))).fetchone())

    def do_GET(self):
        self.dispatch(False)

    def do_POST(self):
        self.dispatch(True)

    def dispatch(self, write):
        try:
            target = urlsplit(self.path)
            params = {key: vals[0] for key, vals in parse_qs(target.query).items()}
            route = target.path
            if write and self.headers.get("X-Metro-Request") != "1":
                return self.respond({"error": "缺少请求校验头"}, 403)
            with connect() as db:
                if write:
                    if route == "/api/login":
                        return self.login(db)
                    if not self.authenticated(db):
                        return self.respond({"error": "请先以管理员身份登录"}, 401)
                    return self.mutate(db, route, params)
                db.execute("BEGIN")
                if route in self.STATIC:
                    name, media = self.STATIC[route]
                    return self.respond((ROOT / "static" / name).read_bytes(), media=media)
                if route == "/api/catalog":
                    return self.respond(catalog(db))
                if route == "/api/query":
                    return self.respond(dashboard(db, params))
                if route == "/api/session":
                    return self.respond({"admin": self.authenticated(db), "configured":
                                         bool(db.execute("SELECT 1 FROM settings WHERE key='admin'").fetchone())})
                if route == "/api/batches" and self.authenticated(db):
                    return self.respond({"batches": [batch_info(db, r[0]) for r in db.execute("SELECT id FROM batch ORDER BY id DESC")],
                                         "aliases": rows(db, "SELECT * FROM alias ORDER BY code"),
                                         "network_log": rows(db, "SELECT * FROM network_log ORDER BY id DESC LIMIT 20")})
                if route == "/api/template" and params.get("kind") in FORMATS:
                    kind = params["kind"]
                    body = ",".join(FORMATS[kind][0]) + ("\n2017-05-01,06:00,112,29,32\n" if kind == "station"
                                                        else "\n2017-05-01,06:00,112,129,1\n")
                    return self.respond(body.encode(), media="text/csv", headers=[("Content-Disposition", f'attachment; filename="{kind}.csv"')])
                return self.respond({"error": "页面或接口不存在"}, 404)
        except (BrokenPipeError, ConnectionResetError):
            return
        except (ValueError, KeyError, TypeError, OverflowError, sqlite3.IntegrityError) as error:
            return self.respond({"error": str(error) or "请求参数无效"}, 400)
        except sqlite3.OperationalError as error:
            self.log_error("%s", error)
            return self.respond({"error": "数据库暂不可用，请稍后重试"}, 503)

    def read_json(self):
        length = int(self.headers.get("Content-Length", 0))
        if not 0 < length <= 65536:
            raise ValueError("无效的请求大小")
        body = json.loads(self.rfile.read(length))
        if not isinstance(body, dict):
            raise ValueError("请求内容必须是对象")
        return body

    def login(self, db):
        password = self.read_json()["password"]
        entry = db.execute("SELECT value FROM settings WHERE key='admin'").fetchone()
        if entry is None:
            return self.respond({"error": "请先在项目目录运行 python app.py init-admin"}, 403)
        salt, expected = entry[0].split(":")
        if not hmac.compare_digest(password_hash(password, salt), expected):
            return self.respond({"error": "密码错误"}, 401)
        token = secrets.token_urlsafe(32)
        db.execute("DELETE FROM session WHERE expires<=?", (int(time.time()),))
        db.execute("INSERT INTO session VALUES(?,?)", (hashlib.sha256(token.encode()).hexdigest(), int(time.time()) + 28800))
        db.commit()
        self.respond({"admin": True}, headers=[("Set-Cookie", f"metro_session={token}; Path=/; Max-Age=28800; HttpOnly; SameSite=Strict")])

    def mutate(self, db, route, params):
        if route == "/api/logout":
            db.execute("DELETE FROM session WHERE token=?", (self.token(),))
            db.commit()
            return self.respond({"admin": False}, headers=[("Set-Cookie", "metro_session=; Path=/; Max-Age=0; HttpOnly; SameSite=Strict")])
        if route == "/api/import":
            length = int(self.headers.get("Content-Length", 0))
            if not 0 < length <= 32 * 1024**3:
                raise ValueError("请选择小于 32 GiB 的 CSV 或 CSV.GZ 文件")
            name = unquote(self.headers.get("X-Filename", ""))
            if params.get("kind") not in FORMATS or not params.get("source", "").strip() or not name.lower().endswith((".csv", ".csv.gz", ".zip")):
                raise ValueError("请选择 CSV、CSV.GZ 或 MetroFlow ZIP，并填写数据类型和来源")
            path = save_source(self.rfile, length)
            return self.respond(inspect_import(path, name, params["kind"], params["source"],
                                               start=params.get("start"), end=params.get("end")))
        if route == "/api/publish":
            data = self.read_json()
            return self.respond({"version": publish(data["label"], [int(i) for i in data["batches"]])})
        if route == "/api/network":
            edit_network(self.read_json())
            return self.respond({"ok": True})
        return self.respond({"error": "接口不存在"}, 404)


def main():
    parser = argparse.ArgumentParser(description="Shanghai MetroFlow")
    sub = parser.add_subparsers(dest="command")
    server = sub.add_parser("serve")
    server.add_argument("--port", default=8765, type=int)
    server.add_argument("--no-demo", action="store_true")
    sub.add_parser("init-admin")
    importer = sub.add_parser("import")
    importer.add_argument("kind", choices=FORMATS)
    importer.add_argument("path", type=Path)
    importer.add_argument("--source", default=SOURCE)
    importer.add_argument("--start", help="仅导入此日期及以后，例如 2017-05-15")
    importer.add_argument("--end", help="仅导入此日期及以前，例如 2017-05-28")
    publisher = sub.add_parser("publish")
    publisher.add_argument("label")
    publisher.add_argument("batches", nargs="+", type=int)
    args = parser.parse_args()
    initialize()
    if args.command == "init-admin":
        set_admin()
    elif args.command == "import":
        with args.path.open("rb") as f:
            batch = inspect_import(save_source(f), args.path.name, args.kind, args.source,
                                   start=args.start, end=args.end)
        print(json.dumps(batch, ensure_ascii=False, indent=2))
        if batch["errors"]:
            raise SystemExit(1)
    elif args.command == "publish":
        print(f"Release #{publish(args.label, args.batches)}")
    else:
        if not getattr(args, "no_demo", False):
            demo()
        port = getattr(args, "port", 8765)
        with ThreadingHTTPServer(("127.0.0.1", port), Handler) as http:
            print(f"MetroFlow  http://127.0.0.1:{port}", flush=True)
            try:
                http.serve_forever()
            except KeyboardInterrupt:
                pass


if __name__ == "__main__":
    main()
