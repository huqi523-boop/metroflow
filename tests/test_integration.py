import ast
import csv
import io
import json
import os
import secrets
import sys
import tempfile
import threading
import unittest
from http.cookiejar import CookieJar
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import HTTPCookieProcessor, Request, build_opener
from unittest.mock import patch

from psycopg import ClientCursor


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import app as webapp
import database


STATION_CSV = """date,start_time,station_id,entries,exits
2017-05-15,06:00,112,100,80
2017-05-15,06:10,112,120,90
2017-05-15,06:00,113,70,60
2017-05-15,07:00,112,300,100
2017-05-15,07:10,112,200,50
2017-05-15,07:00,113,20,250
2017-05-15,07:10,113,10,150
2017-05-15,17:00,112,400,80
2017-05-15,17:10,112,300,60
2017-05-15,17:00,113,10,300
"""

OD_CSV = """date,start_time,origin_id,destination_id,trips
2017-05-15,06:00,112,113,10
2017-05-15,06:10,112,113,12
2017-05-15,07:00,112,113,100
2017-05-15,07:10,112,113,30
2017-05-15,07:00,113,112,20
2017-05-15,07:10,113,112,10
2017-05-15,17:00,112,113,40
2017-05-15,17:10,112,113,20
2017-05-15,17:00,113,112,25
2017-05-15,17:10,113,112,5
"""

INVALID_STATION_CSV = """date,start_time,station_id,entries,exits
2017-05-15,06:00,112,-1,80
"""

OVERLAP_STATION_CSV = """date,start_time,station_id,entries,exits
2017-05-15,07:00,114,55,45
"""


class QuietHandler(webapp.Handler):
    def log_message(self, format, *args):
        pass


@unittest.skipUnless(
    os.environ.get("METROFLOW_DB_HOST") in {"localhost", "127.0.0.1", "::1"}
    and os.environ.get("METROFLOW_DB_NAME") == "metroflow_test",
    "requires a disposable local PostgreSQL database named metroflow_test",
)
class IntegrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        state = tempfile.TemporaryDirectory(prefix="metroflow-tests-")
        cls.addClassCleanup(state.cleanup)
        state_patch = patch.object(database, "STATE", Path(state.name))
        state_patch.start()
        cls.addClassCleanup(state_patch.stop)
        with database.connect() as db:
            if db.execute("SELECT 1 FROM pg_catalog.pg_tables WHERE schemaname='public' LIMIT 1").fetchone():
                raise unittest.SkipTest("metroflow_test must be empty")
            db.commit()
            with ClientCursor(db.connection) as cursor:
                cursor.execute((ROOT / "postgres/A/01_schema.sql").read_text(encoding="utf-8"))
            with (ROOT / "data/stationInfo.csv").open(encoding="utf-8-sig", newline="") as handle:
                stations = list(csv.DictReader(handle))
            ids = {int(row["stationID"]) for row in stations}
            edges = {tuple(sorted((int(row["stationID"]), int(other))))
                     for row in stations for other in ast.literal_eval(row["neighbour"])
                     if int(other) in ids and int(other) != int(row["stationID"])}
            db.executemany("INSERT INTO station VALUES(?,?,?,?)",
                           [(int(row["stationID"]), row["name"], float(row["lon"]), float(row["lat"]))
                            for row in stations])
            db.executemany("INSERT INTO edge VALUES(?,?)", sorted(edges))
            with (ROOT / "data/workday_calendar.csv").open(encoding="utf-8-sig", newline="") as handle:
                db.executemany("INSERT INTO calendar VALUES(?,?)",
                               [(row["date"], int(row["isWorday"])) for row in csv.DictReader(handle)])
            db.executemany("INSERT INTO metro_line VALUES(?,?,?)",
                           [(line_id, name, color) for line_id, (name, color) in LINE_META.items()])
            with (ROOT / "data/station_lines_2017.csv").open(encoding="utf-8-sig", newline="") as handle:
                db.executemany("INSERT INTO station_line VALUES(?,?,?)",
                               [(int(row["station_id"]), int(row["line_id"]), int(row["station_order"]))
                                for row in csv.DictReader(handle)])
        database.initialize()
        cls.station_batch = cls.import_csv(
            STATION_CSV, "station_valid.csv", "station"
        )
        cls.od_batch = cls.import_csv(OD_CSV, "od_valid.csv", "od")
        cls.invalid_batch = cls.import_csv(
            INVALID_STATION_CSV, "station_invalid.csv", "station"
        )
        cls.overlap_batch = cls.import_csv(
            OVERLAP_STATION_CSV, "station_overlap.csv", "station"
        )
        cls.release_id = database.publish(
            "Integration fixture",
            [cls.station_batch["id"], cls.od_batch["id"]],
        )

        cls.password = "Integration-Test-2026"
        salt = secrets.token_hex(16)
        with database.connect() as db:
            db.execute(
                "INSERT INTO app_user(username,password,role,active) VALUES('admin',?,'admin',1)",
                (salt + ":" + webapp.password_hash(cls.password, salt),),
            )

        cls.server = webapp.ThreadingHTTPServer(("127.0.0.1", 0), QuietHandler)
        cls.port = cls.server.server_address[1]
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()

    @classmethod
    def import_csv(cls, text, filename, kind):
        path = database.save_source(io.BytesIO(text.encode("utf-8")))
        return database.inspect_import(
            path,
            filename,
            kind,
            "integration-test",
            start="2017-05-15",
            end="2017-05-15",
        )

    def setUp(self):
        self.jar = CookieJar()
        self.opener = build_opener(HTTPCookieProcessor(self.jar))

    def request(self, path, data=None, raw=None, headers=None, method=None):
        request_headers = dict(headers or {})
        body = raw
        if data is not None:
            body = json.dumps(data).encode("utf-8")
            request_headers["Content-Type"] = "application/json"
        request = Request(
            f"http://127.0.0.1:{self.port}{path}",
            data=body,
            headers=request_headers,
            method=method,
        )
        try:
            with self.opener.open(request, timeout=30) as response:
                return response.status, response.headers, response.read()
        except HTTPError as error:
            try:
                return error.code, error.headers, error.read()
            finally:
                error.close()

    def login(self, username="admin", password=None):
        status, _, body = self.request(
            "/api/login",
            data={"username": username, "password": password or self.password},
            headers={"X-Metro-Request": "1"},
            method="POST",
        )
        self.assertEqual(status, 200, body.decode("utf-8"))

    def test_database_schema_and_seed(self):
        with database.connect() as db:
            table_count = db.execute(
                "SELECT count(*) FROM pg_catalog.pg_tables WHERE schemaname='public'"
            ).fetchone()[0]
            self.assertEqual(table_count, 23)
            self.assertEqual(db.execute("SELECT count(*) FROM station").fetchone()[0], 302)
            self.assertEqual(db.execute("SELECT count(*) FROM edge").fetchone()[0], 349)
            self.assertEqual(db.execute("SELECT count(*) FROM calendar").fetchone()[0], 123)
            self.assertEqual(db.execute("SELECT count(*) FROM metro_line").fetchone()[0], 14)
            self.assertEqual(db.execute("SELECT count(*) FROM station_line").fetchone()[0], 373)
            self.assertEqual(db.execute(
                "SELECT count(*) FROM pg_catalog.pg_constraint "
                "WHERE connamespace='public'::regnamespace AND NOT convalidated"
            ).fetchone()[0], 0)

    def test_derived_summaries_match_fact_totals(self):
        with database.connect() as db:
            self.assertEqual(
                tuple(db.execute("SELECT SUM(entries),SUM(exits) FROM station_daily").fetchone()),
                tuple(db.execute("SELECT SUM(entries),SUM(exits) FROM station_flow").fetchone()),
            )
            self.assertEqual(
                db.execute("SELECT SUM(trips) FROM release_od_pair").fetchone()[0],
                db.execute("SELECT SUM(trips) FROM od_flow").fetchone()[0],
            )
            self.assertEqual(
                db.execute("SELECT SUM(trips) FROM release_peak_flow").fetchone()[0],
                db.execute(
                    "SELECT SUM(trips) FROM od_flow WHERE "
                    "(minute>=420 AND minute<540) OR (minute>=1020 AND minute<1140)"
                ).fetchone()[0],
            )
            self.assertEqual(
                db.execute("SELECT SUM(trips) FROM peak_daily").fetchone()[0],
                db.execute("SELECT SUM(trips) FROM release_peak_flow").fetchone()[0],
            )

    def test_rejected_import_leaves_no_fact_rows(self):
        self.assertEqual(self.invalid_batch["status"], "rejected")
        self.assertEqual(self.invalid_batch["rows"], 0)
        self.assertEqual(self.invalid_batch["errors"], 1)
        self.assertIn("Trip counts must be integers", self.invalid_batch["issues"][0]["message"])
        with database.connect() as db:
            batch_id = self.invalid_batch["id"]
            counts = db.execute(
                "SELECT "
                "(SELECT count(*) FROM station_flow WHERE batch=?),"
                "(SELECT count(*) FROM od_flow WHERE batch=?),"
                "(SELECT count(*) FROM od_daily WHERE batch=?)",
                (batch_id, batch_id, batch_id),
            ).fetchone()
            self.assertEqual(tuple(counts), (0, 0, 0))

    def test_duplicate_http_import_reuses_batch(self):
        self.login()
        status, _, body = self.request(
            "/api/import?kind=station&source=integration-test"
            "&start=2017-05-15&end=2017-05-15",
            raw=STATION_CSV.encode("utf-8"),
            headers={
                "X-Metro-Request": "1",
                "X-Filename": "station_valid.csv",
                "Content-Type": "text/csv",
            },
            method="POST",
        )
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(body)["id"], self.station_batch["id"])

    def test_published_version_query(self):
        status, _, body = self.request(
            f"/api/query?version={self.release_id}"
            "&start=2017-05-15&end=2017-05-15"
            "&after=00:00&before=24:00&type=all&station=0&od=1"
        )
        self.assertEqual(status, 200)
        result = json.loads(body)
        self.assertEqual(len(result["trend"]), 1)
        self.assertEqual(len(result["od"]), 2)
        self.assertEqual(result["od"][0]["trips"], 212)
        self.assertEqual(len(result["lineage"]), 2)

    def test_peak_analysis_summary(self):
        status, _, body = self.request(
            f"/api/peak?version={self.release_id}"
            "&start=2017-05-15&end=2017-05-15&type=all&station=0"
        )
        self.assertEqual(status, 200)
        periods = {period["key"]: period for period in json.loads(body)["periods"]}

        morning = periods["morning"]
        self.assertEqual(morning["source"], "summary")
        self.assertEqual(morning["total_trips"], 160)
        self.assertEqual(morning["pair_count"], 1)
        self.assertEqual(morning["top_pairs"][0]["forward"], 130)
        self.assertEqual(morning["top_pairs"][0]["reverse"], 30)
        self.assertEqual(morning["net_in"][0]["id"], 113)
        self.assertEqual(morning["net_in"][0]["net"], 100)

        evening = periods["evening"]
        self.assertEqual(evening["source"], "summary")
        self.assertEqual(evening["total_trips"], 90)
        self.assertEqual(evening["top_pairs"][0]["forward"], 60)
        self.assertEqual(evening["top_pairs"][0]["reverse"], 30)

        status, _, body = self.request(
            f"/api/peak?version={self.release_id}"
            "&start=2017-05-15&end=2017-05-15&type=work&station=0"
            "&morning_after=07:00&morning_before=07:20"
        )
        self.assertEqual(status, 200)
        custom = json.loads(body)["periods"][0]
        self.assertEqual(custom["source"], "detail")
        self.assertEqual(custom["total_trips"], 160)

        status, _, body = self.request(
            f"/api/peak?version={self.release_id}"
            "&start=2017-05-15&end=2017-05-15&type=work&station=0"
        )
        self.assertEqual(status, 200)
        workday = json.loads(body)["periods"][0]
        self.assertEqual(workday["source"], "daily")
        self.assertEqual(workday["total_trips"], 160)

    def test_heatmap_sparse_matrix(self):
        status, _, body = self.request(
            f"/api/heatmap?version={self.release_id}"
            "&start=2017-05-15&end=2017-05-15&type=all&station=0"
        )
        self.assertEqual(status, 200)
        result = json.loads(body)
        self.assertEqual(len(result["stations"]), 302)
        periods = {period["key"]: period for period in result["periods"]}
        morning = periods["morning"]
        self.assertEqual(morning["source"], "summary")
        self.assertEqual(morning["total_trips"], 160)
        self.assertEqual(morning["nonzero_cells"], 2)
        indexes = {station["id"]: index for index, station in enumerate(result["stations"])}
        cells = {(origin, destination): trips
                 for origin, destination, trips in morning["matrix"]}
        self.assertEqual(cells[(indexes[112], indexes[113])], 130)
        self.assertEqual(cells[(indexes[113], indexes[112])], 30)

        status, _, body = self.request(
            f"/api/heatmap?version={self.release_id}"
            "&start=2017-05-15&end=2017-05-15&type=all&station=0"
            "&morning_after=07:00&morning_before=07:20"
        )
        self.assertEqual(status, 200)
        custom = json.loads(body)["periods"][0]
        self.assertEqual(custom["source"], "detail")
        self.assertEqual(custom["total_trips"], 160)

    def test_station_and_time_filters(self):
        status, _, body = self.request(
            f"/api/query?version={self.release_id}"
            "&start=2017-05-15&end=2017-05-15"
            "&after=06:00&before=06:20&type=all&station=112&od=0"
        )
        self.assertEqual(status, 200)
        result = json.loads(body)
        self.assertEqual(result["trend"][0]["entries"], 220)
        self.assertEqual(result["trend"][0]["exits"], 170)
        self.assertEqual(len(result["ranking"]), 1)
        self.assertEqual(result["ranking"][0]["id"], 112)
        self.assertEqual(result["od"], [])

        status, _, body = self.request(
            f"/api/query?version={self.release_id}"
            "&start=2017-05-15&end=2017-05-15"
            "&after=00:00&before=24:00&type=off&station=0&od=0"
        )
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(body)["trend"], [])

    def test_overlap_publish_rolls_back(self):
        with database.connect() as db:
            before = db.execute("SELECT count(*) FROM release").fetchone()[0]
        with self.assertRaisesRegex(ValueError, "overlap on dates"):
            database.publish(
                "Overlap must fail",
                [self.station_batch["id"], self.overlap_batch["id"]],
            )
        with database.connect() as db:
            after = db.execute("SELECT count(*) FROM release").fetchone()[0]
        self.assertEqual(before, after)

    def test_authentication_and_protected_batches(self):
        status, _, body = self.request("/api/batches")
        self.assertEqual(status, 401)
        self.assertEqual(json.loads(body)["error"], "Sign in to continue")

        status, _, body = self.request(
            "/api/login",
            data={"password": "wrong"},
            headers={"X-Metro-Request": "1"},
            method="POST",
        )
        self.assertEqual(status, 401)
        self.assertEqual(json.loads(body)["error"], "Incorrect username or password")

        self.login()
        status, _, body = self.request("/api/session")
        self.assertEqual(status, 200)
        self.assertTrue(json.loads(body)["admin"])

        status, _, body = self.request("/api/batches")
        self.assertEqual(status, 200)
        self.assertEqual(len(json.loads(body)["batches"]), 4)

        status, _, body = self.request(
            "/api/logout",
            data={},
            headers={"X-Metro-Request": "1"},
            method="POST",
        )
        self.assertEqual(status, 200)
        self.assertFalse(json.loads(body)["admin"])
        self.assertIsNone(json.loads(body)["user"])

        status, _, _ = self.request("/api/batches")
        self.assertEqual(status, 401)

    def test_role_permissions(self):
        self.login()
        for username, role in (("operator1", "operator"), ("reviewer1", "reviewer")):
            status, _, body = self.request(
                "/api/users",
                data={"username": username, "password": "Role-Test-2026", "role": role},
                headers={"X-Metro-Request": "1"},
                method="POST",
            )
            self.assertEqual(status, 200, body.decode("utf-8"))
        self.request("/api/logout", data={}, headers={"X-Metro-Request": "1"}, method="POST")

        self.login("operator1", "Role-Test-2026")
        status, _, body = self.request("/api/session")
        self.assertEqual(json.loads(body)["user"]["role"], "operator")
        status, _, _ = self.request(
            "/api/publish", data={"label": "blocked", "batches": [1]},
            headers={"X-Metro-Request": "1"}, method="POST",
        )
        self.assertEqual(status, 403)
        self.request("/api/logout", data={}, headers={"X-Metro-Request": "1"}, method="POST")

        self.login("reviewer1", "Role-Test-2026")
        status, _, _ = self.request(
            "/api/import?kind=station&source=test", raw=b"x",
            headers={"X-Metro-Request": "1", "X-Filename": "x.csv"},
            method="POST",
        )
        self.assertEqual(status, 403)
        status, _, _ = self.request("/api/users")
        self.assertEqual(status, 403)

    def test_static_application_contract(self):
        for path in ("/", "/app.js", "/style.css"):
            status, _, body = self.request(path)
            self.assertEqual(status, 200)
            self.assertTrue(body)

        status, _, body = self.request("/")
        html = body.decode("utf-8")
        for tab in ("overview", "stations", "od", "network", "versions", "admin"):
            self.assertIn(f'data-tab="{tab}"', html)

    def test_line_catalog_and_transfer_route(self):
        status, _, body = self.request("/api/catalog")
        self.assertEqual(status, 200)
        catalog = json.loads(body)
        self.assertEqual(len(catalog["lines"]), 14)
        self.assertEqual(len(catalog["station_lines"]), 373)
        self.assertEqual(len(catalog["transfer_stations"]), 55)

        status, _, body = self.request("/api/route?from=112&to=2035")
        self.assertEqual(status, 200)
        route = json.loads(body)
        self.assertEqual(route["transfers"], 0)
        self.assertEqual([leg["line_id"] for leg in route["legs"]], [1])

        status, _, body = self.request("/api/route?from=112&to=263")
        self.assertEqual(status, 200)
        route = json.loads(body)
        self.assertEqual(route["transfers"], 1)
        self.assertEqual([leg["line_id"] for leg in route["legs"]], [1, 2])

        status, _, _ = self.request("/api/route?from=9999&to=112")
        self.assertEqual(status, 400)

    def test_csv_templates(self):
        for kind, expected_header in (
            ("station", b"date,start_time,station_id,entries,exits"),
            ("od", b"date,start_time,origin_id,destination_id,trips"),
        ):
            status, headers, body = self.request(f"/api/template?kind={kind}")
            self.assertEqual(status, 200)
            self.assertTrue(body.startswith(expected_header))
            self.assertIn("text/csv", headers.get_content_type())


LINE_META = {
    1: ("1号线", "#e4002b"), 2: ("2号线", "#97d700"), 3: ("3号线", "#ffd100"),
    4: ("4号线", "#5f259f"), 5: ("5号线", "#a05eb5"), 6: ("6号线", "#d22630"),
    7: ("7号线", "#ff6900"), 8: ("8号线", "#009fdf"), 9: ("9号线", "#71c5e8"),
    10: ("10号线", "#c1a7e2"), 11: ("11号线", "#76232f"), 12: ("12号线", "#007b5f"),
    13: ("13号线", "#ef95cf"), 16: ("16号线", "#98d600"),
}


if __name__ == "__main__":
    unittest.main(verbosity=2)
