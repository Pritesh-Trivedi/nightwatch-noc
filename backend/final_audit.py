"""Read-only Phase 2 SQL audit, sleeping confidence and modest live API checks."""
import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import csv
from datetime import datetime, timedelta, timezone
import hashlib
import json
from pathlib import Path
import shutil
import sqlite3
import statistics
import subprocess
from time import perf_counter
from urllib.error import HTTPError
from urllib.request import urlopen

from backend.config import ROOT, DATABASE, OUTPUT
from backend.database import read_database, document
from backend.verify_source import verify_source
from backend.inspect_data import locate


def digest(path):
    value = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            value.update(block)
    return value.hexdigest()


def arrival_scan():
    maximum = previous_seq = None
    raw = late = ordering_errors = 0
    max_backstep = 0
    with locate("kpi_5min.csv").open(newline="", encoding="utf-8-sig") as stream:
        for row in csv.DictReader(stream):
            raw += 1
            event = datetime.fromisoformat(row["ts"].replace("Z", "+00:00"))
            seq = int(row["ingest_seq"])
            ordering_errors += previous_seq is not None and seq <= previous_seq
            previous_seq = seq
            if maximum is not None and event < maximum:
                late += 1
                max_backstep = max(max_backstep, (maximum-event).total_seconds())
            maximum = event if maximum is None else max(maximum, event)
    return {"raw": raw, "late_global_max_definition": late,
            "maximum_event_time_backstep_seconds": max_backstep,
            "ingest_sequence_order_errors": ordering_errors,
            "note": "Backstep is relative to prior maximum event time, not delivery latency."}


def preserve_baseline():
    """Keep a consistent SQLite backup and immutable-by-convention baseline copies."""
    destination = OUTPUT / "baseline"
    destination.mkdir(exist_ok=True)
    backup = destination / "nightwatch.db"
    if not backup.exists():
        with read_database(DATABASE) as source:
            target = sqlite3.connect(backup)
            try:
                source.backup(target)
            finally:
                target.close()
    for name in ("answers.json", "summary.json", "benchmarks.json", "vendor_prb_evidence.json",
                 "inspection.json", "verification.json", "source_verification.json", "sleeping_analysis.json"):
        source, target = OUTPUT / name, destination / name
        if source.exists() and not target.exists():
            shutil.copy2(source, target)
    manifest = destination / "manifest.json"
    if not manifest.exists():
        manifest.write_text(json.dumps({
            "description": "Original A1-A5 baseline, before the unknown change request; keep local and ignored",
            "files_sha256": {p.name: digest(p) for p in destination.iterdir() if p.is_file()},
            "backend_source_sha256": {str(p.relative_to(ROOT)): digest(p) for p in (ROOT / "backend").rglob("*.py")},
        }, indent=2), encoding="utf-8")
    return str(destination.relative_to(ROOT))


def independent_sql():
    with read_database(DATABASE) as db:
        traffic = dict(db.execute("""
            WITH chronology AS (
                SELECT *, LAG(dl_bytes_total) OVER(PARTITION BY cell_id ORDER BY interval) prev,
                       LAG(interval) OVER(PARTITION BY cell_id ORDER BY interval) prev_i
                FROM readings
            )
            SELECT SUM(prev IS NULL) first_readings,
                   SUM(prev IS NULL AND traffic_bytes!=0) nonzero_first_readings,
                   SUM(prev IS NOT NULL AND dl_bytes_total<prev) resets,
                   SUM(CASE WHEN prev IS NULL THEN 0 WHEN dl_bytes_total<prev THEN dl_bytes_total
                            ELSE dl_bytes_total-prev END) recalculated_bytes,
                   SUM(traffic_bytes != CASE WHEN prev IS NULL THEN 0 WHEN dl_bytes_total<prev THEN dl_bytes_total
                            ELSE dl_bytes_total-prev END) delta_mismatches,
                   SUM(prev_i IS NOT NULL AND interval>prev_i+1) deltas_spanning_missing_intervals,
                   SUM(contiguous != CASE WHEN interval=prev_i+1 THEN 1 ELSE 0 END) adjacency_flag_mismatches
            FROM chronology
        """).fetchone())
        assert traffic["nonzero_first_readings"] == traffic["delta_mismatches"] == traffic["adjacency_flag_mismatches"] == 0
        grid = dict(db.execute("""
            SELECT COUNT(*) positions,
                   SUM(r.cell_id IS NULL AND s.state='down') missing_marked_down,
                   SUM(c.decommissioned_at IS NOT NULL AND i.ts>=c.decommissioned_at
                       AND s.state!='decommissioned') wrong_decommissioned_state,
                   SUM(r.cell_id IS NULL AND (c.decommissioned_at IS NULL OR i.ts<c.decommissioned_at)
                       AND s.state!='missing') wrong_missing_state,
                   SUM(r.avail_sec>0 AND s.state='down') partial_marked_down,
                   SUM(r.avail_sec=0 AND (c.decommissioned_at IS NULL OR i.ts<c.decommissioned_at)
                       AND s.state!='down') zero_not_down
            FROM states s JOIN cells c USING(cell_id) JOIN intervals i USING(interval)
            LEFT JOIN readings r ON r.cell_id=s.cell_id AND r.interval=s.interval
        """).fetchone())
        assert all(grid[key] == 0 for key in grid if key != "positions")
        prb = dict(db.execute("""
            SELECT COUNT(*) total, COUNT(prb_pct) non_null, SUM(prb_raw IS NULL) nulls,
                   SUM(prb_raw=0) valid_zeros,
                   AVG(prb_raw*CASE vendor WHEN 'CHARLIE' THEN 100 ELSE 1 END) recalculated_mean,
                   SUM(prb_raw IS NOT NULL AND ABS(prb_pct-prb_raw*CASE vendor WHEN 'CHARLIE' THEN 100 ELSE 1 END)>1e-10) multiplier_errors
            FROM readings JOIN cells USING(cell_id)
        """).fetchone())
        assert prb["multiplier_errors"] == 0
        # Site union via running maximum and cumulative SQL groups, not the Python merger.
        runs_cte = """
            WITH down AS (
                SELECT r.cell_id,c.site_id,r.interval,
                       r.interval-ROW_NUMBER() OVER(PARTITION BY r.cell_id ORDER BY r.interval) grp
                FROM readings r JOIN cells c USING(cell_id)
                WHERE avail_sec=0 AND (decommissioned_at IS NULL OR r.ts<decommissioned_at)
            ), runs AS (
                SELECT cell_id,site_id,MIN(interval) start,MAX(interval)+1 end,COUNT(*) n
                FROM down GROUP BY cell_id,site_id,grp
            ), qualifying AS (
                SELECT * FROM runs WHERE n>=2
            ), previous AS (
                SELECT *,MAX(end) OVER(PARTITION BY site_id ORDER BY start,end,cell_id
                          ROWS BETWEEN UNBOUNDED PRECEDING AND 1 PRECEDING) previous_end
                FROM qualifying
            ), grouped AS (
                SELECT *,SUM(CASE WHEN previous_end IS NULL OR start>=previous_end THEN 1 ELSE 0 END)
                         OVER(PARTITION BY site_id ORDER BY start,end,cell_id) island
                FROM previous
            )
        """
        merged = [dict(r) for r in db.execute(runs_cte + """
            SELECT site_id,MIN(start) start,MAX(end) end,GROUP_CONCAT(DISTINCT cell_id) affected
            FROM grouped GROUP BY site_id,island ORDER BY site_id,start,end
        """)]
        incidents = document(db, "incidents")
        origin = datetime(2026, 12, 7, tzinfo=timezone.utc)
        iso = lambda interval: (origin + timedelta(minutes=5 * interval)).isoformat().replace("+00:00", "Z")
        assert len(merged) == len(incidents)
        full, partial = 0, 0
        for row, incident in zip(merged, incidents):
            assert (row["site_id"], iso(row["start"]), iso(row["end"])) == (incident["site_id"], incident["start_ts"], incident["end_ts"])
            assert set(row["affected"].split(",")) == set(incident["affected_cells"])
            windows = list(db.execute("""
                SELECT ticket,datetime(start_ist,'-330 minutes') start,datetime(end_ist,'-330 minutes') end
                FROM maintenance WHERE site_id=? ORDER BY ticket
            """, (row["site_id"],)))
            start = iso(row["start"]).replace("T", " ").replace("Z", "")
            end = iso(row["end"]).replace("T", " ").replace("Z", "")
            containing = [w for w in windows if w["start"] <= start and end <= w["end"]]
            overlapping = [w for w in windows if w["start"] < end and start < w["end"]]
            full += bool(containing)
            partial += bool(overlapping) and not containing
            assert incident["classification"] == ("planned" if containing else "unplanned")
            assert incident["maintenance_ticket"] == (containing[0]["ticket"] if containing else None)
        adjacent = sum(a["site_id"] == b["site_id"] and a["end"] == b["start"] for a, b in zip(merged, merged[1:]))
        singles = db.execute(runs_cte + "SELECT COUNT(*) FROM runs WHERE n=1").fetchone()[0]
        summary = document(db, "summary")
        assert traffic["recalculated_bytes"] / 1e9 == summary["total_traffic_gb"]
        assert round(prb["recalculated_mean"], 2) == 42.05
        return {"traffic": traffic, "grid": grid, "prb": prb,
                "incidents": {"merged": len(merged), "planned": full, "unplanned": len(merged)-full,
                              "partial_maintenance_overlaps": partial, "single_down_runs_excluded": singles,
                              "adjacent_site_incident_pairs_kept_separate": adjacent},
                "answers": document(db, "answers")}


def runs_of(indices):
    """Independent grouping used for audit evidence only."""
    groups = []
    for i in sorted(indices):
        if groups and groups[-1][-1] + 1 == i:
            groups[-1].append(i)
        else:
            groups.append([i])
    return groups


def sleeping_confidence():
    with read_database(DATABASE) as db:
        known = document(db, "sleeping-cells")
        detected_ids = {r["cell_id"] for r in known}
        paired_sql = """
            SELECT b.cell_id,b.interval,b.ts,b.traffic_bytes actual,a.traffic_bytes baseline,
                   b.avail_sec availability,a.avail_sec baseline_availability,
                   b.contiguous current_adjacent,a.contiguous baseline_adjacent,
                   b.counter_reset current_reset,a.counter_reset baseline_reset,
                   c.decommissioned_at
            FROM readings b JOIN readings a ON a.cell_id=b.cell_id AND a.interval=b.interval-288
            JOIN cells c ON c.cell_id=b.cell_id WHERE b.interval>=288
            ORDER BY b.cell_id,b.interval
        """
        pairs = [dict(r) for r in db.execute(paired_sql)]
        by_cell = {}
        for p in pairs:
            by_cell.setdefault(p["cell_id"], {})[p["interval"]] = p

        def eligible(p, ratio=0.02, floor=1_000_000, avail=300):
            return (p["current_adjacent"] == p["baseline_adjacent"] == 1 and
                    p["current_reset"] == p["baseline_reset"] == 0 and
                    p["availability"] >= avail and p["baseline_availability"] >= avail and
                    (not p["decommissioned_at"] or p["ts"] < p["decommissioned_at"]) and
                    p["baseline"] >= floor and p["actual"] <= ratio*p["baseline"])

        sensitivity = []
        for ratio, minimum, floor in ((0, 6, 1_000_000), (0.01, 6, 1_000_000), (0.02, 6, 1_000_000),
                                      (0.05, 6, 1_000_000), (0.02, 4, 1_000_000), (0.02, 12, 1_000_000),
                                      (0.02, 6, 500_000), (0.02, 6, 5_000_000)):
            runs = [(cell, g) for cell, rows in by_cell.items()
                    for g in runs_of(i for i, p in rows.items() if eligible(p, ratio, floor)) if len(g) >= minimum]
            sensitivity.append({"ratio": ratio, "minimum_intervals": minimum, "baseline_floor_bytes": floor,
                                "cell_ids": sorted({cell for cell, g in runs}), "runs": len(runs)})
        confirmed = []
        for run in known:
            selected = [p for p in by_cell[run["cell_id"]].values() if run["start_ts"] <= p["ts"] < run["end_ts"]]
            assert len(selected) == run["duration_minutes"] // 5
            assert all(eligible(p) for p in selected)
            confirmed.append({**run, "checked_intervals": len(selected),
                              "missing_comparison_slots": run["duration_minutes"]//5-len(selected),
                              "non_adjacent_deltas": sum(not p["current_adjacent"] or not p["baseline_adjacent"] for p in selected),
                              "reset_intervals": sum(p["current_reset"] or p["baseline_reset"] for p in selected),
                              "min_day1_interval_bytes": min(p["baseline"] for p in selected)})
        # Rank rejected cells first by longest strict eligible run, then by total slots.
        rejected = []
        for cell, rows in by_cell.items():
            if cell in detected_ids:
                continue
            strict = runs_of(i for i, p in rows.items() if eligible(p))
            # Also inspect apparent zero-traffic runs before availability and adjacency gates.
            loose = runs_of(i for i, p in rows.items() if p["baseline"] >= 1_000_000 and p["actual"] <= .02*p["baseline"])
            if not loose:
                continue
            longest = max(loose, key=len)
            selected = [rows[i] for i in longest]
            rejected.append({"cell_id": cell, "longest_strict_intervals": max(map(len, strict), default=0),
                             "strict_slots_total": sum(map(len, strict)), "longest_apparent_intervals": len(longest),
                             "apparent_start_ts": selected[0]["ts"],
                             "apparent_end_ts": (datetime.fromisoformat(selected[-1]["ts"].replace("Z", "+00:00")) + timedelta(minutes=5)).isoformat().replace("+00:00", "Z"),
                             "day1_traffic_gb": sum(p["baseline"] for p in selected)/1e9,
                             "day2_traffic_gb": sum(p["actual"] for p in selected)/1e9,
                             "availability_pct": sum(p["availability"] for p in selected)/(300*len(selected))*100,
                             "down_slots": sum(p["availability"] == 0 for p in selected),
                             "partial_availability_slots": sum(0 < p["availability"] < 300 for p in selected),
                             "bad_baseline_availability_slots": sum(p["baseline_availability"] < 300 for p in selected),
                             "non_adjacent_delta_slots": sum(not p["current_adjacent"] or not p["baseline_adjacent"] for p in selected),
                             "reset_slots": sum(p["current_reset"] or p["baseline_reset"] for p in selected),
                             "reason": "No six-slot strict run; inspect availability and adjacency gates before treating apparent silence as sleeping."})
        strict_ranked = sorted(rejected, key=lambda r: (-r["longest_strict_intervals"], -r["strict_slots_total"], r["cell_id"]))[:5]
        apparent_ranked = sorted(rejected, key=lambda r: (-r["longest_apparent_intervals"], r["cell_id"]))[:5]
        return {"distinct_cells": len(detected_ids), "qualifying_runs": len(confirmed), "runs": confirmed,
                "threshold_sensitivity": sensitivity, "strongest_strict_rejections": strict_ranked,
                "longest_apparent_rejections": apparent_ranked}


def api_check(base):
    def get(path):
        began = perf_counter()
        with urlopen(base + path, timeout=15) as response:
            result = json.load(response)
        return result, (perf_counter()-began)*1000

    health, _ = get("/api/health")
    assert health == {"status": "ready"}
    summary, _ = get("/api/summary")
    cells, _ = get("/api/cells")
    timeline, _ = get("/api/timeline")
    assert len(cells) == 480 and len(timeline) == 576
    measurements = []
    for i in (0, 100, 242, 288, 345, 400, 500, 575):
        snapshot, elapsed = get(f"/api/snapshot?interval={i}")
        assert len(snapshot["cells"]) == 480
        counts = Counter(c["state"] for c in snapshot["cells"])
        assert sum(counts.values()) == 480
        for state in ("available", "down", "sleeping", "missing", "decommissioned"):
            assert counts[state] == timeline[i][state+"_cells"]
        for c in snapshot["cells"]:
            if c["state"] in ("missing", "decommissioned"):
                assert c["traffic_gb"] is c["avail_sec"] is c["rrc_conn"] is c["prb_pct"] is None
        measurements.append({"interval": i, "response_ms": elapsed})
    sleeping, _ = get("/api/sleeping-cells")
    incidents, _ = get("/api/incidents")
    diagnostics, _ = get("/api/diagnostics")
    assert len({s["cell_id"] for s in sleeping}) == summary["sleeping_cells"] == 5 and len(sleeping) == 9
    history_positions = 0
    # Modest sequential checks: every known cell history, one request at a time.
    for cell in cells:
        history, _ = get(f"/api/cells/{cell['cell_id']}/history")
        assert len(history["readings"]) == 576
        assert [r["interval"] for r in history["readings"]] == list(range(576))
        history_positions += len(history["readings"])
    def concurrent(i):
        data, elapsed = get(f"/api/snapshot?interval={i}")
        assert len(data["cells"]) == 480
        return elapsed
    with ThreadPoolExecutor(max_workers=3) as pool:
        concurrent_times = list(pool.map(concurrent, (1, 200, 300, 401, 501, 574)))
    errors = {}
    for path, expected in (("/api/snapshot?interval=-1", 422), ("/api/snapshot?interval=576", 422),
                           ("/api/snapshot?interval=bad", 422), ("/api/cells/UNKNOWN/history", 404)):
        try:
            get(path)
        except HTTPError as error:
            assert error.code == expected
            errors[path] = error.code
        else:
            raise AssertionError("Invalid request accepted")
    openapi, _ = get("/openapi.json")
    local_schema = digest(ROOT / "backend" / "schemas.py")
    return {"endpoints": 9, "snapshot_timings": measurements,
            "snapshot_mean_ms": statistics.mean(m["response_ms"] for m in measurements),
            "snapshot_min_ms": min(m["response_ms"] for m in measurements),
            "snapshot_max_ms": max(m["response_ms"] for m in measurements),
            "concurrent_read_requests": 6, "concurrent_workers": 3, "concurrent_response_ms": concurrent_times,
            "history_cells_checked": len(cells), "history_positions_checked": history_positions,
            "http_errors": errors, "schemas_file_sha256": local_schema,
            "openapi_schema_sha256": hashlib.sha256(json.dumps(openapi, sort_keys=True).encode()).hexdigest()}


def hygiene():
    def git(*args):
        return subprocess.check_output(["git", *args], cwd=ROOT, text=True).splitlines()
    tracked = git("ls-files")
    untracked = git("ls-files", "--others", "--exclude-standard")
    forbidden = [p for p in tracked if (p.lower().endswith((".csv", ".db", ".sqlite", ".sqlite3", ".pyc", ".pem", ".key"))
                 or any(x in p for x in ("node_modules/", "__pycache__/", "/.venv/", "output/")) and p != "output/.gitkeep"
                 or Path(p).name == ".env")]
    source = [p for p in untracked if p.startswith(("backend/", "tests/"))]
    machine_paths = []
    for path in [*(ROOT / "backend").rglob("*.py"), *(ROOT / "tests").rglob("*.py")]:
        content = path.read_text(encoding="utf-8")
        if "E:\\digiplus" in content or "C:\\Users\\trive" in content:
            machine_paths.append(str(path.relative_to(ROOT)))
    return {"tracked_files": tracked, "forbidden_tracked_files": forbidden,
            "untracked_backend_and_tests": source, "machine_specific_execution_paths": machine_paths,
            "fresh_clone_backend_complete": not source,
            "original_handout_in_repository": False,
            "rule_authority": "User-supplied implementation brief explicitly forbids adjacency merging and permits disk staging. Original assessment handout not present."}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base", default="http://127.0.0.1:8000")
    args = parser.parse_args()
    report = {"baseline_directory": preserve_baseline(), "sql": independent_sql(),
              "source_audit": verify_source(), "sleeping_confidence": sleeping_confidence(),
              "api": api_check(args.base), "repository": hygiene(), "independent_arrival_scan": arrival_scan()}
    path = OUTPUT / "final_audit.json"
    path.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps({"report": str(path.relative_to(ROOT)), "answers": report["sql"]["answers"],
                      "api": report["api"], "sql": report["sql"],
                      "rejected": report["sleeping_confidence"]["strongest_strict_rejections"],
                      "longest_apparent_rejections": report["sleeping_confidence"]["longest_apparent_rejections"],
                      "repository": report["repository"]}, indent=2))


if __name__ == "__main__":
    main()
