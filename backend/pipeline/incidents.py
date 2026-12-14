"""Qualifying cell runs first, strict site overlap second, maintenance last."""
from datetime import datetime, timedelta, timezone
from backend.config import START, parse_utc, timestamp


def active_at(cell, interval):
    when = cell.get("decommissioned_at")
    return not when or parse_utc(timestamp(interval)) < parse_utc(when)


def consecutive_runs(intervals):
    start = last = None
    for interval in intervals:
        if last is not None and interval != last + 1:
            yield start, last + 1
            start = None
        if start is None:
            start = interval
        last = interval
    if start is not None:
        yield start, last + 1


def cell_incidents(cell, readings, min_intervals=2):
    down = (r["interval"] for r in readings if r["avail_sec"] == 0 and active_at(cell, r["interval"]))
    return [{"site_id": cell["site_id"], "start": start, "end": end,
             "affected_cells": [cell["cell_id"]]}
            for start, end in consecutive_runs(down) if end - start >= min_intervals]


def merge_site_incidents(incidents):
    merged = []
    for incident in sorted(incidents, key=lambda r: (r["site_id"], r["start"], r["end"])):
        if merged and merged[-1]["site_id"] == incident["site_id"] and incident["start"] < merged[-1]["end"]:
            last = merged[-1]
            last["end"] = max(last["end"], incident["end"])
            last["affected_cells"] = sorted(set(last["affected_cells"]) | set(incident["affected_cells"]))
        else:
            merged.append({**incident, "affected_cells": sorted(incident["affected_cells"])})
    return merged


def ist_to_utc(value):
    return datetime.strptime(value, "%Y-%m-%d %H:%M").replace(
        tzinfo=timezone(timedelta(hours=5, minutes=30))).astimezone(timezone.utc)


def classify(incident, maintenance):
    start, end = parse_utc(timestamp(incident["start"])), parse_utc(timestamp(incident["end"]))
    for window in sorted(maintenance, key=lambda r: r["ticket"]):
        if (window["site_id"] == incident["site_id"] and
                ist_to_utc(window["start_ist"]) <= start and end <= ist_to_utc(window["end_ist"])):
            return "planned", window["ticket"]
    return "unplanned", None
