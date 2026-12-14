"""The fixed frontend API contract, also exposed through /docs."""
from typing import Literal, Optional
from pydantic import BaseModel

State = Literal["available", "down", "sleeping", "missing", "decommissioned"]


class Health(BaseModel):
    status: Literal["ready"]


class Summary(BaseModel):
    total_cells: int
    total_sites: int
    raw_readings: int
    clean_readings: int
    duplicate_readings: int
    total_traffic_gb: float
    mean_prb_pct: Optional[float]
    planned_incidents: int
    unplanned_incidents: int
    sleeping_cells: int
    counter_resets: int
    start_ts: str
    end_ts: str
    total_intervals: int


class Cell(BaseModel):
    cell_id: str
    site_id: str
    cluster: str
    vendor: str
    band_mhz: int
    status: str
    decommissioned_at: Optional[str]


class TimelinePoint(BaseModel):
    interval: int
    ts: str
    traffic_gb: float
    mean_prb_pct: Optional[float]
    available_cells: int
    down_cells: int
    missing_cells: int
    sleeping_cells: int
    decommissioned_cells: int


class SnapshotCell(BaseModel):
    cell_id: str
    site_id: str
    cluster: str
    vendor: str
    state: State
    traffic_gb: Optional[float]
    prb_pct: Optional[float]
    avail_sec: Optional[int]
    rrc_conn: Optional[int]


class Snapshot(BaseModel):
    interval: int
    ts: str
    cells: list[SnapshotCell]


class Incident(BaseModel):
    incident_id: str
    site_id: str
    cluster: str
    start_ts: str
    end_ts: str
    duration_minutes: int
    classification: Literal["planned", "unplanned"]
    affected_cells: list[str]
    maintenance_ticket: Optional[str]


class SleepingCell(BaseModel):
    cell_id: str
    site_id: str
    cluster: str
    start_ts: str
    end_ts: str
    duration_minutes: int
    day1_traffic_gb: float
    day2_traffic_gb: float
    availability_pct: float
    reason: str


class HistoryPoint(BaseModel):
    interval: int
    ts: str
    traffic_gb: Optional[float]
    prb_pct: Optional[float]
    avail_sec: Optional[int]
    rrc_conn: Optional[int]
    state: State


class History(BaseModel):
    cell_id: str
    readings: list[HistoryPoint]


class VendorPrb(BaseModel):
    vendor: str
    raw_min: Optional[float]
    raw_max: Optional[float]
    multiplier: float


class Benchmark(BaseModel):
    workers: int
    elapsed_seconds: float
    rows_per_second: float


class Diagnostics(BaseModel):
    raw_readings: int
    clean_readings: int
    duplicate_readings: int
    late_readings: int
    counter_resets: int
    missing_prb_readings: int
    dictionary_finding: str
    vendor_prb_stats: list[VendorPrb]
    benchmarks: list[Benchmark]
