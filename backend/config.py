"""Feed boundaries and configurable, documented detection rules."""
from dataclasses import asdict, dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "output"
DATABASE = OUTPUT / "nightwatch.db"
START = datetime(2026, 12, 7, tzinfo=timezone.utc)
INTERVAL_SECONDS = 300
INTERVALS = 576
DAY_INTERVALS = 288
VENDOR_MULTIPLIERS = {"ALPHA": 1, "BRAVO": 1, "CHARLIE": 100}


def parse_utc(value):
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        raise ValueError(f"UTC timestamp needs an explicit timezone: {value}")
    return parsed.astimezone(timezone.utc)


def interval_of(value):
    offset = (parse_utc(value) - START).total_seconds()
    if offset % INTERVAL_SECONDS or not 0 <= offset < INTERVALS * INTERVAL_SECONDS:
        raise ValueError(f"Timestamp outside feed or off five-minute grid: {value}")
    return int(offset // INTERVAL_SECONDS)


def timestamp(interval):
    return (START + timedelta(seconds=INTERVAL_SECONDS * interval)).isoformat().replace("+00:00", "Z")


@dataclass(frozen=True)
class Rules:
    min_down_intervals: int = 2
    sleep_min_intervals: int = 6
    sleep_max_ratio: float = 0.02
    sleep_min_day1_bytes: int = 1_000_000
    sleep_min_avail_sec: int = 300

    def __post_init__(self):
        if self.min_down_intervals < 2 or self.sleep_min_intervals < 2:
            raise ValueError("Incident and sleeping runs need at least two intervals")
        if not 0 <= self.sleep_max_ratio < 1 or self.sleep_min_day1_bytes <= 0:
            raise ValueError("Invalid sleeping ratio or baseline traffic floor")
        if not 1 <= self.sleep_min_avail_sec <= 300:
            raise ValueError("Sleeping availability threshold must be in 1..300")

    def as_dict(self):
        return asdict(self)
