import csv
from pathlib import Path
import sqlite3
from unittest.mock import patch
import pytest
from fastapi.testclient import TestClient
from backend.apply_change_request import apply_change, sha256
from backend.database import read_database, document
from backend.pipeline.cleaning import KPI_FIELDS
from backend.pipeline.incidents import cell_incidents, merge_site_incidents, classify
from backend.config import timestamp
from backend.verify_change_request import verify_change
from backend.main import create_app
from conftest import write_csv, kpi


def late_file(tmp_path, rows):
    path = tmp_path / "late.csv"
    write_csv(path, KPI_FIELDS, rows)
    return path


def delta_rows(database, cell):
    with read_database(database) as db:
        return [tuple(r) for r in db.execute("SELECT interval,dl_bytes_total,traffic_bytes,counter_reset,avail_sec FROM readings WHERE cell_id=? ORDER BY interval", (cell,))]


def test_incremental_insert_replace_ignore_duplicates_and_no_source_reread(synthetic_database, tmp_path):
    original_hash = sha256(synthetic_database)
    rows = [kpi(cell="C2", interval=2, seq=99, counter=1020, prb="0.5"),
            kpi(cell="C2", interval=2, seq=99, counter=1020, prb="0.5"),
            kpi(cell="C1", interval=1, seq=100, counter=50, avail=300),
            kpi(cell="C1", interval=2, seq=1, counter=999, avail=300)]
    source = late_file(tmp_path, rows)
    original_open = Path.open
    opened = []

    def guard(path, *args, **kwargs):
        opened.append(path.name)
        assert path.name != "kpi_5min.csv", "Original feed reread"
        return original_open(path, *args, **kwargs)

    with patch.object(Path, "open", guard):
        result = apply_change(source, synthetic_database, tmp_path / "updated")
    evidence = result["evidence"]
    assert (evidence["inserted_readings"], evidence["replaced_readings"], evidence["ignored_readings"]) == (1, 1, 2)
    assert evidence["traffic_cells_recalculated"] == 2
    assert evidence["incident_cell_histories_scanned"] == 3
    assert sha256(synthetic_database) == original_hash
    assert delta_rows(tmp_path / "updated/nightwatch.db", "C1") == [(0,100,0,0,300),(1,50,50,1,300),(2,180,130,0,0)]
    assert delta_rows(tmp_path / "updated/nightwatch.db", "C2") == [(0,1000,0,0,300),(1,1010,10,0,300),(2,1020,10,0,300),(3,10,10,1,300)]
    assert "kpi_5min.csv" not in opened
    assert verify_change(tmp_path / "updated/nightwatch.db", synthetic_database, source)["status"] == "passed"


def test_inserting_between_readings_changes_successor_delta_and_removes_reset(synthetic_database, tmp_path):
    # C2 has 1000,1010,missing,10. Replacing the last counter removes its reset;
    # inserting 1020 means the revised last delta must be 40, not the old 10 or 50.
    source = late_file(tmp_path, [kpi(cell="C2", interval=3, seq=100, counter=1060, prb=".5"),
                                  kpi(cell="C2", interval=2, seq=99, counter=1020, prb=".5")])
    apply_change(source, synthetic_database, tmp_path / "updated")
    assert delta_rows(tmp_path / "updated/nightwatch.db", "C2")[-2:] == [(2,1020,10,0,300),(3,1060,40,0,300)]


def test_lower_inserted_counter_introduces_additional_reset(synthetic_database, tmp_path):
    source = late_file(tmp_path, [kpi(cell="C2", interval=2, seq=99, counter=500, prb=".5")])
    apply_change(source, synthetic_database, tmp_path / "updated")
    assert delta_rows(tmp_path / "updated/nightwatch.db", "C2")[-2:] == [(2,500,500,1,300),(3,10,10,1,300)]


@pytest.mark.parametrize("late,expected", [([], 0),
    ([kpi(cell="C1", interval=3, seq=99, counter=200, avail=0)], 1),
    ([kpi(cell="C1", interval=3, seq=99, counter=200, avail=0), kpi(cell="C1", interval=2, seq=100, counter=180, avail=300)], 0),
    ([kpi(cell="C2", interval=2, seq=99, counter=1020, prb=".5")], 0)])
def test_global_three_interval_threshold_extending_and_breaking_runs(synthetic_database, tmp_path, late, expected):
    source = late_file(tmp_path, late)
    apply_change(source, synthetic_database, tmp_path / "updated")
    with read_database(tmp_path / "updated/nightwatch.db") as db:
        incidents = document(db, "incidents")
        assert len(incidents) == expected
        assert document(db, "rules")["min_down_intervals"] == 3
        if expected:
            assert incidents[0]["duration_minutes"] == 15
            assert incidents[0]["classification"] == "planned"
            assert incidents[0]["maintenance_ticket"] == "T1"


@pytest.mark.parametrize("slots,qualifies", [(2, False), (3, True), (4, True)])
def test_revised_minimum_duration(slots, qualifies):
    cell = {"cell_id": "C", "site_id": "S", "decommissioned_at": None}
    assert bool(cell_incidents(cell, [{"interval":i,"avail_sec":0} for i in range(slots)], 3)) == qualifies


def test_revised_merge_and_maintenance_partial_overlap():
    def run(cell, start):
        return cell_incidents({"cell_id":cell,"site_id":"S","decommissioned_at":None},
                              [{"interval":i,"avail_sec":0} for i in range(start,start+3)],3)
    merged = merge_site_incidents(run("A",0)+run("B",2)+run("C",4))
    assert len(merged) == 1 and merged[0]["end"] == 7
    windows = [{"site_id":"S","ticket":"T","start_ist":"2026-12-07 05:30","end_ist":"2026-12-07 06:00"}]
    assert classify(merged[0],windows) == ("unplanned",None)
    windows[0]["end_ist"] = "2026-12-07 06:05"
    assert classify(merged[0],windows) == ("planned","T")


def test_reruns_preserve_baseline_and_identical_answers_and_clean_results(synthetic_database, tmp_path):
    source = late_file(tmp_path,[kpi(cell="C1",interval=3,seq=99,counter=200,avail=0)])
    before = sha256(synthetic_database)
    first = apply_change(source,synthetic_database,tmp_path/"first")
    second = apply_change(source,synthetic_database,tmp_path/"second")
    third = apply_change(source,synthetic_database,tmp_path/"first")
    assert first["answers"] == second["answers"] == third["answers"]
    assert first["revised_summary"] == second["revised_summary"] == third["revised_summary"]
    assert sha256(synthetic_database) == before
    with read_database(tmp_path/"first/nightwatch.db") as a, read_database(tmp_path/"second/nightwatch.db") as b:
        for name in ("summary","incidents","timeline","sleeping-cells","answers","revised_answers","rules"):
            assert document(a,name) == document(b,name)
    # A1-A5 continue to describe the original synthetic baseline, not the revised feed.
    with read_database(synthetic_database) as base:
        assert all(first["answers"][f"A{i}"] == document(base,"answers")[f"A{i}"] for i in range(1,6))


def test_protected_baseline_destination_rejected(synthetic_database, tmp_path):
    with pytest.raises(ValueError,match="protected baseline"):
        apply_change(late_file(tmp_path,[]),synthetic_database,synthetic_database.parent)


def test_api_versions_keep_baseline_default_and_expose_comparison(synthetic_database,tmp_path):
    source=late_file(tmp_path,[kpi(cell="C1",interval=3,seq=99,counter=200,avail=0)])
    apply_change(source,synthetic_database,tmp_path/"revised")
    with TestClient(create_app(synthetic_database,tmp_path/"revised/nightwatch.db")) as client:
        baseline=client.get("/api/summary").json()
        revised=client.get("/api/summary?dataset=revised").json()
        assert baseline["clean_readings"]==7 and revised["clean_readings"]==8
        assert set(baseline)==set(revised)
        for endpoint in ("health","cells","timeline","snapshot","incidents","sleeping-cells","cells/C1/history","diagnostics"):
            assert client.get(f"/api/{endpoint}?dataset=revised").status_code==200
        comparison=client.get("/api/change-request").json()
        assert comparison["baseline"]==baseline and comparison["revised"]==revised
        assert comparison["assessment_answers"]["A1"]==7
        assert comparison["assessment_answers"]["A7"]==0
        assert comparison["execution"]["elapsed_seconds"]>0
        assert client.get("/api/summary?dataset=unknown").status_code==422
        assert client.get("/api/diagnostics?dataset=revised").json()["benchmarks"]==[]


def test_missing_revised_publication_does_not_break_baseline(synthetic_database,tmp_path):
    with TestClient(create_app(synthetic_database,tmp_path/"missing.db")) as client:
        assert client.get("/api/health").status_code==200
        assert client.get("/api/health?dataset=revised").status_code==503
        assert client.get("/api/change-request").status_code==503
