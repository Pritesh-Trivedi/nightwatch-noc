"""Strict metadata/schema readers; KPI rows are routed incrementally by runner."""
import csv
from backend.config import parse_utc
from backend.inspect_data import locate
from backend.pipeline.incidents import ist_to_utc

CELL_FIELDS = ["cell_id", "site_id", "cluster", "vendor", "band_mhz", "status", "decommissioned_at"]
MAINTENANCE_FIELDS = ["ticket", "site_id", "activity", "start_ist", "end_ist"]


def check_schema(reader, fields, filename):
    if reader.fieldnames != fields:
        raise ValueError(f"{filename}: expected columns {fields}, got {reader.fieldnames}")


def load_metadata(root):
    cells = {}
    with locate("cells.csv", root).open(newline="", encoding="utf-8-sig") as stream:
        reader = csv.DictReader(stream)
        check_schema(reader, CELL_FIELDS, "cells.csv")
        for row in reader:
            if row["cell_id"] in cells or not all(row[k] for k in CELL_FIELDS[:-1]):
                raise ValueError(f"Invalid or duplicate cell metadata: {row}")
            if row["vendor"] not in {"ALPHA", "BRAVO", "CHARLIE"}:
                raise ValueError(f"Unknown vendor: {row}")
            row["band_mhz"] = int(row["band_mhz"])
            row["decommissioned_at"] = (parse_utc(row["decommissioned_at"]).isoformat().replace("+00:00", "Z")
                                        if row["decommissioned_at"] else None)
            cells[row["cell_id"]] = row
    if not cells:
        raise ValueError("No cell metadata")
    with locate("maintenance.csv", root).open(newline="", encoding="utf-8-sig") as stream:
        reader = csv.DictReader(stream)
        check_schema(reader, MAINTENANCE_FIELDS, "maintenance.csv")
        maintenance = list(reader)
    sites = {cell["site_id"] for cell in cells.values()}
    for window in maintenance:
        if window["site_id"] not in sites or ist_to_utc(window["start_ist"]) >= ist_to_utc(window["end_ist"]):
            raise ValueError(f"Invalid maintenance window: {window}")
    return cells, maintenance
