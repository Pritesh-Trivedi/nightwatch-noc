import csv
from pathlib import Path
import pytest
from backend.config import timestamp
from backend.pipeline.cleaning import KPI_FIELDS
from backend.pipeline.reader import CELL_FIELDS, MAINTENANCE_FIELDS
from backend.pipeline.runner import run_pipeline


def write_csv(path, fields, rows):
    with Path(path).open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def kpi(cell="C1", interval=0, seq=1, counter=100, prb="10", avail=300):
    return dict(zip(KPI_FIELDS, (seq, timestamp(interval), cell, counter, prb, 5, 0, 10, avail)))


@pytest.fixture(scope="session")
def synthetic_root(tmp_path_factory):
    root = tmp_path_factory.mktemp("feed")
    # Exercise automatic discovery under data/ as well as root fixtures elsewhere.
    data = root / "data"
    data.mkdir()
    cells = [dict(zip(CELL_FIELDS, ("C1", "S1", "CL-01", "ALPHA", 700, "active", ""))),
             dict(zip(CELL_FIELDS, ("C2", "S1", "CL-01", "CHARLIE", 1800, "active", ""))),
             dict(zip(CELL_FIELDS, ("C3", "S2", "CL-02", "BRAVO", 2300, "decommissioned", timestamp(1))))]
    write_csv(data / "cells.csv", CELL_FIELDS, cells)
    write_csv(data / "maintenance.csv", MAINTENANCE_FIELDS,
              [dict(zip(MAINTENANCE_FIELDS, ("T1", "S1", "Test", "2026-12-07 05:30", "2026-12-07 06:30")))])
    rows = [kpi(interval=2, seq=3, counter=180, prb="99", avail=0),
            kpi(interval=0, seq=1, counter=100, prb=""),
            kpi(interval=1, seq=2, counter=120, avail=300),
            kpi(interval=1, seq=4, counter=150, prb="0", avail=0),
            kpi(cell="C2", interval=0, seq=5, counter=1000, prb="0.5"),
            kpi(cell="C2", interval=1, seq=6, counter=1010, prb="0"),
            kpi(cell="C2", interval=3, seq=7, counter=10, prb=""),
            kpi(cell="C3", interval=0, seq=8, counter=10, prb="0.5")]
    write_csv(data / "kpi_5min.csv", KPI_FIELDS, rows)
    return root


@pytest.fixture(scope="session")
def synthetic_database(synthetic_root, tmp_path_factory):
    database = tmp_path_factory.mktemp("published") / "nightwatch.db"
    run_pipeline(synthetic_root, database, workers=1, artifacts=False, verbose=False)
    return database
