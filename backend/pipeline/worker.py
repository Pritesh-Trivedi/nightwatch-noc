"""Top-level spawn-safe worker: exclusive SQLite writer and cell calculations."""
import json
import sqlite3
import traceback
from backend.pipeline.cleaning import READINGS_SCHEMA, UPSERT, parse_reading
from backend.pipeline.traffic import calculate_traffic
from backend.pipeline.incidents import cell_incidents
from backend.pipeline.sleeping import detect_sleeping


def worker_main(index, queue, reports, path, cells, rules):
    connection = None
    try:
        connection = sqlite3.connect(path)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA journal_mode=DELETE")
        connection.executescript(READINGS_SCHEMA + "CREATE TABLE evidence(kind TEXT, payload TEXT);")
        while True:
            batch = queue.get()
            if batch is None:
                break
            parsed = []
            for line_number, row in batch:
                try:
                    parsed.append(parse_reading(row, cells))
                except Exception as error:
                    raise ValueError(f"CSV line {line_number}, cell {row.get('cell_id')}: {error}") from error
            with connection:
                connection.executemany(UPSERT, parsed)
        clean = connection.execute("SELECT COUNT(*) FROM readings").fetchone()[0]
        reports.put({"kind": "staged", "worker": index, "clean": clean})
        for cell_id, cell in sorted(cells.items()):
            # At most 576 records per cell; no entire-feed materialization.
            rows = calculate_traffic([dict(r) for r in connection.execute(
                "SELECT * FROM readings WHERE cell_id=? ORDER BY interval", (cell_id,))])
            with connection:
                connection.executemany("UPDATE readings SET traffic_bytes=?, counter_reset=?, contiguous=? "
                                       "WHERE cell_id=? AND interval=?",
                                       ((r["traffic_bytes"], r["counter_reset"], r["contiguous"], cell_id, r["interval"]) for r in rows))
                evidence = [("incident", json.dumps(r)) for r in cell_incidents(cell, rows, rules.min_down_intervals)]
                evidence += [("sleeping", json.dumps(r)) for r in detect_sleeping(cell, rows, rules)]
                connection.executemany("INSERT INTO evidence VALUES (?, ?)", evidence)
        connection.close()
        connection = None
        reports.put({"kind": "done", "worker": index})
    except BaseException:
        reports.put({"kind": "error", "worker": index, "traceback": traceback.format_exc()})
        raise
    finally:
        if connection is not None:
            connection.close()
