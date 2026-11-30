import argparse
import csv
import getpass
import hashlib
import heapq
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
    full_day = after == 0 and before == 1440
    cte = ("WITH days AS (SELECT r.day,r.batch,c.workday" + scope + " AND r.kind='station'), "
           "flow AS (SELECT f.* ,d.workday FROM days d JOIN station_flow f ON f.batch=d.batch AND f.day=d.day"
           " WHERE f.minute>=? AND f.minute<?" + (" AND f.station_id=?" if station else "") + ") ")
    flow_args = args + [after, before] + ([station] if station else [])
    if full_day:
        summary_args = args + ([station] if station else [])
        summary_where = " AND f.station_id=?" if station else ""
        trend = rows(db, "WITH days AS (SELECT r.day,r.batch,c.workday" + scope + " AND r.kind='station') "
                    + """SELECT d.day,d.workday,SUM(f.entries) AS entries,SUM(f.exits) AS exits
                         FROM days d JOIN station_daily f ON f.batch=d.batch AND f.day=d.day
                         WHERE 1=1""" + summary_where
                    + " GROUP BY d.day,d.workday ORDER BY d.day", summary_args)
    else:
        trend = rows(db, cte + """SELECT day,workday,SUM(entries) AS entries,SUM(exits) AS exits
                                   FROM flow GROUP BY day,workday ORDER BY day""", flow_args)
    profile = rows(db, cte + """SELECT minute,SUM(entries) AS entries,SUM(exits) AS exits
                                 FROM flow GROUP BY minute ORDER BY minute""", flow_args)
    if full_day:
        ranking = rows(db, "WITH days AS (SELECT r.day,r.batch,c.workday" + scope + " AND r.kind='station') "
                       + """SELECT s.id,s.name,SUM(f.entries) AS entries,SUM(f.exits) AS exits
                            FROM days d JOIN station_daily f ON f.batch=d.batch AND f.day=d.day
                            JOIN station s ON f.station_id=s.id WHERE 1=1""" + summary_where
                       + " GROUP BY s.id ORDER BY SUM(f.entries+f.exits) DESC,s.id LIMIT 20",
                       summary_args)
    else:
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
        od_scope = db.execute(
            "SELECT MIN(day),MAX(day) FROM release_day WHERE release_id=? AND kind='od'",
            (release_id,),
        ).fetchone()
        full_release = (full_day and station == 0 and day_type == "all"
                        and params.get("exclude") != "1" and od_scope[0] == start
                        and od_scope[1] == end)
        if full_release:
            od = rows(db, """SELECT a.name AS origin,b.name AS destination,p.trips
                             FROM release_od_pair p
                             JOIN station a ON a.id=p.origin JOIN station b ON b.id=p.destination
                             WHERE p.release_id=? AND p.trips>0
                             ORDER BY p.trips DESC,p.origin,p.destination LIMIT 20""", (release_id,))
        else:
            od_args = list(args)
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


PEAK_PERIODS = (
    ("morning", "早高峰", 420, 540),
    ("evening", "晚高峰", 1020, 1140),
)


def peak_analysis(db, params):
    release_id = int(params["version"])
    start, end = normalize_day(params["start"]), normalize_day(params["end"])
    if end < start or (date.fromisoformat(end) - date.fromisoformat(start)).days > 366:
        raise ValueError("日期范围无效，日期范围最多 367 天")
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
    release_scope = db.execute(
        "SELECT MIN(day),MAX(day) FROM release_day WHERE release_id=? AND kind='od'",
        (release_id,),
    ).fetchone()
    use_release_summary = (
        day_type == "all"
        and station == 0
        and params.get("exclude") != "1"
        and release_scope[0] == start
        and release_scope[1] == end
    )
    station_names = dict(db.execute("SELECT id,name FROM station"))
    periods = []

    for key, label, default_after, default_before in PEAK_PERIODS:
        after = minute_of(params.get(f"{key}_after", f"{default_after // 60:02d}:{default_after % 60:02d}"))
        before = minute_of(params.get(f"{key}_before", f"{default_before // 60:02d}:{default_before % 60:02d}"), end=True)
        if before <= after:
            raise ValueError(f"{label}的开始时刻必须早于截止时刻")
        summary_eligible = use_release_summary and after == default_after and before == default_before
        if summary_eligible:
            directional = rows(
                db,
                "SELECT origin,destination,trips FROM release_peak_flow "
                "WHERE release_id=? AND period=? AND trips>0",
                (release_id, key),
            )
            source = "summary"
        elif after == default_after and before == default_before:
            station_filter = " AND (f.origin=? OR f.destination=?)" if station else ""
            daily_args = list(args) + [key] + ([station, station] if station else [])
            directional = rows(
                db,
                "WITH days AS (SELECT r.day,r.batch" + scope + " AND r.kind='od') "
                "SELECT f.origin,f.destination,SUM(f.trips) AS trips "
                "FROM days d JOIN peak_daily f ON f.batch=d.batch AND f.day=d.day "
                "WHERE f.period=?" + station_filter +
                " GROUP BY f.origin,f.destination HAVING SUM(f.trips)>0",
                daily_args,
            )
            source = "daily"
        else:
            where = " AND f.minute>=? AND f.minute<?"
            query_args = list(args) + [after, before]
            if station:
                where += " AND (f.origin=? OR f.destination=?)"
                query_args.extend([station, station])
            directional = rows(
                db,
                "WITH days AS (SELECT r.day,r.batch" + scope + " AND r.kind='od') "
                "SELECT f.origin,f.destination,SUM(f.trips) AS trips "
                "FROM days d JOIN od_flow f ON f.batch=d.batch AND f.day=d.day "
                "WHERE 1=1" + where + " GROUP BY f.origin,f.destination HAVING SUM(f.trips)>0",
                query_args,
            )
            source = "detail"

        pair_data = {}
        station_totals = {}
        total_trips = 0
        for flow in directional:
            origin, destination, trips = flow["origin"], flow["destination"], flow["trips"]
            total_trips += trips
            station_totals.setdefault(origin, [0, 0])[1] += trips
            station_totals.setdefault(destination, [0, 0])[0] += trips
            if origin == destination:
                continue
            a, b = sorted((origin, destination))
            pair = pair_data.setdefault((a, b), {"a": a, "b": b, "forward": 0, "reverse": 0})
            pair["forward" if origin == a else "reverse"] += trips

        pairs = []
        for pair in pair_data.values():
            pairs.append({
                "a_id": pair["a"],
                "a_name": station_names.get(pair["a"], str(pair["a"])),
                "b_id": pair["b"],
                "b_name": station_names.get(pair["b"], str(pair["b"])),
                "forward": pair["forward"],
                "reverse": pair["reverse"],
                "total": pair["forward"] + pair["reverse"],
                "imbalance": abs(pair["forward"] - pair["reverse"]),
            })
        total_pairs = sorted(pairs, key=lambda r: (-r["total"], -r["imbalance"], r["a_id"], r["b_id"]))
        imbalanced = sorted((r for r in pairs if r["total"] > 0),
                            key=lambda r: (-r["imbalance"], -r["total"], r["a_id"], r["b_id"]))
        nets = [
            {
                "id": station_id,
                "name": station_names.get(station_id, str(station_id)),
                "inbound": flows[0],
                "outbound": flows[1],
                "net": flows[0] - flows[1],
            }
            for station_id, flows in station_totals.items()
        ]
        net_in = sorted((r for r in nets if r["net"] > 0),
                        key=lambda r: (-r["net"], r["id"]))[:10]
        net_out = sorted((r for r in nets if r["net"] < 0),
                         key=lambda r: (r["net"], r["id"]))[:10]
        periods.append({
            "key": key,
            "label": label,
            "start": f"{after // 60:02d}:{after % 60:02d}",
            "end": f"{before // 60:02d}:{before % 60:02d}",
            "source": source,
            "total_trips": total_trips,
            "station_count": len(nets),
            "pair_count": len(pairs),
            "top_pairs": total_pairs[:20],
            "imbalanced_pairs": imbalanced[:20],
            "net_in": net_in,
            "net_out": net_out,
        })
    return {"release_id": release_id, "periods": periods}


def heatmap_analysis(db, params):
    release_id = int(params["version"])
    start, end = normalize_day(params["start"]), normalize_day(params["end"])
    if end < start or (date.fromisoformat(end) - date.fromisoformat(start)).days > 366:
        raise ValueError("日期范围无效，日期范围最多 367 天")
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
    release_scope = db.execute(
        "SELECT MIN(day),MAX(day) FROM release_day WHERE release_id=? AND kind='od'",
        (release_id,),
    ).fetchone()
    use_release_summary = (
        day_type == "all"
        and station == 0
        and params.get("exclude") != "1"
        and release_scope[0] == start
        and release_scope[1] == end
    )
    station_names = dict(db.execute("SELECT id,name FROM station"))
    station_volume = {station_id: 0 for station_id in station_names}
    period_data = []

    for key, label, default_after, default_before in PEAK_PERIODS:
        after_text = params.get(f"{key}_after", f"{default_after // 60:02d}:{default_after % 60:02d}")
        before_text = params.get(f"{key}_before", f"{default_before // 60:02d}:{default_before % 60:02d}")
        after = minute_of(after_text)
        before = minute_of(before_text, end=True)
        if before <= after:
            raise ValueError(f"{label}的开始时刻必须早于截止时刻")
        summary_eligible = use_release_summary and after == default_after and before == default_before
        if summary_eligible:
            directional = rows(
                db,
                "SELECT origin,destination,trips FROM release_peak_flow "
                "WHERE release_id=? AND period=? AND trips>0",
                (release_id, key),
            )
            source = "summary"
        elif after == default_after and before == default_before:
            station_filter = " AND (f.origin=? OR f.destination=?)" if station else ""
            daily_args = list(args) + [key] + ([station, station] if station else [])
            directional = rows(
                db,
                "WITH days AS (SELECT r.day,r.batch" + scope + " AND r.kind='od') "
                "SELECT f.origin,f.destination,SUM(f.trips) AS trips "
                "FROM days d JOIN peak_daily f ON f.batch=d.batch AND f.day=d.day "
                "WHERE f.period=?" + station_filter +
                " GROUP BY f.origin,f.destination HAVING SUM(f.trips)>0",
                daily_args,
            )
            source = "daily"
        else:
            station_filter = " AND (f.origin=? OR f.destination=?)" if station else ""
            detail_args = list(args) + [after, before] + ([station, station] if station else [])
            directional = rows(
                db,
                "WITH days AS (SELECT r.day,r.batch" + scope + " AND r.kind='od') "
                "SELECT f.origin,f.destination,SUM(f.trips) AS trips "
                "FROM days d JOIN od_flow f ON f.batch=d.batch AND f.day=d.day "
                "WHERE f.minute>=? AND f.minute<?" + station_filter +
                " GROUP BY f.origin,f.destination HAVING SUM(f.trips)>0",
                detail_args,
            )
            source = "detail"

        total_trips = 0
        max_trips = 0
        matrix = []
        for flow in directional:
            origin, destination, trips = flow["origin"], flow["destination"], flow["trips"]
            total_trips += trips
            max_trips = max(max_trips, trips)
            station_volume[origin] += trips
            station_volume[destination] += trips
            matrix.append([origin, destination, trips])
        period_data.append({
            "key": key,
            "label": label,
            "start": after_text,
            "end": before_text,
            "source": source,
            "total_trips": total_trips,
            "max_trips": max_trips,
            "nonzero_cells": len(matrix),
            "matrix": matrix,
        })

    ordered_ids = sorted(station_names, key=lambda station_id: (-station_volume[station_id], station_id))
    station_index = {station_id: index for index, station_id in enumerate(ordered_ids)}
    stations = [
        {"id": station_id, "name": station_names[station_id], "volume": station_volume[station_id]}
        for station_id in ordered_ids
    ]
    for period in period_data:
        period["matrix"] = [
            [station_index[origin], station_index[destination], trips]
            for origin, destination, trips in period["matrix"]
        ]
    return {"release_id": release_id, "stations": stations, "periods": period_data}


def catalog(db):
    lines = rows(db, """SELECT l.id,l.name,l.color,COUNT(sl.station_id) AS station_count
                         FROM metro_line l LEFT JOIN station_line sl ON sl.line_id=l.id
                         GROUP BY l.id ORDER BY l.id""")
    assignments = rows(db, """SELECT sl.station_id,sl.line_id,sl.station_order,s.name
                              FROM station_line sl JOIN station s ON s.id=sl.station_id
                              ORDER BY sl.line_id,sl.station_order""")
    memberships = {}
    for item in assignments:
        memberships.setdefault(item["station_id"], []).append(item["line_id"])
    station_names = dict(db.execute("SELECT id,name FROM station"))
    transfer_stations = [
        {"id": station_id, "name": station_names[station_id], "lines": sorted(lines)}
        for station_id, lines in memberships.items() if len(lines) > 1
    ]
    transfer_stations.sort(key=lambda item: (-len(item["lines"]), item["name"]))
    return {
        "stations": rows(db, "SELECT * FROM station ORDER BY name,id"),
        "edges": rows(db, "SELECT * FROM edge ORDER BY a,b"),
        "lines": lines,
        "station_lines": assignments,
        "transfer_stations": transfer_stations,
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


def route_analysis(db, params):
    source, target = int(params["from"]), int(params["to"])
    station_names = dict(db.execute("SELECT id,name FROM station"))
    if source not in station_names or target not in station_names:
        raise ValueError("起点或终点不存在")
    line_meta = {
        row["id"]: {"name": row["name"], "color": row["color"]}
        for row in db.execute("SELECT id,name,color FROM metro_line")
    }
    line_stations = {}
    for row in db.execute(
        "SELECT line_id,station_id,station_order FROM station_line ORDER BY line_id,station_order"
    ):
        line_stations.setdefault(row["line_id"], []).append(row["station_id"])
    adjacency = {}
    for line_id, stations in line_stations.items():
        for a, b in zip(stations, stations[1:]):
            adjacency.setdefault(a, []).append((b, line_id))
            adjacency.setdefault(b, []).append((a, line_id))
    station_lines = {}
    for station_id, line_id in db.execute("SELECT station_id,line_id FROM station_line"):
        station_lines.setdefault(station_id, []).append(line_id)
    if source == target:
        return {"from": source, "to": target, "hops": 0, "transfers": 0,
                "stations": [{"id": source, "name": station_names[source]}], "legs": []}

    queue = []
    distance = {}
    parent = {}
    for line_id in station_lines.get(source, []):
        state = (source, line_id)
        distance[state] = (0, 0)
        heapq.heappush(queue, (0, 0, source, line_id))
    best = None
    while queue:
        transfers, hops, station_id, line_id = heapq.heappop(queue)
        state = (station_id, line_id)
        if distance.get(state) != (transfers, hops):
            continue
        if station_id == target:
            best = state
            break
        for neighbor, edge_line in adjacency.get(station_id, []):
            if edge_line != line_id:
                continue
            next_state = (neighbor, line_id)
            cost = (transfers, hops + 1)
            if cost < distance.get(next_state, (10**9, 10**9)):
                distance[next_state] = cost
                parent[next_state] = state
                heapq.heappush(queue, (cost[0], cost[1], neighbor, line_id))
        for other_line in station_lines.get(station_id, []):
            if other_line == line_id:
                continue
            next_state = (station_id, other_line)
            cost = (transfers + 1, hops)
            if cost < distance.get(next_state, (10**9, 10**9)):
                distance[next_state] = cost
                parent[next_state] = state
                heapq.heappush(queue, (cost[0], cost[1], station_id, other_line))
    if best is None:
        raise ValueError("两个车站之间不存在可通行路径")

    states = [best]
    while states[-1] in parent:
        states.append(parent[states[-1]])
    states.reverse()
    legs = []
    current_line = states[0][1]
    segment_stations = [states[0][0]]
    for previous, current in zip(states, states[1:]):
        if current[1] != previous[1]:
            legs.append({
                "line_id": current_line,
                "line_name": line_meta[current_line]["name"],
                "color": line_meta[current_line]["color"],
                "stations": [{"id": station_id, "name": station_names[station_id]}
                             for station_id in segment_stations],
            })
            current_line = current[1]
            segment_stations = [previous[0]]
        if current[0] != segment_stations[-1]:
            segment_stations.append(current[0])
    legs.append({
        "line_id": current_line,
        "line_name": line_meta[current_line]["name"],
        "color": line_meta[current_line]["color"],
        "stations": [{"id": station_id, "name": station_names[station_id]}
                     for station_id in segment_stations],
    })
    return {
        "from": source,
        "to": target,
        "hops": distance[best][1],
        "transfers": distance[best][0],
        "stations": [
            {"id": station_id, "name": station_names[station_id]}
            for station_id in dict.fromkeys(state[0] for state in states)
        ],
        "legs": legs,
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
    username = input("管理员用户名（默认 admin）: ").strip() or "admin"
    password = getpass.getpass("设置管理员密码（至少 10 个字符）: ")
    if len(password) < 10 or getpass.getpass("再次输入: ") != password:
        raise ValueError("密码太短或两次输入不一致")
    salt = secrets.token_hex(16)
    with connect() as db:
        db.execute(
            """INSERT INTO app_user(username,password,role,active) VALUES(?,?,'admin',1)
               ON CONFLICT(username) DO UPDATE SET
                 password=excluded.password,role='admin',active=1""",
            (username, salt + ":" + password_hash(password, salt)),
        )
        db.execute("DELETE FROM session")
    print(f"管理员 {username} 已设置。")


ROLE_CAPABILITIES = {
    "admin": {"import", "publish", "network", "users"},
    "operator": {"import", "network"},
    "reviewer": {"publish"},
}


def user_payload(user):
    return {
        "id": user["id"],
        "username": user["username"],
        "role": user["role"],
        "active": user["active"],
        "capabilities": sorted(ROLE_CAPABILITIES[user["role"]]),
    }


def manage_users(db, data):
    action = data.get("action", "create")
    if action == "create":
        username = data.get("username", "").strip()
        password = data.get("password", "")
        role = data.get("role")
        if not 3 <= len(username) <= 40 or role not in ROLE_CAPABILITIES:
            raise ValueError("用户名长度应为 3 至 40，角色应为 admin、operator 或 reviewer")
        if len(password) < 10:
            raise ValueError("密码至少 10 个字符")
        salt = secrets.token_hex(16)
        db.execute(
            "INSERT INTO app_user(username,password,role,active) VALUES(?,?,?,1)",
            (username, salt + ":" + password_hash(password, salt), role),
        )
    elif action == "set_active":
        user_id, active = int(data["id"]), int(bool(data.get("active")))
        target = db.execute("SELECT id,role FROM app_user WHERE id=?", (user_id,)).fetchone()
        if target is None:
            raise ValueError("用户不存在")
        if target["role"] == "admin" and not active:
            admins = db.execute(
                "SELECT count(*) FROM app_user WHERE role='admin' AND active=1"
            ).fetchone()[0]
            if admins <= 1:
                raise ValueError("不能停用最后一个管理员")
        db.execute("UPDATE app_user SET active=? WHERE id=?", (active, user_id))
        if not active:
            db.execute("DELETE FROM session WHERE user_id=?", (user_id,))
    elif action == "reset_password":
        user_id, password = int(data["id"]), data.get("password", "")
        if len(password) < 10:
            raise ValueError("密码至少 10 个字符")
        salt = secrets.token_hex(16)
        db.execute(
            "UPDATE app_user SET password=? WHERE id=?",
            (salt + ":" + password_hash(password, salt), user_id),
        )
        db.execute("DELETE FROM session WHERE user_id=?", (user_id,))
    else:
        raise ValueError("未知用户操作")


def list_users(db):
    return [
        user_payload(row)
        for row in db.execute("SELECT id,username,role,active FROM app_user ORDER BY id")
    ]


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

    def current_user(self, db):
        return db.execute(
            """SELECT u.id,u.username,u.role,u.active
               FROM session s JOIN app_user u ON u.id=s.user_id
               WHERE s.token=? AND s.expires>? AND u.active=1""",
            (self.token(), int(time.time())),
        ).fetchone()

    def authenticated(self, db):
        return self.current_user(db) is not None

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
                    user = self.current_user(db)
                    if user is None:
                        return self.respond({"error": "请先登录"}, 401)
                    return self.mutate(db, route, params, user)
                db.execute("BEGIN")
                if route in self.STATIC:
                    name, media = self.STATIC[route]
                    return self.respond((ROOT / "static" / name).read_bytes(), media=media)
                if route == "/api/catalog":
                    return self.respond(catalog(db))
                if route == "/api/query":
                    return self.respond(dashboard(db, params))
                if route == "/api/peak":
                    return self.respond(peak_analysis(db, params))
                if route == "/api/heatmap":
                    return self.respond(heatmap_analysis(db, params))
                if route == "/api/route":
                    return self.respond(route_analysis(db, params))
                if route == "/api/session":
                    user = self.current_user(db)
                    return self.respond({
                        "admin": bool(user and user["role"] == "admin"),
                        "configured": bool(db.execute(
                            "SELECT 1 FROM app_user WHERE role='admin' AND active=1 LIMIT 1"
                        ).fetchone()),
                        "user": user_payload(user) if user else None,
                    })
                if route == "/api/users":
                    user = self.current_user(db)
                    if user is None:
                        return self.respond({"error": "请先登录"}, 401)
                    if user["role"] != "admin":
                        return self.respond({"error": "只有管理员可以查看用户"}, 403)
                    return self.respond({"users": list_users(db)})
                if route == "/api/batches":
                    if not self.current_user(db):
                        return self.respond({"error": "请先登录"}, 401)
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
        data = self.read_json()
        username, password = data.get("username", "admin").strip(), data["password"]
        entry = db.execute(
            "SELECT id,username,password,role,active FROM app_user WHERE username=?",
            (username,),
        ).fetchone()
        if entry is None:
            return self.respond({"error": "用户名或密码错误"}, 401)
        salt, expected = entry["password"].split(":")
        if not entry["active"] or not hmac.compare_digest(password_hash(password, salt), expected):
            return self.respond({"error": "用户名或密码错误"}, 401)
        token = secrets.token_urlsafe(32)
        db.execute("DELETE FROM session WHERE expires<=?", (int(time.time()),))
        db.execute(
            "INSERT INTO session(token,user_id,expires) VALUES(?,?,?)",
            (hashlib.sha256(token.encode()).hexdigest(), entry["id"], int(time.time()) + 28800),
        )
        db.commit()
        self.respond(
            {"admin": entry["role"] == "admin", "user": user_payload(entry)},
            headers=[("Set-Cookie", f"metro_session={token}; Path=/; Max-Age=28800; HttpOnly; SameSite=Strict")],
        )

    def mutate(self, db, route, params, user):
        if route == "/api/logout":
            db.execute("DELETE FROM session WHERE token=?", (self.token(),))
            db.commit()
            return self.respond({"admin": False, "user": None},
                                headers=[("Set-Cookie", "metro_session=; Path=/; Max-Age=0; HttpOnly; SameSite=Strict")])
        capabilities = ROLE_CAPABILITIES[user["role"]]
        if route == "/api/users":
            if "users" not in capabilities:
                return self.respond({"error": "只有管理员可以维护用户"}, 403)
            manage_users(db, self.read_json())
            return self.respond({"users": list_users(db)})
        if route == "/api/import":
            if "import" not in capabilities:
                return self.respond({"error": "当前角色没有导入权限"}, 403)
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
            if "publish" not in capabilities:
                return self.respond({"error": "当前角色没有发布权限"}, 403)
            data = self.read_json()
            return self.respond({"version": publish(data["label"], [int(i) for i in data["batches"]])})
        if route == "/api/network":
            if "network" not in capabilities:
                return self.respond({"error": "当前角色没有线网维护权限"}, 403)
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
