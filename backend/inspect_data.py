"""Bounded-memory source inspection. Run: python -m backend.inspect_data."""
import csv
import json
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def locate(name, root=ROOT):
    for path in (Path(root) / name, Path(root) / "data" / name):
        if path.is_file():
            return path
    raise FileNotFoundError(f"Cannot find {name} in {root} or its data/ directory")


def inspect(root=ROOT):
    with locate("cells.csv", root).open(newline="", encoding="utf-8-sig") as stream:
        cells = {row["cell_id"]: row for row in csv.DictReader(stream)}
    stats = {}
    raw, late, maximum = 0, 0, ""
    timestamps = Counter()
    with locate("kpi_5min.csv", root).open(newline="", encoding="utf-8-sig") as stream:
        reader = csv.DictReader(stream)
        headers = reader.fieldnames
        for row in reader:
            raw += 1
            late += row["ts"] < maximum
            maximum = max(maximum, row["ts"])
            timestamps[row["ts"]] += 1
            vendor = cells[row["cell_id"]]["vendor"]
            s = stats.setdefault(vendor, {"non_null": 0, "null": 0, "above_one": 0,
                                          "zero": 0, "min": None, "max": None, "examples": []})
            if not row["prb_util"].strip():
                s["null"] += 1
                continue
            value = float(row["prb_util"])
            s["non_null"] += 1
            s["above_one"] += value > 1
            s["zero"] += value == 0
            s["min"] = value if s["min"] is None else min(s["min"], value)
            s["max"] = value if s["max"] is None else max(s["max"], value)
            if len(s["examples"]) < 8 and value not in s["examples"]:
                s["examples"].append(value)
    with locate("maintenance.csv", root).open(newline="", encoding="utf-8-sig") as stream:
        maintenance = list(csv.DictReader(stream))
    return {"cells": len(cells), "sites": len({c["site_id"] for c in cells.values()}),
            "decommissioned": [c for c in cells.values() if c["decommissioned_at"]],
            "raw_readings": raw, "late_readings": late, "headers": headers,
            "first_ts": min(timestamps), "last_ts": max(timestamps),
            "intervals": len(timestamps), "vendor_prb_stats": stats,
            "maintenance": maintenance}


if __name__ == "__main__":
    result = inspect()
    output = ROOT / "output"
    output.mkdir(exist_ok=True)
    (output / "inspection.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
    print(json.dumps(result, indent=2))
