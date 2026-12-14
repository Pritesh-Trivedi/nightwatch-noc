from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import shutil
import sqlite3
import pytest
from fastapi.testclient import TestClient
from backend.main import create_app
from backend.database import read_database


@pytest.fixture()
def client(synthetic_database):
    with TestClient(create_app(synthetic_database)) as instance:
        yield instance


def test_not_ready_does_not_create_database(tmp_path):
    path = tmp_path / "absent.db"
    with TestClient(create_app(path)) as client:
        assert client.get("/api/health").status_code == 503
        assert client.get("/api/summary").status_code == 503
    assert not path.exists()


def test_request_connection_can_cross_fastapi_threadpool_threads(synthetic_database):
    with read_database(synthetic_database) as db, ThreadPoolExecutor(max_workers=1) as pool:
        assert pool.submit(lambda: db.execute("SELECT COUNT(*) FROM cells").fetchone()[0]).result() == 3


def test_health_rejects_missing_required_results(synthetic_database, tmp_path):
    broken = tmp_path / "broken.db"
    shutil.copyfile(synthetic_database, broken)
    with sqlite3.connect(broken) as db:
        db.execute("DROP TABLE readings")
    with TestClient(create_app(broken)) as client:
        assert client.get("/api/health").status_code == 503


def test_concurrent_requests(client):
    paths = ["/api/health", "/api/summary", "/api/cells/C1/history", "/api/snapshot?interval=2"] * 5
    with ThreadPoolExecutor(max_workers=8) as pool:
        assert all(response.status_code == 200 for response in pool.map(client.get, paths))


def test_health_cells_summary_and_endpoints(client):
    assert client.get("/api/health").json() == {"status": "ready"}
    assert len(client.get("/api/cells").json()) == 3
    summary = client.get("/api/summary").json()
    assert summary["clean_readings"] == 7
    incidents = client.get("/api/incidents").json()
    assert len(incidents) == 1 and incidents[0]["classification"] == "planned"
    assert incidents[0]["maintenance_ticket"] == "T1"
    assert client.get("/api/sleeping-cells").json() == []
    diagnostics = client.get("/api/diagnostics").json()
    assert diagnostics["benchmarks"] == []
    assert diagnostics["missing_prb_readings"] == 2


@pytest.mark.parametrize("interval", [-1, 576, "abc", 1.5])
def test_snapshot_invalid_interval(client, interval):
    assert client.get("/api/snapshot", params={"interval": interval}).status_code == 422


def test_snapshot_counts_and_nulls(client):
    timeline = client.get("/api/timeline").json()
    assert len(timeline) == 576
    for interval in (0, 1, 2, 288, 575):
        snapshot = client.get("/api/snapshot", params={"interval": interval}).json()
        counts = Counter(c["state"] for c in snapshot["cells"])
        assert len(snapshot["cells"]) == 3
        for state in ("available", "down", "sleeping", "missing", "decommissioned"):
            assert counts[state] == timeline[interval][state + "_cells"]
    cells = {c["cell_id"]: c for c in client.get("/api/snapshot?interval=2").json()["cells"]}
    assert cells["C2"]["state"] == "missing" and cells["C2"]["traffic_gb"] is None
    assert cells["C3"]["state"] == "decommissioned" and cells["C3"]["avail_sec"] is None


def test_history_complete_and_unknown_404(client):
    history = client.get("/api/cells/C1/history").json()
    assert len(history["readings"]) == 576
    assert history["readings"][0]["traffic_gb"] == 0
    assert history["readings"][3]["traffic_gb"] is None
    assert history["readings"][3]["state"] == "missing"
    assert client.get("/api/cells/UNKNOWN/history").status_code == 404
