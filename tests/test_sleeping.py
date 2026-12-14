import pytest
from backend.config import Rules, timestamp
from backend.pipeline.sleeping import detect_sleeping

CELL = {"cell_id": "C1", "site_id": "S1", "cluster": "CL-01", "decommissioned_at": None}


def sample(interval, traffic, **changes):
    return {"interval": interval, "traffic_bytes": traffic, "avail_sec": 300,
            "contiguous": 1, "counter_reset": 0, **changes}


def feed(baseline=100_000_000, day2=0):
    return [sample(i, baseline) for i in range(10, 16)] + [sample(i + 288, day2) for i in range(10, 16)]


def test_sustained_available_zero_traffic_is_sleeping():
    result = detect_sleeping(CELL, feed())
    assert len(result) == 1
    assert result[0]["duration_minutes"] == 30
    assert result[0]["day1_traffic_gb"] == 0.6
    assert result[0]["day2_traffic_gb"] == 0
    assert result[0]["availability_pct"] == 100


@pytest.mark.parametrize("baseline,day2", [(0, 0), (1000, 0), (100_000_000, 10_000_000)])
def test_naturally_quiet_or_normal_variation_is_not_sleeping(baseline, day2):
    assert detect_sleeping(CELL, feed(baseline, day2)) == []


@pytest.mark.parametrize("changes", [{"avail_sec": 0}, {"avail_sec": 299}, {"contiguous": 0}, {"counter_reset": 1}])
def test_ambiguous_or_down_interval_breaks_run(changes):
    rows = feed()
    rows[8].update(changes)
    assert detect_sleeping(CELL, rows) == []


def test_missing_reading_breaks_run():
    rows = feed()
    del rows[8]
    assert detect_sleeping(CELL, rows) == []


def test_decommissioned_cell_not_flagged():
    assert detect_sleeping({**CELL, "decommissioned_at": timestamp(288)}, feed()) == []


def test_multiple_runs_preserve_separate_evidence():
    rows = feed() + [sample(i, 100_000_000) for i in range(20, 26)] + [sample(i + 288, 0) for i in range(20, 26)]
    assert len(detect_sleeping(CELL, rows)) == 2


def test_thresholds_configurable():
    assert detect_sleeping(CELL, feed(day2=3_000_000)) == []
    assert len(detect_sleeping(CELL, feed(day2=3_000_000), Rules(sleep_max_ratio=0.05))) == 1
