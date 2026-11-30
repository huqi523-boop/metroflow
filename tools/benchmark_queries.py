import argparse
import json
import os
import sys
import time
from pathlib import Path
from statistics import median


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def percentile(values, fraction):
    ordered = sorted(values)
    index = min(len(ordered) - 1, round((len(ordered) - 1) * fraction))
    return ordered[index]


def main():
    parser = argparse.ArgumentParser(description="Benchmark MetroFlow dashboard queries")
    parser.add_argument(
        "--state",
        type=Path,
        default=Path(os.environ.get("METROFLOW_STATE", r"D:\projects\5003\runtime\formal")),
        help="MetroFlow state directory containing metroflow.sqlite3",
    )
    parser.add_argument("--runs", type=int, default=3, help="Runs per scenario")
    parser.add_argument("--version", type=int, default=1, help="Released version ID")
    args = parser.parse_args()
    if args.runs < 1:
        parser.error("--runs must be at least 1")

    os.environ["METROFLOW_STATE"] = str(args.state.resolve())
    import app
    import database

    scenarios = (
        ("single_day", "2017-05-31", "2017-05-31"),
        ("seven_days", "2017-05-15", "2017-05-21"),
        ("full_period", "2017-05-01", "2017-08-31"),
    )
    results = []
    with database.connect() as db:
        for name, start, end in scenarios:
            params = {
                "version": str(args.version),
                "start": start,
                "end": end,
                "after": "00:00",
                "before": "24:00",
                "type": "all",
                "station": "0",
                "od": "1",
            }
            timings = []
            peak_timings = []
            heatmap_timings = []
            data = None
            peak = None
            heatmap = None
            for _ in range(args.runs):
                started = time.perf_counter()
                data = app.dashboard(db, params)
                timings.append(time.perf_counter() - started)
                started = time.perf_counter()
                peak = app.peak_analysis(db, params)
                peak_timings.append(time.perf_counter() - started)
                started = time.perf_counter()
                heatmap = app.heatmap_analysis(db, params)
                heatmap_timings.append(time.perf_counter() - started)
            results.append(
                {
                    "scenario": name,
                    "start": start,
                    "end": end,
                    "runs": args.runs,
                    "min_seconds": round(min(timings), 3),
                    "median_seconds": round(median(timings), 3),
                    "p95_seconds": round(percentile(timings, 0.95), 3),
                    "max_seconds": round(max(timings), 3),
                    "trend_days": len(data["trend"]),
                    "profile_points": len(data["profile"]),
                    "ranking_rows": len(data["ranking"]),
                    "od_rows": len(data["od"]),
                    "peak_min_seconds": round(min(peak_timings), 3),
                    "peak_median_seconds": round(median(peak_timings), 3),
                    "peak_p95_seconds": round(percentile(peak_timings, 0.95), 3),
                    "peak_max_seconds": round(max(peak_timings), 3),
                    "heatmap_min_seconds": round(min(heatmap_timings), 3),
                    "heatmap_median_seconds": round(median(heatmap_timings), 3),
                    "heatmap_p95_seconds": round(percentile(heatmap_timings, 0.95), 3),
                    "heatmap_max_seconds": round(max(heatmap_timings), 3),
                    "heatmap_cells": {
                        item["key"]: item["nonzero_cells"] for item in heatmap["periods"]
                    },
                    "peak_periods": [
                        {
                            "key": item["key"],
                            "total_trips": item["total_trips"],
                            "pair_count": item["pair_count"],
                        }
                        for item in peak["periods"]
                    ],
                }
            )

    print(json.dumps({"version": args.version, "results": results}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
