"""Inspect clean paired traffic distributions and threshold sensitivity."""
import json
from backend.config import DATABASE, Rules
from backend.database import read_database, document
from backend.pipeline.sleeping import detect_sleeping


def analyze(database=DATABASE):
    with read_database(database) as db:
        # Comparable slots require clean adjacent counters on both days and full availability.
        stats = dict(db.execute("""
            WITH paired AS (
                SELECT a.traffic_bytes baseline, b.traffic_bytes actual,
                       1.0*b.traffic_bytes/a.traffic_bytes ratio
                FROM readings a JOIN readings b ON b.cell_id=a.cell_id AND b.interval=a.interval+288
                JOIN cells c ON c.cell_id=a.cell_id
                WHERE a.interval<288 AND a.contiguous=1 AND b.contiguous=1
                      AND a.counter_reset=0 AND b.counter_reset=0
                      AND a.avail_sec=300 AND b.avail_sec=300
                      AND (c.decommissioned_at IS NULL OR b.ts<c.decommissioned_at)
                      AND a.traffic_bytes>=1000000
            )
            SELECT COUNT(*) comparable_intervals, MIN(baseline) baseline_min_bytes,
                   MAX(baseline) baseline_max_bytes, AVG(baseline) baseline_mean_bytes,
                   SUM(actual=0) zero_intervals,
                   SUM(ratio>0 AND ratio<=0.02) nonzero_below_two_pct,
                   MIN(CASE WHEN ratio>0 THEN ratio END) smallest_positive_ratio,
                   AVG(CASE WHEN ratio>0 THEN ratio END) mean_positive_ratio
            FROM paired
        """).fetchone())
        sensitivity = {}
        for ratio in (0.0, 0.01, 0.02, 0.05):
            runs = []
            for cell in db.execute("SELECT * FROM cells ORDER BY cell_id"):
                readings = [dict(r) for r in db.execute("SELECT * FROM readings WHERE cell_id=? ORDER BY interval", (cell["cell_id"],))]
                runs.extend(detect_sleeping(dict(cell), readings, Rules(sleep_max_ratio=ratio)))
            sensitivity[str(ratio)] = {"cell_ids": sorted({r["cell_id"] for r in runs}), "runs": len(runs),
                                       "intervals": sum(r["duration_minutes"] // 5 for r in runs)}
        evidence = document(db, "sleeping-cells")
        by_cell = {}
        for run in evidence:
            entry = by_cell.setdefault(run["cell_id"], {"runs": 0, "duration_minutes": 0,
                                                       "day1_traffic_gb": 0, "day2_traffic_gb": 0,
                                                       "availability_pct": run["availability_pct"]})
            entry["runs"] += 1
            for key in ("duration_minutes", "day1_traffic_gb", "day2_traffic_gb"):
                entry[key] += run[key]
        return {"paired_distribution": stats, "threshold_sensitivity": sensitivity, "cell_evidence": by_cell,
                "decision": "Use 6 consecutive fully available intervals, Day 1 >=1 MB per interval, "
                            "Day 2 <=2% of baseline. Baseline floor excludes natural silence; "
                            "sustained-run and consecutive-counter checks exclude isolated/ambiguous intervals. "
                            "Verify sensitivity and actual paired distribution instead of hardcoding cell IDs."}


if __name__ == "__main__":
    result = analyze()
    (DATABASE.parent / "sleeping_analysis.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
    print(json.dumps(result, indent=2))
