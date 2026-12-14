"""Validate complete readings and replace duplicates atomically."""
import math
from backend.config import VENDOR_MULTIPLIERS, interval_of, timestamp

KPI_FIELDS = ["ingest_seq", "ts", "cell_id", "dl_bytes_total", "prb_util", "rrc_conn",
              "drop_calls", "call_attempts", "avail_sec"]

READINGS_SCHEMA = """
CREATE TABLE readings (
    cell_id TEXT NOT NULL, interval INTEGER NOT NULL, ts TEXT NOT NULL,
    ingest_seq INTEGER NOT NULL, dl_bytes_total INTEGER NOT NULL,
    prb_raw REAL, rrc_conn INTEGER NOT NULL, drop_calls INTEGER NOT NULL,
    call_attempts INTEGER NOT NULL, avail_sec INTEGER NOT NULL,
    traffic_bytes INTEGER NOT NULL DEFAULT 0, prb_pct REAL,
    counter_reset INTEGER NOT NULL DEFAULT 0, contiguous INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (cell_id, interval)
) WITHOUT ROWID;
"""

UPSERT = """
INSERT INTO readings (cell_id, interval, ts, ingest_seq, dl_bytes_total, prb_raw,
                      rrc_conn, drop_calls, call_attempts, avail_sec, prb_pct)
VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
ON CONFLICT(cell_id, interval) DO UPDATE SET
    ts=excluded.ts, ingest_seq=excluded.ingest_seq, dl_bytes_total=excluded.dl_bytes_total,
    prb_raw=excluded.prb_raw, rrc_conn=excluded.rrc_conn, drop_calls=excluded.drop_calls,
    call_attempts=excluded.call_attempts, avail_sec=excluded.avail_sec, prb_pct=excluded.prb_pct
WHERE excluded.ingest_seq > readings.ingest_seq
"""


def normalize_prb(raw, vendor):
    if raw is None or str(raw).strip() == "":
        return None
    value = float(raw) * VENDOR_MULTIPLIERS[vendor]
    if not math.isfinite(value) or not 0 <= value <= 100:
        raise ValueError(f"Invalid {vendor} normalized PRB: {value}")
    return value


def parse_reading(row, cells):
    cell = cells[row["cell_id"]]
    interval = interval_of(row["ts"])
    integers = {key: int(row[key]) for key in
                ("ingest_seq", "dl_bytes_total", "rrc_conn", "drop_calls", "call_attempts", "avail_sec")}
    if any(value < 0 for value in integers.values()) or integers["avail_sec"] > 300:
        raise ValueError("Negative counter/measurement or availability outside 0..300")
    # SQLite INTEGER and all traffic calculations use signed 64-bit integer bytes.
    if any(value > 2**63 - 1 for value in integers.values()):
        raise ValueError("Integer measurement exceeds SQLite's signed 64-bit range")
    prb_pct = normalize_prb(row["prb_util"], cell["vendor"])
    raw = None if prb_pct is None else float(row["prb_util"])
    return (row["cell_id"], interval, timestamp(interval), integers["ingest_seq"],
            integers["dl_bytes_total"], raw, integers["rrc_conn"], integers["drop_calls"],
            integers["call_attempts"], integers["avail_sec"], prb_pct)
