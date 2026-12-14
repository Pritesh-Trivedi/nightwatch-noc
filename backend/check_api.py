"""Live integration checks without a browser or external HTTP dependency."""
import argparse
from collections import Counter
import json
from urllib.error import HTTPError
from urllib.request import urlopen
from backend.config import OUTPUT


def check(base="http://localhost:8000"):
    def get(path):
        with urlopen(base + path, timeout=15) as response:
            assert response.status == 200
            return json.load(response)

    assert get("/api/health") == {"status": "ready"}
    summary = get("/api/summary")
    assert len(get("/api/cells")) == summary["total_cells"]
    timeline = get("/api/timeline")
    assert len(timeline) == 576
    intervals = (0, 242, 288, 345, 400, 575)
    for interval in intervals:
        snapshot = get(f"/api/snapshot?interval={interval}")
        assert len(snapshot["cells"]) == summary["total_cells"]
        counts = Counter(c["state"] for c in snapshot["cells"])
        for state in ("available", "down", "sleeping", "missing", "decommissioned"):
            assert counts[state] == timeline[interval][state + "_cells"]
        assert snapshot["ts"] == timeline[interval]["ts"]
    suspects = get("/api/sleeping-cells")
    assert len({r["cell_id"] for r in suspects}) == summary["sleeping_cells"]
    for cell in get("/api/cells"):
        if cell["cell_id"] not in {r["cell_id"] for r in suspects} and not cell["decommissioned_at"]:
            continue
        history = get(f"/api/cells/{cell['cell_id']}/history")
        assert len(history["readings"]) == 576
        if cell["decommissioned_at"]:
            assert history["readings"][-1]["state"] == "decommissioned"
    incidents = get("/api/incidents")
    assert len(incidents) == summary["planned_incidents"] + summary["unplanned_incidents"]
    diagnostics = get("/api/diagnostics")
    assert diagnostics["clean_readings"] == summary["clean_readings"]
    for path, expected in (("/api/snapshot?interval=-1", 422), ("/api/snapshot?interval=576", 422),
                           ("/api/cells/UNKNOWN/history", 404)):
        try:
            get(path)
        except HTTPError as error:
            assert error.code == expected
        else:
            raise AssertionError(f"Expected HTTP {expected} for {path}")
    return {"status": "passed", "base_url": base, "endpoints_checked": 9,
            "snapshot_intervals_checked": list(intervals), "total_cells": summary["total_cells"],
            "timeline_intervals": len(timeline), "sleeping_runs": len(suspects),
            "benchmark_measurements": len(diagnostics["benchmarks"])}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base", default="http://localhost:8000")
    result = check(parser.parse_args().base)
    (OUTPUT / "api_verification.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
    print(json.dumps(result, indent=2))
