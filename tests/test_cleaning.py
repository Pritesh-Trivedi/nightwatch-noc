import sqlite3
import pytest
from backend.pipeline.cleaning import READINGS_SCHEMA, UPSERT, parse_reading, normalize_prb
from conftest import kpi


def test_duplicate_winner_replaces_entire_row():
    cells = {"C1": {"vendor": "ALPHA"}}
    with sqlite3.connect(":memory:") as db:
        db.executescript(READINGS_SCHEMA)
        db.executemany(UPSERT, [parse_reading(kpi(seq=10, counter=200, prb="", avail=0), cells),
                               parse_reading(kpi(seq=5, counter=100, prb="50", avail=300), cells)])
        assert db.execute("SELECT COUNT(*) FROM readings").fetchone()[0] == 1
        assert db.execute("SELECT ingest_seq,dl_bytes_total,prb_raw,avail_sec FROM readings").fetchone() == (10, 200, None, 0)


@pytest.mark.parametrize("raw,vendor,expected", [("", "ALPHA", None), ("0", "BRAVO", 0),
                         ("0.5", "BRAVO", 0.5), ("0.5", "ALPHA", 0.5), ("0.5", "CHARLIE", 50),
                         ("99.5", "BRAVO", 99.5), ("0", "CHARLIE", 0)])
def test_vendor_normalization(raw, vendor, expected):
    assert normalize_prb(raw, vendor) == expected


@pytest.mark.parametrize("raw,vendor", [("nan", "ALPHA"), ("inf", "ALPHA"), ("-1", "BRAVO"), ("1.1", "CHARLIE")])
def test_invalid_prb_is_reported(raw, vendor):
    with pytest.raises(ValueError):
        normalize_prb(raw, vendor)


@pytest.mark.parametrize("changes", [{"avail_sec": "301"}, {"dl_bytes_total": "-1"}, {"rrc_conn": "x"},
                                    {"ts": "2026-12-07T00:01:00Z"}, {"ts": "2026-12-09T00:00:00Z"}])
def test_invalid_reading_is_reported(changes):
    with pytest.raises(ValueError):
        parse_reading({**kpi(), **changes}, {"C1": {"vendor": "ALPHA"}})
