"""Independent disk-backed source audit of deduplication and every winning field."""
import csv
from datetime import datetime, timezone
import json
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
from backend.config import ROOT, DATABASE
from backend.database import document
from backend.inspect_data import locate


def verify_source(root=ROOT, database=DATABASE):
    database = Path(database).resolve()
    with TemporaryDirectory(prefix="source-audit-", dir=database.parent) as directory:
        with sqlite3.connect(Path(directory) / "arrivals.db", uri=True) as db:
            db.row_factory = sqlite3.Row
            db.execute("""CREATE TABLE arrivals(
                cell_id TEXT, ts TEXT, ingest_seq INTEGER, dl_bytes_total INTEGER, prb_raw REAL,
                rrc_conn INTEGER, drop_calls INTEGER, call_attempts INTEGER, avail_sec INTEGER)
            """)
            batch = []
            with locate("kpi_5min.csv", root).open(newline="", encoding="utf-8-sig") as stream:
                for row in csv.DictReader(stream):
                    ts = datetime.fromisoformat(row["ts"].replace("Z", "+00:00")).astimezone(timezone.utc).isoformat().replace("+00:00", "Z")
                    batch.append((row["cell_id"], ts, int(row["ingest_seq"]), int(row["dl_bytes_total"]),
                                  float(row["prb_util"]) if row["prb_util"].strip() else None,
                                  *(int(row[key]) for key in ("rrc_conn", "drop_calls", "call_attempts", "avail_sec"))))
                    if len(batch) == 512:
                        db.executemany("INSERT INTO arrivals VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)", batch)
                        batch.clear()
                db.executemany("INSERT INTO arrivals VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)", batch)
            db.execute("CREATE INDEX arrivals_key ON arrivals(cell_id,ts,ingest_seq)")
            db.commit()
            db.execute("ATTACH DATABASE ? AS published", (database.as_uri() + "?mode=ro",))
            summary = json.loads(db.execute("SELECT payload FROM published.documents WHERE name='summary'").fetchone()[0])
            raw = db.execute("SELECT COUNT(*) FROM arrivals").fetchone()[0]
            clean = db.execute("SELECT COUNT(*) FROM (SELECT 1 FROM arrivals GROUP BY cell_id,ts)").fetchone()[0]
            assert raw == summary["raw_readings"] and clean == summary["clean_readings"]
            # This source has unique arrival sequence numbers, so there is one unambiguous winner per key.
            assert db.execute("SELECT COUNT(DISTINCT ingest_seq) FROM arrivals").fetchone()[0] == raw
            mismatches = db.execute("""
                WITH winners AS (SELECT cell_id,ts,MAX(ingest_seq) seq FROM arrivals GROUP BY cell_id,ts)
                SELECT COUNT(*) FROM winners w
                JOIN arrivals a ON a.cell_id=w.cell_id AND a.ts=w.ts AND a.ingest_seq=w.seq
                LEFT JOIN published.readings r ON r.cell_id=a.cell_id AND r.ts=a.ts
                WHERE r.cell_id IS NULL OR a.ingest_seq IS NOT r.ingest_seq
                    OR a.dl_bytes_total IS NOT r.dl_bytes_total OR a.prb_raw IS NOT r.prb_raw
                    OR a.rrc_conn IS NOT r.rrc_conn OR a.drop_calls IS NOT r.drop_calls
                    OR a.call_attempts IS NOT r.call_attempts OR a.avail_sec IS NOT r.avail_sec
            """).fetchone()[0]
            assert mismatches == 0, f"{mismatches} source winners differ from published readings"
            result = {"status": "passed", "raw_readings": raw, "independent_clean_readings": clean,
                      "duplicates_removed": raw - clean, "winning_field_mismatches": mismatches,
                      "scope": "Independent streamed source table, SQL GROUP BY/MAX winner selection, all retained source fields checked"}
        # sqlite3's transaction context manager does not itself close the connection.
        db.close()
    return result


if __name__ == "__main__":
    result = verify_source()
    (DATABASE.parent / "source_verification.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
    print(json.dumps(result, indent=2))
