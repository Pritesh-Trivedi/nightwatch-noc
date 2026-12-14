// Response types derived from backend/advanced-api.schema.json.
export type Cell = {
  cell_id: string;
  site_id: string;
  cluster: string;
  vendor: string;
  band_mhz: number;
  status: string;
  decommissioned_at: string | null;
};
export type ForensicPoint = {
  interval: number;
  ts: string;
  state: "available" | "down" | "sleeping" | "missing" | "decommissioned";
  avail_sec: number | null;
  traffic_bytes: number | null;
  traffic_gb: number | null;
  prb_pct: number | null;
  rrc_conn: number | null;
};
export type ForensicUncertainty = {
  missing_readings: number;
  recovery_uncertain_runs: number;
  traffic_attribution: string;
};
export type ForensicWindow = {
  start_interval: number;
  end_interval_exclusive: number;
  start_ts: string;
  end_ts: string;
  padding_intervals: number;
};
export type Incident = {
  incident_id: string;
  site_id: string;
  cluster: string;
  start_ts: string;
  end_ts: string;
  duration_minutes: number;
  classification: "planned" | "unplanned";
  affected_cells: Array<string>;
  maintenance_ticket: string | null;
};
export type Inference = {
  basis: string;
  physical_root_cause: null;
  physical_root_cause_available: false;
};
export type MaintenanceEvidence = {
  ticket: string;
  site_id: string;
  activity: string;
  start_ist: string;
  end_ist: string;
  start_utc: string;
  end_utc: string;
  overlap_minutes: number;
  fully_contains_incident: boolean;
  is_classification_ticket: boolean;
};
export type ObservedPattern = {
  sector_coverage: "sector_specific" | "multi_sector" | "site_wide";
  affected_sector_count: number;
  site_sector_count: number;
  simultaneous_failure: boolean | null;
  simultaneous_recovery: boolean | null;
};
export type OutageEvidence = {
  start_ts: string;
  end_ts: string;
  last_down_ts: string;
  duration_minutes: number;
  qualifies_official_rule: boolean;
  overlaps_incident: boolean;
  recovery_observed: boolean;
  recovery_ts: string | null;
  first_available_ts: string | null;
  recovery_uncertain: boolean;
};
export type PhaseMetrics = {
  expected_intervals: number;
  observed_intervals: number;
  missing_intervals: number;
  decommissioned_intervals: number;
  traffic_bytes: number | null;
  traffic_gb: number | null;
  mean_prb_pct: number | null;
  mean_rrc_conn: number | null;
};
export type SectorEvidence = {
  cell: Cell;
  affected_by_incident: boolean;
  timeline: Array<ForensicPoint>;
  outages: Array<OutageEvidence>;
  traffic: TrafficPhases;
};
export type TrafficPhases = {
  before: PhaseMetrics;
  during: PhaseMetrics;
  after: PhaseMetrics;
};
export type IncidentForensics = {
  dataset: "baseline" | "revised";
  incident: Incident;
  window: ForensicWindow;
  sectors: Array<SectorEvidence>;
  maintenance_windows: Array<MaintenanceEvidence>;
  observed_pattern: ObservedPattern;
  uncertainty: ForensicUncertainty;
  inference: Inference;
};
export type LineageComparison = {
  status: "available" | "unavailable";
  change_type:
    | "inserted_by_late_feed"
    | "replaced_by_higher_ingest_seq"
    | "indirectly_affected"
    | "unchanged"
    | "missing_in_both"
    | "unavailable"
    | null;
  baseline: RetainedReading | null;
  revised: RetainedReading | null;
  baseline_predecessor: RetainedReading | null;
  revised_predecessor: RetainedReading | null;
  predecessor_counter_or_position_changed: boolean | null;
  note: string;
};
export type RetainedReading = {
  interval: number;
  ts: string;
  ingest_seq: number;
  dl_bytes_total: number;
  prb_raw: number | null;
  avail_sec: number;
  rrc_conn: number;
  drop_calls: number;
  call_attempts: number;
  traffic_bytes: number;
  counter_reset: number;
  contiguous: number;
};
export type Lineage = {
  dataset: "baseline" | "revised";
  cell: Cell;
  interval: number;
  ts: string;
  reading: RetainedReading | null;
  previous_reading: RetainedReading | null;
  calculated_traffic_bytes: number | null;
  calculated_traffic_gb: number | null;
  counter_reset: boolean | null;
  consecutive_reading: boolean | null;
  first_reading: boolean | null;
  traffic_matches_stored: boolean | null;
  vendor_multiplier: number;
  normalized_prb_pct: number | null;
  state:
    "available" | "down" | "sleeping" | "missing" | "decommissioned" | null;
  explanation: string;
  discarded_duplicates_available: boolean;
  discarded_duplicate_records: null;
  comparison: LineageComparison;
};
export type IncidentDifference = {
  planned_incidents: number;
  unplanned_incidents: number;
  total_incidents: number;
};
export type SimulatedIncident = {
  site_id: string;
  start_ts: string;
  end_ts: string;
  duration_minutes: number;
  affected_cells: Array<string>;
  classification: "planned" | "unplanned";
  maintenance_ticket: string | null;
};
export type IncidentSimulation = {
  dataset: "baseline" | "revised";
  unofficial: true;
  min_intervals: number;
  minimum_duration_minutes: number;
  official_min_intervals: number;
  planned_incidents: number;
  unplanned_incidents: number;
  total_incidents: number;
  total_incident_duration_minutes: number;
  duration_semantics: string;
  affected_sites: Array<string>;
  affected_cells: Array<string>;
  difference_from_official: IncidentDifference;
  incidents: Array<SimulatedIncident>;
  elapsed_seconds: number;
};
