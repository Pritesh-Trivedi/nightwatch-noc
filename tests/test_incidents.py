import pytest
from backend.config import timestamp
from backend.pipeline.incidents import cell_incidents, merge_site_incidents, classify, ist_to_utc, active_at

CELL = {"cell_id": "C1", "site_id": "S1", "decommissioned_at": None}


@pytest.mark.parametrize("readings,expected", [([(0, 0)], []), ([(0, 0), (1, 0)], [(0, 2)]),
    ([(0, 0), (2, 0)], []), ([(0, 0), (1, 1), (2, 0)], []),
    ([(0, 0), (1, 0), (3, 0)], [(0, 2)]), ([(574, 0), (575, 0)], [(574, 576)])])
def test_cell_run_rules(readings, expected):
    result = cell_incidents(CELL, [{"interval": i, "avail_sec": a} for i, a in readings])
    assert [(r["start"], r["end"]) for r in result] == expected


def incident(start, end, cell="C1", site="S1"):
    return {"site_id": site, "start": start, "end": end, "affected_cells": [cell]}


def test_transitive_overlap_merges_and_adjacency_stays_separate():
    result = merge_site_incidents([incident(6, 8, "C3"), incident(0, 4), incident(3, 7, "C2"),
                                   incident(8, 10, "C4"), incident(0, 4, "D1", "S2")])
    assert [(r["site_id"], r["start"], r["end"]) for r in result] == [("S1", 0, 8), ("S1", 8, 10), ("S2", 0, 4)]
    assert result[0]["affected_cells"] == ["C1", "C2", "C3"]


def test_isolated_down_reading_cannot_extend_other_cell_incident():
    qualifying = cell_incidents(CELL, [{"interval": 0, "avail_sec": 0}, {"interval": 1, "avail_sec": 0}])
    isolated = cell_incidents({**CELL, "cell_id": "C2"}, [{"interval": 2, "avail_sec": 0}])
    assert merge_site_incidents(qualifying + isolated) == [incident(0, 2)]


@pytest.mark.parametrize("start,end,planned", [(0, 12, True), (1, 13, False), (12, 14, False)])
def test_maintenance_requires_full_containment(start, end, planned):
    maintenance = [{"ticket": "T1", "site_id": "S1", "start_ist": "2026-12-07 05:30", "end_ist": "2026-12-07 06:30"}]
    assert classify(incident(start, end), maintenance) == (("planned", "T1") if planned else ("unplanned", None))


def test_two_adjacent_maintenance_windows_do_not_jointly_contain_incident():
    windows = [{"ticket": "T1", "site_id": "S1", "start_ist": "2026-12-07 05:30", "end_ist": "2026-12-07 06:00"},
               {"ticket": "T2", "site_id": "S1", "start_ist": "2026-12-07 06:00", "end_ist": "2026-12-07 06:30"}]
    assert classify(incident(3, 9), windows) == ("unplanned", None)


def test_ist_conversion_crosses_calendar_boundary():
    assert ist_to_utc("2026-12-08 02:30").isoformat() == "2026-12-07T21:00:00+00:00"


def test_decommissioned_boundary_is_expected_silence():
    cell = {**CELL, "decommissioned_at": timestamp(1)}
    assert active_at(cell, 0) and not active_at(cell, 1)
    assert cell_incidents(cell, [{"interval": 0, "avail_sec": 0}, {"interval": 1, "avail_sec": 0}]) == []
