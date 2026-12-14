"""Single-writer publication and deterministic site/network aggregation."""
import json
import sqlite3
from backend.config import INTERVALS, VENDOR_MULTIPLIERS, timestamp
from backend.pipeline.cleaning import READINGS_SCHEMA
from backend.pipeline.incidents import classify, merge_site_incidents


def save_document(connection, name, document):
    connection.execute("INSERT OR REPLACE INTO documents VALUES (?, ?)", (name, json.dumps(document)))


def aggregate(database, worker_paths, cells, maintenance, raw, late, rules):
    connection = sqlite3.connect(database)
    connection.row_factory = sqlite3.Row
    try:
        connection.executescript(READINGS_SCHEMA + """
            CREATE TABLE cells(cell_id TEXT PRIMARY KEY, site_id TEXT, cluster TEXT, vendor TEXT,
                               band_mhz INTEGER, status TEXT, decommissioned_at TEXT);
            CREATE TABLE documents(name TEXT PRIMARY KEY, payload TEXT NOT NULL);
            CREATE TABLE maintenance(ticket TEXT, site_id TEXT, activity TEXT, start_ist TEXT, end_ist TEXT);
            CREATE TABLE sleeping(cell_id TEXT, start_interval INTEGER, end_interval INTEGER, payload TEXT);
            CREATE INDEX sleeping_cell ON sleeping(cell_id, start_interval, end_interval);
            CREATE TABLE states(cell_id TEXT, interval INTEGER, state TEXT, PRIMARY KEY(cell_id,interval)) WITHOUT ROWID;
            CREATE INDEX states_interval ON states(interval,cell_id);
            CREATE INDEX readings_interval ON readings(interval,cell_id);
        """)
        connection.executemany("INSERT INTO cells VALUES (?, ?, ?, ?, ?, ?, ?)",
                               (tuple(c[k] for k in ("cell_id", "site_id", "cluster", "vendor", "band_mhz", "status", "decommissioned_at"))
                                for c in cells.values()))
        connection.executemany("INSERT INTO maintenance VALUES (?, ?, ?, ?, ?)",
                               (tuple(w[k] for k in ("ticket", "site_id", "activity", "start_ist", "end_ist")) for w in maintenance))
        connection.commit()
        incidents, sleeping = [], []
        for path in worker_paths:
            connection.execute("ATTACH DATABASE ? AS stage", (str(path),))
            with connection:
                connection.execute("INSERT INTO readings SELECT * FROM stage.readings")
                for row in connection.execute("SELECT * FROM stage.evidence"):
                    (incidents if row["kind"] == "incident" else sleeping).append(json.loads(row["payload"]))
            connection.execute("DETACH DATABASE stage")
        merged = merge_site_incidents(incidents)
        public_incidents = []
        for incident in merged:
            classification, ticket = classify(incident, maintenance)
            cell = cells[incident["affected_cells"][0]]
            public_incidents.append({"incident_id": f"{incident['site_id']}-{incident['start']:03d}-{incident['end']:03d}",
                                     "site_id": incident["site_id"], "cluster": cell["cluster"],
                                     "start_ts": timestamp(incident["start"]), "end_ts": timestamp(incident["end"]),
                                     "duration_minutes": (incident["end"] - incident["start"]) * 5,
                                     "classification": classification, "affected_cells": incident["affected_cells"],
                                     "maintenance_ticket": ticket})
        sleeping.sort(key=lambda r: (r["cell_id"], r["start"]))
        public_sleeping = [{k: v for k, v in row.items() if k not in {"start", "end", "day1_traffic_bytes", "day2_traffic_bytes"}}
                           for row in sleeping]
        connection.executemany("INSERT INTO sleeping VALUES (?, ?, ?, ?)",
                               ((r["cell_id"], r["start"], r["end"], json.dumps(r)) for r in sleeping))
        # Explicit complete grid: decommissioned > missing > down > sleeping > available.
        connection.execute("CREATE TABLE intervals(interval INTEGER PRIMARY KEY, ts TEXT)")
        connection.executemany("INSERT INTO intervals VALUES (?, ?)", ((i, timestamp(i)) for i in range(INTERVALS)))
        connection.execute("""
            INSERT INTO states
            SELECT c.cell_id, i.interval,
                CASE WHEN c.decommissioned_at IS NOT NULL AND c.decommissioned_at <= i.ts THEN 'decommissioned'
                     WHEN r.cell_id IS NULL THEN 'missing'
                     WHEN r.avail_sec = 0 THEN 'down'
                     WHEN EXISTS(SELECT 1 FROM sleeping s WHERE s.cell_id=c.cell_id
                                 AND i.interval >= s.start_interval AND i.interval < s.end_interval) THEN 'sleeping'
                     ELSE 'available' END
            FROM cells c CROSS JOIN intervals i
            LEFT JOIN readings r ON r.cell_id=c.cell_id AND r.interval=i.interval
        """)
        timeline = [dict(r) for r in connection.execute("""
            SELECT s.interval, i.ts, COALESCE(SUM(r.traffic_bytes),0)/1e9 AS traffic_gb,
                   AVG(r.prb_pct) AS mean_prb_pct,
                   SUM(s.state='available') AS available_cells, SUM(s.state='down') AS down_cells,
                   SUM(s.state='missing') AS missing_cells, SUM(s.state='sleeping') AS sleeping_cells,
                   SUM(s.state='decommissioned') AS decommissioned_cells
            FROM states s JOIN intervals i ON i.interval=s.interval
            LEFT JOIN readings r ON r.cell_id=s.cell_id AND r.interval=s.interval
            GROUP BY s.interval ORDER BY s.interval
        """)]
        totals = connection.execute("SELECT COUNT(*), SUM(traffic_bytes), AVG(prb_pct), SUM(counter_reset), "
                                    "SUM(prb_raw IS NULL) FROM readings").fetchone()
        clean, total_bytes, mean_prb, resets, null_prb = totals
        total_bytes, resets, null_prb = total_bytes or 0, resets or 0, null_prb or 0
        summary = {"total_cells": len(cells), "total_sites": len({c["site_id"] for c in cells.values()}),
                   "raw_readings": raw, "clean_readings": clean, "duplicate_readings": raw - clean,
                   "total_traffic_gb": total_bytes / 1e9, "mean_prb_pct": mean_prb,
                   "planned_incidents": sum(i["classification"] == "planned" for i in public_incidents),
                   "unplanned_incidents": sum(i["classification"] == "unplanned" for i in public_incidents),
                   "sleeping_cells": len({r["cell_id"] for r in sleeping}), "counter_resets": resets,
                   "start_ts": timestamp(0), "end_ts": timestamp(INTERVALS), "total_intervals": INTERVALS}
        vendor_stats = []
        for row in connection.execute("""
            SELECT c.vendor, MIN(r.prb_raw) raw_min, MAX(r.prb_raw) raw_max,
                   COUNT(r.prb_raw) non_null, SUM(r.prb_raw > 1) above_one, SUM(r.prb_raw=0) zero
            FROM readings r JOIN cells c ON c.cell_id=r.cell_id GROUP BY c.vendor ORDER BY c.vendor
        """):
            vendor_stats.append({**dict(row), "multiplier": VENDOR_MULTIPLIERS[row["vendor"]]})
        finding = "; ".join(f"{s['vendor']} raw PRB {s['raw_min']}..{s['raw_max']}, "
                            f"{s['above_one']}/{s['non_null']} non-null clean readings >1, multiplier {s['multiplier']}"
                            for s in vendor_stats)
        finding = "Data contradicts the dictionary: BRAVO is percent and CHARLIE is ratio. " + finding
        diagnostics = {"raw_readings": raw, "clean_readings": clean, "duplicate_readings": raw - clean,
                       "late_readings": late, "counter_resets": resets, "missing_prb_readings": null_prb,
                       "dictionary_finding": finding,
                       "vendor_prb_stats": [{k: s[k] for k in ("vendor", "raw_min", "raw_max", "multiplier")} for s in vendor_stats],
                       "benchmarks": []}
        answers = {"A1": clean, "A2": f"{total_bytes / 1e9:.2f}", "A3": summary["unplanned_incidents"],
                   "A4": f"{mean_prb:.2f}" if mean_prb is not None else None,
                   "A5": ",".join(sorted({r["cell_id"] for r in sleeping})), "A6": None, "A7": None}
        for name, value in (("summary", summary), ("diagnostics", diagnostics), ("timeline", timeline),
                            ("incidents", public_incidents), ("sleeping-cells", public_sleeping), ("answers", answers),
                            ("rules", rules.as_dict()), ("vendor_evidence", vendor_stats), ("ready", True)):
            save_document(connection, name, value)
        connection.commit()
        return answers, summary, diagnostics, vendor_stats
    finally:
        connection.close()
