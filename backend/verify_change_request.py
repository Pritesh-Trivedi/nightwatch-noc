"""Independent SQL A6/A7 audit; optional combined-feed full reference is separate."""
import argparse
import csv
from datetime import datetime, timezone
import json
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
from time import perf_counter
from backend.config import ROOT, OUTPUT, Rules
from backend.database import read_database, document
from backend.inspect_data import locate
from backend.pipeline.runner import run_pipeline
from backend.verify import verify


def verify_change(database=OUTPUT / "change-request" / "nightwatch.db", baseline=OUTPUT / "baseline" / "nightwatch.db",
                  late_file=ROOT / "data" / "kpi_late.csv", full_reference=False):
    database, baseline = Path(database), Path(baseline)
    verified = verify(database)
    with read_database(database) as db:
        db.execute("ATTACH DATABASE ? AS original", (baseline.resolve().as_uri()+"?mode=ro",))
        db.execute("CREATE TEMP TABLE late AS SELECT cell_id,interval,ts,ingest_seq,dl_bytes_total,prb_raw,rrc_conn,drop_calls,call_attempts,avail_sec FROM readings WHERE 0")
        # Independent parsing and SQL ranking, without using the incremental UPSERT.
        origin = datetime(2026,12,7,tzinfo=timezone.utc)
        with Path(late_file).open(newline="", encoding="utf-8-sig") as stream:
            for r in csv.DictReader(stream):
                ts = datetime.fromisoformat(r["ts"].replace("Z", "+00:00")).astimezone(timezone.utc)
                db.execute("INSERT INTO late VALUES (?,?,?,?,?,?,?,?,?,?)", (r["cell_id"], int((ts-origin).total_seconds()/300),
                    ts.isoformat().replace("+00:00", "Z"), int(r["ingest_seq"]), int(r["dl_bytes_total"]),
                    float(r["prb_util"]) if r["prb_util"].strip() else None,
                    *(int(r[k]) for k in ("rrc_conn", "drop_calls", "call_attempts", "avail_sec"))))
        mismatches = db.execute("""
            WITH arrivals AS (
                SELECT cell_id,interval,ts,ingest_seq,dl_bytes_total,prb_raw,rrc_conn,drop_calls,call_attempts,avail_sec FROM original.readings
                UNION ALL SELECT * FROM late
            ), ranked AS (
                SELECT *,ROW_NUMBER() OVER(PARTITION BY cell_id,interval ORDER BY ingest_seq DESC) priority FROM arrivals
            ) SELECT COUNT(*) FROM ranked e LEFT JOIN readings r ON r.cell_id=e.cell_id AND r.interval=e.interval
            WHERE e.priority=1 AND (r.cell_id IS NULL OR e.ts IS NOT r.ts OR e.ingest_seq IS NOT r.ingest_seq
                OR e.dl_bytes_total IS NOT r.dl_bytes_total OR e.prb_raw IS NOT r.prb_raw
                OR e.rrc_conn IS NOT r.rrc_conn OR e.drop_calls IS NOT r.drop_calls
                OR e.call_attempts IS NOT r.call_attempts OR e.avail_sec IS NOT r.avail_sec)
        """).fetchone()[0]
        assert mismatches == 0
        merged = [dict(r) for r in db.execute("""
            WITH down AS (
                SELECT r.cell_id,c.site_id,r.interval,r.interval-ROW_NUMBER() OVER(PARTITION BY r.cell_id ORDER BY r.interval) grp
                FROM readings r JOIN cells c USING(cell_id) WHERE avail_sec=0 AND (decommissioned_at IS NULL OR r.ts<decommissioned_at)
            ), qualifying AS (
                SELECT cell_id,site_id,MIN(interval) start,MAX(interval)+1 end FROM down
                GROUP BY cell_id,site_id,grp HAVING COUNT(*)>=3
            ), previous AS (
                SELECT *,MAX(end) OVER(PARTITION BY site_id ORDER BY start,end,cell_id
                ROWS BETWEEN UNBOUNDED PRECEDING AND 1 PRECEDING) prior_end FROM qualifying
            ), grouped AS (
                SELECT *,SUM(CASE WHEN prior_end IS NULL OR start>=prior_end THEN 1 ELSE 0 END)
                OVER(PARTITION BY site_id ORDER BY start,end,cell_id) island FROM previous
            ), merged AS (
                SELECT site_id,MIN(start) start,MAX(end) end FROM grouped GROUP BY site_id,island
            ) SELECT *, EXISTS(
                SELECT 1 FROM maintenance m WHERE m.site_id=merged.site_id
                AND datetime(m.start_ist,'-330 minutes')<=datetime('2026-12-07', '+'||(merged.start*5)||' minutes')
                AND datetime(m.end_ist,'-330 minutes')>=datetime('2026-12-07', '+'||(merged.end*5)||' minutes')
            ) planned FROM merged ORDER BY site_id,start
        """)]
        unplanned = sum(not r["planned"] for r in merged)
        answers = document(db, "answers")
        assert unplanned == answers["A7"] == verified["independent_unplanned_incidents"]
        assert f"{verified['independent_traffic_bytes']/1e9:.2f}" == answers["A6"]
        assert len(merged) == len(document(db, "incidents"))
        result = {"status": "passed", "A6": answers["A6"], "A7": unplanned,
                  "independent_traffic_bytes": verified["independent_traffic_bytes"],
                  "winning_source_field_mismatches": mismatches, "merged_site_incidents": len(merged),
                  "planned_site_incidents": sum(r["planned"] for r in merged),
                  "snapshot_intervals_checked": verified["snapshot_intervals_checked"],
                  "full_reference": None}
    if full_reference:
        began = perf_counter()
        with TemporaryDirectory(prefix="reference-", dir=database.parent) as directory:
            root = Path(directory)
            # This verifier alone rereads the original feed; primary incremental execution never does.
            with (root / "kpi_5min.csv").open("w", newline="", encoding="utf-8") as destination:
                writer = csv.writer(destination)
                for index, source in enumerate((locate("kpi_5min.csv"), Path(late_file))):
                    with source.open(newline="", encoding="utf-8-sig") as stream:
                        reader = csv.reader(stream)
                        headers = next(reader)
                        if index == 0:
                            writer.writerow(headers)
                        writer.writerows(reader)
            # Metadata from original source files; read-only and streaming copies.
            for name in ("cells.csv", "maintenance.csv"):
                with locate(name).open("rb") as source, (root/name).open("wb") as target:
                    while block := source.read(1024*1024):
                        target.write(block)
            reference_db = root / "reference.db"
            run_pipeline(root, reference_db, workers=4, rules=Rules(min_down_intervals=3), artifacts=False, verbose=False)
            with read_database(database) as db:
                db.execute("ATTACH DATABASE ? AS reference", (reference_db.resolve().as_uri()+"?mode=ro",))
                for table in ("readings", "states"):
                    assert db.execute(f"SELECT COUNT(*) FROM (SELECT * FROM {table} EXCEPT SELECT * FROM reference.{table})").fetchone()[0] == 0
                    assert db.execute(f"SELECT COUNT(*) FROM (SELECT * FROM reference.{table} EXCEPT SELECT * FROM {table})").fetchone()[0] == 0
                for name in ("summary", "timeline", "incidents", "sleeping-cells", "diagnostics", "rules"):
                    expected = json.loads(db.execute("SELECT payload FROM reference.documents WHERE name=?", (name,)).fetchone()[0])
                    assert document(db, name) == expected, name
            result["full_reference"] = {"status": "passed", "original_feed_reread": True,
                "elapsed_seconds": perf_counter()-began,
                "comparison": "All clean fields, traffic/reset/adjacency flags, all states, summary, timeline, incidents, sleeping, diagnostics and rules match"}
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--full-reference", action="store_true")
    args = parser.parse_args()
    result = verify_change(full_reference=args.full_reference)
    (OUTPUT / "change-request" / "verification.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
    print(json.dumps(result, indent=2))
