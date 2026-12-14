"""Documented response models for additive investigation APIs."""
from typing import Literal, Optional
from pydantic import BaseModel
from backend.schemas import Cell, Incident, State


class RetainedReading(BaseModel):
    interval:int
    ts:str
    ingest_seq:int
    dl_bytes_total:int
    prb_raw:Optional[float]
    avail_sec:int
    rrc_conn:int
    drop_calls:int
    call_attempts:int
    traffic_bytes:int
    counter_reset:int
    contiguous:int


class LineageComparison(BaseModel):
    status:Literal['available','unavailable']
    change_type:Optional[Literal['inserted_by_late_feed','replaced_by_higher_ingest_seq','indirectly_affected',
                                'unchanged','missing_in_both','unavailable']]
    baseline:Optional[RetainedReading]
    revised:Optional[RetainedReading]
    baseline_predecessor:Optional[RetainedReading]
    revised_predecessor:Optional[RetainedReading]
    predecessor_counter_or_position_changed:Optional[bool]
    note:str


class Lineage(BaseModel):
    dataset:Literal['baseline','revised']
    cell:Cell
    interval:int
    ts:str
    reading:Optional[RetainedReading]
    previous_reading:Optional[RetainedReading]
    calculated_traffic_bytes:Optional[int]
    calculated_traffic_gb:Optional[float]
    counter_reset:Optional[bool]
    consecutive_reading:Optional[bool]
    first_reading:Optional[bool]
    traffic_matches_stored:Optional[bool]
    vendor_multiplier:float
    normalized_prb_pct:Optional[float]
    state:Optional[State]
    explanation:str
    discarded_duplicates_available:bool
    discarded_duplicate_records:None
    comparison:LineageComparison


class SimulatedIncident(BaseModel):
    site_id:str
    start_ts:str
    end_ts:str
    duration_minutes:int
    affected_cells:list[str]
    classification:Literal['planned','unplanned']
    maintenance_ticket:Optional[str]


class IncidentDifference(BaseModel):
    planned_incidents:int
    unplanned_incidents:int
    total_incidents:int


class IncidentSimulation(BaseModel):
    dataset:Literal['baseline','revised']
    unofficial:Literal[True]
    min_intervals:int
    minimum_duration_minutes:int
    official_min_intervals:int
    planned_incidents:int
    unplanned_incidents:int
    total_incidents:int
    total_incident_duration_minutes:int
    duration_semantics:str
    affected_sites:list[str]
    affected_cells:list[str]
    difference_from_official:IncidentDifference
    incidents:list[SimulatedIncident]
    elapsed_seconds:float


class ForensicWindow(BaseModel):
    start_interval:int
    end_interval_exclusive:int
    start_ts:str
    end_ts:str
    padding_intervals:int


class ForensicPoint(BaseModel):
    interval:int
    ts:str
    state:State
    avail_sec:Optional[int]
    traffic_bytes:Optional[int]
    traffic_gb:Optional[float]
    prb_pct:Optional[float]
    rrc_conn:Optional[int]


class OutageEvidence(BaseModel):
    start_ts:str
    end_ts:str
    last_down_ts:str
    duration_minutes:int
    qualifies_official_rule:bool
    overlaps_incident:bool
    recovery_observed:bool
    recovery_ts:Optional[str]
    first_available_ts:Optional[str]
    recovery_uncertain:bool


class PhaseMetrics(BaseModel):
    expected_intervals:int
    observed_intervals:int
    missing_intervals:int
    decommissioned_intervals:int
    traffic_bytes:Optional[int]
    traffic_gb:Optional[float]
    mean_prb_pct:Optional[float]
    mean_rrc_conn:Optional[float]


class TrafficPhases(BaseModel):
    before:PhaseMetrics
    during:PhaseMetrics
    after:PhaseMetrics


class SectorEvidence(BaseModel):
    cell:Cell
    affected_by_incident:bool
    timeline:list[ForensicPoint]
    outages:list[OutageEvidence]
    traffic:TrafficPhases


class MaintenanceEvidence(BaseModel):
    ticket:str
    site_id:str
    activity:str
    start_ist:str
    end_ist:str
    start_utc:str
    end_utc:str
    overlap_minutes:float
    fully_contains_incident:bool
    is_classification_ticket:bool


class ObservedPattern(BaseModel):
    sector_coverage:Literal['sector_specific','multi_sector','site_wide']
    affected_sector_count:int
    site_sector_count:int
    simultaneous_failure:Optional[bool]
    simultaneous_recovery:Optional[bool]


class ForensicUncertainty(BaseModel):
    missing_readings:int
    recovery_uncertain_runs:int
    traffic_attribution:str


class Inference(BaseModel):
    basis:str
    physical_root_cause:None
    physical_root_cause_available:Literal[False]


class IncidentForensics(BaseModel):
    dataset:Literal['baseline','revised']
    incident:Incident
    window:ForensicWindow
    sectors:list[SectorEvidence]
    maintenance_windows:list[MaintenanceEvidence]
    observed_pattern:ObservedPattern
    uncertainty:ForensicUncertainty
    inference:Inference
