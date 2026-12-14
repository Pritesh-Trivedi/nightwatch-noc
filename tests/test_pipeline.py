import json
import sqlite3
import pytest
from backend.database import read_database, document
from backend.pipeline.runner import run_pipeline
from backend.pipeline.runner import publish_database
from backend.pipeline.reader import CELL_FIELDS, MAINTENANCE_FIELDS
from backend.pipeline.cleaning import KPI_FIELDS
from backend.verify import verify
from conftest import kpi, write_csv


def test_out_of_order_dedup_and_full_winner(synthetic_database):
    with read_database(synthetic_database) as db:
        rows = [tuple(r) for r in db.execute("SELECT interval,dl_bytes_total,traffic_bytes,prb_pct,avail_sec "
                                           "FROM readings WHERE cell_id='C1' ORDER BY interval")]
        assert rows == [(0, 100, 0, None, 300), (1, 150, 50, 0, 0), (2, 180, 30, 99, 0)]
        summary = document(db, "summary")
        assert summary["raw_readings"] == 8 and summary["clean_readings"] == 7
        assert summary["duplicate_readings"] == 1
        assert summary["counter_resets"] == 1
        assert summary["total_traffic_gb"] == 100 / 1e9
        assert summary["mean_prb_pct"] == pytest.approx((0 + 99 + 50 + 0 + 0.5) / 5)
        # First event sets maximum=2; five following events are earlier, then event 3
        # advances the maximum and the final event 0 is the sixth late arrival.
        assert document(db, "diagnostics")["late_readings"] == 6


def test_independent_verification(synthetic_database):
    assert verify(synthetic_database)["status"] == "passed"


def test_worker_count_determinism(synthetic_root, synthetic_database, tmp_path):
    other = tmp_path / "four.db"
    run_pipeline(synthetic_root, other, workers=4, artifacts=False, verbose=False)
    with read_database(synthetic_database) as one, read_database(other) as four:
        assert [tuple(r) for r in one.execute("SELECT * FROM documents ORDER BY name")] == [tuple(r) for r in four.execute("SELECT * FROM documents ORDER BY name")]
        assert [tuple(r) for r in one.execute("SELECT * FROM readings ORDER BY cell_id,interval")] == [tuple(r) for r in four.execute("SELECT * FROM readings ORDER BY cell_id,interval")]


def test_worker_validation_failure_propagates_without_replacing_published_database(tmp_path):
    write_csv(tmp_path / "cells.csv", CELL_FIELDS, [dict(zip(CELL_FIELDS, ("C1", "S1", "CL-01", "ALPHA", 700, "active", "")))])
    write_csv(tmp_path / "maintenance.csv", MAINTENANCE_FIELDS, [])
    # More than a queue's worth ensures supervision works even under backpressure.
    write_csv(tmp_path / "kpi_5min.csv", KPI_FIELDS, [kpi(avail=999)] * 4000)
    database = tmp_path / "published.db"
    database.write_bytes(b"existing publication sentinel")
    with pytest.raises(RuntimeError, match="Worker"):
        run_pipeline(tmp_path, database, workers=1, artifacts=False, verbose=False)
    assert database.read_bytes() == b"existing publication sentinel"


def test_unknown_cell_is_not_silently_discarded(tmp_path):
    write_csv(tmp_path / "cells.csv", CELL_FIELDS, [dict(zip(CELL_FIELDS, ("C1", "S1", "CL-01", "ALPHA", 700, "active", "")))])
    write_csv(tmp_path / "maintenance.csv", MAINTENANCE_FIELDS, [])
    write_csv(tmp_path / "kpi_5min.csv", KPI_FIELDS, [kpi(cell="UNKNOWN")])
    with pytest.raises(ValueError, match="line 2"):
        run_pipeline(tmp_path, tmp_path / "bad.db", workers=1, artifacts=False, verbose=False)


def test_publication_retries_a_transient_windows_reader_lock(tmp_path, monkeypatch):
    import os
    source, destination = tmp_path / "new.db", tmp_path / "live.db"
    source.write_bytes(b"complete new results")
    destination.write_bytes(b"complete previous results")
    actual_replace = os.replace
    attempts = []

    def locked_once(src, dst):
        attempts.append(1)
        if len(attempts) == 1:
            assert destination.read_bytes() == b"complete previous results"
            raise PermissionError("Windows read handle still open")
        return actual_replace(src, dst)

    monkeypatch.setattr("backend.pipeline.runner.os.replace", locked_once)
    publish_database(source, destination)
    assert len(attempts) == 2
    assert destination.read_bytes() == b"complete new results"
