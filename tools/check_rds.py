"""Check the normal application queries in an explicitly read-only transaction."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import app
from database import connect


def main():
    print("Connecting to RDS (read-only)...", flush=True)
    with connect(read_only=True) as db:
        db.execute("SET LOCAL statement_timeout = '25s'")
        name, read_only = db.execute(
            "SELECT current_database(), current_setting('transaction_read_only')"
        ).fetchone()
        catalog = app.catalog(db)
        formal = [item for item in catalog["versions"] if not item["demo"]]
        processed = next((item for item in formal if item["label"].startswith("[processed] ")), None)
        version = processed or next(iter(formal), None)
        if not version or not catalog["stations"]:
            raise RuntimeError("RDS is connected, but no production release or station is available")
        start = version["od_start"] or version["station_start"]
        end = version["od_end"] or version["station_end"]
        print(f"Catalog OK. Checking release {version['id']} ({start} to {end})...", flush=True)
        params = {"version": version["id"], "start": start, "end": end, "od": "1"}
        dashboard = app.dashboard(db, params)
        print("Dashboard OK. Checking peak analysis...", flush=True)
        peak = app.peak_analysis(db, params)
        print("Peak analysis OK. Checking heatmap...", flush=True)
        heatmap = app.heatmap_analysis(db, params)
        print(json.dumps({
            "database": name, "read_only": read_only, "version": version["id"],
            "processed_release_found": processed is not None,
            "start": start, "end": end, "stations": len(catalog["stations"]),
            "lines": len(catalog["lines"]), "trend_days": len(dashboard["trend"]),
            "top_od_pairs": len(dashboard["od"]), "peak_periods": len(peak["periods"]),
            "heatmap_stations": len(heatmap["stations"]),
        }, ensure_ascii=False))


if __name__ == "__main__":
    main()
