import ast
import csv
import math
from collections import Counter, defaultdict
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
STATIONS = ROOT / "data/stationInfo.csv"
SOURCE = ROOT / "data/station_lines_2016_source.csv"
OUTPUT = ROOT / "data/station_lines_2017.csv"


def main():
    references = []
    with SOURCE.open(encoding="utf-8-sig", newline="") as handle:
        for row in csv.DictReader(handle):
            references.append({
                "station": row["station"],
                "line": int(row["line"]),
                "order": int(row["line_id"]),
                "lat": float(row["gps_lat"]),
                "lon": float(row["gps_lon"]),
            })

    records = []
    line_counts = Counter()
    transfers = []
    with STATIONS.open(encoding="utf-8-sig", newline="") as handle:
        for row in csv.DictReader(handle):
            station_id = int(row["stationID"])
            lat, lon = float(row["lat"]), float(row["lon"])
            for reference in references:
                reference["distance"] = math.hypot(lat - reference["lat"], lon - reference["lon"])
            nearest = min(item["distance"] for item in references)
            matched = sorted(
                (item for item in references if item["distance"] <= nearest + 0.0001),
                key=lambda item: (item["line"], item["order"]),
            )
            if not matched:
                raise ValueError(f"station {station_id} has no line match")
            lines = sorted({item["line"] for item in matched})
            if len(lines) > 1:
                transfers.append(station_id)
            for item in matched:
                records.append([
                    station_id,
                    item["line"],
                    item["order"],
                    item["station"],
                    f"{item['distance']:.8f}",
                ])
                line_counts[item["line"]] += 1

    with OUTPUT.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(["station_id", "line_id", "station_order", "source_station", "match_distance"])
        writer.writerows(records)

    print(f"stations={len({record[0] for record in records})}")
    print(f"lines={len(line_counts)}")
    print(f"station_line_rows={len(records)}")
    print(f"transfer_stations={len(transfers)}")
    print("line_station_counts=" + repr(sorted(line_counts.items())))


if __name__ == "__main__":
    main()
