"""Independent SQL/window checks of published calculations and complete state grid."""
import json
import math
from collections import Counter
from pathlib import Path
from backend.config import DATABASE, INTERVALS
from backend.database import read_database, document


def verify(database=DATABASE):
    with read_database(database) as db:
        summary = document(db, "summary")
        min_down_intervals = document(db, "rules")["min_down_intervals"]
        traffic = db.execute("""
            WITH ordered AS (
                SELECT *, LAG(dl_bytes_total) OVER (PARTITION BY cell_id ORDER BY interval) previous
                FROM readings
            ), expected AS (
                SELECT *, CASE WHEN previous IS NULL THEN 0 WHEN dl_bytes_total < previous
                         THEN dl_bytes_total ELSE dl_bytes_total-previous END delta
                FROM ordered
            )
            SELECT SUM(delta), SUM(delta != traffic_bytes), SUM(previous IS NOT NULL AND dl_bytes_total < previous)
            FROM expected
        """).fetchone()
        assert traffic[1] == 0, "Stored traffic differs from independent SQL LAG calculation"
        assert traffic[2] == summary["counter_resets"]
        assert traffic[0] / 1e9 == summary["total_traffic_gb"]
        assert summary["clean_readings"] <= summary["raw_readings"]
        assert summary["duplicate_readings"] == summary["raw_readings"] - summary["clean_readings"]
        assert db.execute("SELECT COUNT(*) FROM readings WHERE traffic_bytes<0 OR prb_pct<0 OR prb_pct>100").fetchone()[0] == 0
        independent_prb = db.execute("""
            SELECT AVG(r.prb_raw * CASE c.vendor WHEN 'CHARLIE' THEN 100 ELSE 1 END)
            FROM readings r JOIN cells c ON c.cell_id=r.cell_id
        """).fetchone()[0]
        assert math.isclose(independent_prb, summary["mean_prb_pct"], rel_tol=1e-12)
        timeline = document(db, "timeline")
        assert len(timeline) == INTERVALS
        counts = {}
        for row in db.execute("SELECT interval,state,COUNT(*) n FROM states GROUP BY interval,state"):
            counts.setdefault(row["interval"], Counter())[row["state"]] = row["n"]
        for row in timeline:
            interval_counts = counts[row["interval"]]
            assert sum(interval_counts.values()) == summary["total_cells"]
            for state in ("available", "missing", "down", "sleeping", "decommissioned"):
                assert row[state + "_cells"] == interval_counts[state]
        assert math.isclose(sum(r["traffic_gb"] for r in timeline), summary["total_traffic_gb"], rel_tol=1e-12)
        incidents = document(db, "incidents")
        assert len(incidents) == summary["planned_incidents"] + summary["unplanned_incidents"]
        # Rebuild qualifying runs entirely in SQL (different implementation from Python detector).
        independent_runs = [dict(r) for r in db.execute("""
            WITH down AS (
                SELECT r.cell_id,c.site_id,r.interval,
                       r.interval-ROW_NUMBER() OVER(PARTITION BY r.cell_id ORDER BY r.interval) grp
                FROM readings r JOIN cells c ON c.cell_id=r.cell_id
                WHERE r.avail_sec=0 AND (c.decommissioned_at IS NULL OR r.ts<c.decommissioned_at)
            )
            SELECT cell_id,site_id,MIN(interval) start,MAX(interval)+1 end
            FROM down GROUP BY cell_id,site_id,grp HAVING COUNT(*)>=? ORDER BY site_id,start,end
        """, (min_down_intervals,))]
        merged = []
        for row in independent_runs:
            if merged and row["site_id"] == merged[-1]["site_id"] and row["start"] < merged[-1]["end"]:
                merged[-1]["end"] = max(merged[-1]["end"], row["end"])
                merged[-1]["cells"].add(row["cell_id"])
            else:
                merged.append({**row, "cells": {row["cell_id"]}})
        assert len(merged) == len(incidents)
        independent_unplanned = 0
        for row, incident in zip(merged, incidents):
            assert row["cells"] == set(incident["affected_cells"])
            # SQLite datetime() converts IST by subtracting 5h30m, independently of Python conversion.
            matching = db.execute("""
                SELECT ticket FROM maintenance WHERE site_id=?
                AND datetime(start_ist,'-5 hours','-30 minutes')<=datetime(?)
                AND datetime(end_ist,'-5 hours','-30 minutes')>=datetime(?)
            """, (row["site_id"], incident["start_ts"], incident["end_ts"])).fetchone()
            independent_unplanned += matching is None
            assert incident["classification"] == ("planned" if matching else "unplanned")
        assert independent_unplanned == summary["unplanned_incidents"]
        return {"status": "passed", "independent_traffic_bytes": traffic[0],
                "independent_mean_prb_pct": independent_prb, "independent_unplanned_incidents": independent_unplanned,
                "counter_resets": traffic[2], "snapshot_intervals_checked": len(timeline),
                "cells_per_snapshot": summary["total_cells"], "sleeping_evidence": document(db, "sleeping-cells")}


if __name__ == "__main__":
    result = verify()
    (DATABASE.parent / "verification.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
    print(json.dumps(result, indent=2))
