import pytest
from backend.pipeline.traffic import traffic_delta, calculate_traffic


@pytest.mark.parametrize("previous,current,expected", [(None, 999, (0, False)), (100, 150, (50, False)),
                         (150, 20, (20, True)), (100, 100, (0, False)), (0, 0, (0, False)),
                         (9_000_000_000_000_000, 9_000_000_000_000_001, (1, False))])
def test_integer_deltas(previous, current, expected):
    assert traffic_delta(previous, current) == expected


def test_missing_reading_uses_previous_available_counter_without_interpolation():
    rows = calculate_traffic([{"interval": 0, "dl_bytes_total": 100}, {"interval": 3, "dl_bytes_total": 170}])
    assert [r["traffic_bytes"] for r in rows] == [0, 70]
    assert [r["contiguous"] for r in rows] == [0, 0]
