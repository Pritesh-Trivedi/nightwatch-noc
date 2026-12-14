# Advanced API contract

These additive routes are implemented and verified with synthetic fixtures and real stored datasets. They are **not loaded in the running server until the owner approves a coordinated restart**. Existing nine endpoints, default baseline selection and revised results are preserved. This document is ready for frontend implementation.

## Common behavior

- Base URL: `http://localhost:8000`; use the existing relative `/api` Vite proxy.
- `dataset=baseline|revised`, default `baseline`, selects a read-only publication. No original CSV is opened. No endpoint changes readings, rules, incidents or assessment answers.
- All timestamps are ISO UTC, ranges half-open, intervals zero-based. Bytes are integers; GB is decimal bytes/1e9. Percentages are 0–100.
- Unknown IDs: 404. Invalid dataset, non-integer/out-of-range interval, padding or threshold: 422 with FastAPI's `detail` array. Missing/unready selected DB: 503 with a `detail` string. Unavailable comparison DB does not invalidate selected-dataset lineage; it returns explicit unavailable comparison evidence.
- Null means unavailable/unobserved, not zero. Zero is a legitimate measurement. Empty arrays mean no retained matching observations.
- Complete machine-readable schemas are in [advanced-api.schema.json](advanced-api.schema.json), generated from [advanced_schemas.py](advanced_schemas.py). They are also attached as response models in `/openapi.json` after restart. [advanced-api.examples.json](advanced-api.examples.json) contains complete actual responses from executed **synthetic three-cell fixtures**, with no personalized assessment records. Examples below are labeled projections of those responses.

## Incident Forensics

`GET /api/incidents/{incident_id}/forensics?dataset=baseline&padding_intervals=6`

| Parameter | Type | Constraints |
| --- | --- | --- |
| incident_id | string path | Exact ID returned by selected dataset's `/api/incidents` |
| dataset | enum query | baseline or revised; default baseline |
| padding_intervals | integer query | 0–12, default 6 (30 minutes on each side) |

The investigation includes the complete selected incident plus bounded context, clipped to the 576-slot feed. All sectors at the site are included, including unaffected sectors. At most the site's cells × 576 timeline positions can be returned for this assessment. Only retained telemetry establishes evidence; physical root cause is never claimed.

Response `IncidentForensics`:

| Field | Schema / meaning |
| --- | --- |
| dataset | selected dataset string |
| incident | Unchanged existing `Incident` object: incident_id, site_id, cluster, start_ts, end_ts, duration_minutes, classification, affected_cells, nullable maintenance_ticket |
| window | `{start_interval, end_interval_exclusive, start_ts, end_ts, padding_intervals}` |
| sectors | `SectorEvidence[]`, one per site cell |
| maintenance_windows | `MaintenanceEvidence[]`, all approved same-site windows, including non-overlapping ones |
| observed_pattern | `{sector_coverage, affected_sector_count, site_sector_count, simultaneous_failure, simultaneous_recovery}` |
| uncertainty | `{missing_readings, recovery_uncertain_runs, traffic_attribution}` |
| inference | `{basis: string, physical_root_cause: null, physical_root_cause_available: false}` |

`SectorEvidence` fields:

- `cell`: existing complete `Cell` metadata object.
- `affected_by_incident`: boolean membership in the official merged incident's affected cells.
- `timeline`: ordered `{interval, ts, state, avail_sec, traffic_bytes, traffic_gb, prb_pct, rrc_conn}[]`. Measurements are nullable; state uses the existing five-state enum.
- `outages`: observed consecutive down runs intersecting the investigation window, including single-slot runs labeled as non-qualifying. Each contains `start_ts`, `end_ts`, `last_down_ts`, `duration_minutes`, `qualifies_official_rule`, `overlaps_incident`, `recovery_observed`, nullable `recovery_ts`, nullable `first_available_ts`, and `recovery_uncertain`.
- `traffic`: `{before, during, after}`. Each phase contains `expected_intervals`, `observed_intervals`, `missing_intervals`, `decommissioned_intervals`, nullable `traffic_bytes`, nullable `traffic_gb`, nullable `mean_prb_pct`, nullable `mean_rrc_conn`.

`MaintenanceEvidence` contains retained `ticket`, `site_id`, `activity`, `start_ist`, `end_ist`, plus `start_utc`, `end_utc`, `overlap_minutes`, `fully_contains_incident`, `is_classification_ticket`. Approval with no overlap does not imply an outage. The incident classification still comes from the authoritative full-containment rule.

`sector_coverage` is `sector_specific`, `multi_sector` or `site_wide`, based on qualifying affected-cell coverage, not a physical diagnosis. Simultaneous flags compare first qualifying failure / last qualifying recovery for affected sectors. They are null for a single affected sector or insufficient evidence; true means the same five-minute slot, not sub-minute synchronization. `recovery_ts` is populated only when the immediate next slot is observed available and active. A later first available observation is reported separately; an intervening gap is not assumed to be recovery. Recovery can be unavailable at EOF or decommissioning.

Phase totals use R3's actual attributed deltas, including deltas spanning gaps. Such a delta may include traffic from a preceding missing slot; the uncertainty text warns against treating it as exact phase-only physical traffic. No readings in a phase produce null totals/means; an observed zero total remains zero.

Synthetic example projection:

```json
{
  "dataset": "baseline",
  "incident": {"incident_id": "S1-001-003", "duration_minutes": 10, "classification": "planned", "affected_cells": ["C1"], "maintenance_ticket": "T1"},
  "observed_pattern": {"sector_coverage": "sector_specific", "affected_sector_count": 1, "site_sector_count": 2, "simultaneous_failure": null, "simultaneous_recovery": null},
  "inference": {"physical_root_cause": null, "physical_root_cause_available": false}
}
```

Recommended visualization: aligned availability strips for all sectors, a shaded official incident interval and maintenance overlay, below which show traffic/PRB/RRC tracks. Use dashed/blank regions for missing data; show observed recovery separately from uncertain boundaries. Present sector coverage as a temporal pattern, never a “power/fiber/hardware” diagnosis.

## Data Lineage Inspector

`GET /api/cells/{cell_id}/lineage?interval=288&dataset=baseline`

| Parameter | Type | Constraints |
| --- | --- | --- |
| cell_id | string path | Known in selected dataset |
| interval | integer query | 0–575, default 288 |
| dataset | enum query | baseline or revised; default baseline |

Response `Lineage`:

| Field | Type / meaning |
| --- | --- |
| dataset, cell, interval, ts | selected version, existing complete Cell metadata, requested slot and UTC timestamp |
| reading | nullable `RetainedReading`; winner for the selected slot |
| previous_reading | nullable `RetainedReading`; previous available chronological observation, even across gaps |
| calculated_traffic_bytes / calculated_traffic_gb | nullable integer / number; independently recalculated with existing R3 helper |
| counter_reset | nullable boolean; null if current reading absent |
| consecutive_reading | nullable boolean; whether previous available slot is exactly interval−1 |
| first_reading | nullable boolean; true only when a present current observation has no predecessor |
| traffic_matches_stored | nullable boolean; compares recomputed and stored integer delta |
| vendor_multiplier | number; verified vendor normalization multiplier |
| normalized_prb_pct | nullable number; raw PRB through existing normalization helper |
| state | nullable existing state enum; includes missing/decommissioned |
| explanation | human-readable first/reset/difference/gap/missing handling |
| discarded_duplicates_available | false |
| discarded_duplicate_records | null; discarded original arrivals are not retained |
| comparison | `LineageComparison` |

`RetainedReading` has exactly `interval`, `ts`, `ingest_seq`, `dl_bytes_total`, nullable `prb_raw`, `avail_sec`, `rrc_conn`, `drop_calls`, `call_attempts`, `traffic_bytes`, integer `counter_reset` and integer `contiguous`. The boolean top-level reset/consecutive flags are intentionally easier for UI display than the persisted integer flags.

`LineageComparison` fields are `status`, nullable `change_type`, nullable `baseline`, nullable `revised`, nullable `baseline_predecessor`, nullable `revised_predecessor`, nullable `predecessor_counter_or_position_changed`, and `note`. The four record fields use `RetainedReading`.

Change types:

- `inserted_by_late_feed`: baseline winner absent, revised winner present.
- `replaced_by_higher_ingest_seq`: revised retained sequence beats baseline.
- `indirectly_affected`: retained winner has changed derived traffic/reset/adjacency evidence; predecessor records show the changed chronological context.
- `unchanged`: no retained winning/derived difference for the supported baseline-to-revised update.
- `missing_in_both`: no winner in either dataset; state can still be decommissioned.
- `unavailable` or null: comparison is not supported by available evidence. `status=unavailable` covers an absent second DB; all comparison records are then null.

Only retained winning versions are compared. A baseline record replaced by the late feed is available, but older discarded duplicates are not. The endpoint does not infer collector arrival clock times or open a CSV.

Synthetic example projection:

```json
{
  "dataset": "revised", "interval": 2,
  "reading": {"ingest_seq": 99, "dl_bytes_total": 1020, "prb_raw": 0.5},
  "previous_reading": {"interval": 1, "dl_bytes_total": 1010},
  "calculated_traffic_bytes": 10, "calculated_traffic_gb": 1e-8,
  "counter_reset": false, "consecutive_reading": true, "first_reading": false,
  "vendor_multiplier": 100, "normalized_prb_pct": 50,
  "comparison": {"status": "available", "change_type": "inserted_by_late_feed", "baseline": null}
}
```

Recommended visualization: two-column baseline/revised winner comparison, a predecessor→current counter equation, reset/first/gap indicators, and the raw-PRB × vendor-multiplier equation. Show “not retained” for discarded arrivals; never draw fabricated historical duplicate rows.

## Interactive Rule Simulator

`GET /api/simulations/incidents?dataset=revised&min_intervals=4`

| Parameter | Type | Constraints |
| --- | --- | --- |
| dataset | enum query | baseline or revised; default baseline |
| min_intervals | integer query | 1–12, default 4; 5–60 minutes |

Response `IncidentSimulation` has exactly:

```typescript
{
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
  affected_sites: string[];
  affected_cells: string[];
  difference_from_official: {
    planned_incidents: number; unplanned_incidents: number; total_incidents: number;
  };
  incidents: Array<{
    site_id: string; start_ts: string; end_ts: string;
    duration_minutes: number; affected_cells: string[];
    classification: "planned" | "unplanned"; maintenance_ticket: string | null;
  }>;
  elapsed_seconds: number;
}
```

The simulator calls the authoritative cell-run, site-merging and maintenance functions. It accepts threshold 1 as an explicit unofficial experiment without changing persisted official rules. Duration sums site-incident minutes; concurrent incidents at different sites count separately. Differences are signed simulated minus stored official counts, not differences from the other dataset. Elapsed time is an actual server-side measurement including the database scan and calculations, excluding HTTP/JSON response serialization.

Synthetic example projection at baseline threshold 3:

```json
{"dataset":"baseline","unofficial":true,"min_intervals":3,"minimum_duration_minutes":15,"official_min_intervals":2,"planned_incidents":0,"unplanned_incidents":0,"total_incidents":0,"difference_from_official":{"planned_incidents":-1,"unplanned_incidents":0,"total_incidents":-1},"incidents":[]}
```

Real-data validation reproduced the official baseline at threshold 2 and official revised at threshold 3. Thresholds 1, 2, 3, 4, 6 and 12 were measured for both versions. Execution took approximately 1.3–4.0 seconds in that local validation, depending on load. No cache is used, avoiding stale results after publication. Frontend should offer an explicit Run action or debounce committed threshold changes; mark all results **unofficial simulation**, retain the official counts beside them and avoid firing a full scan on every slider animation frame.

## Publication consistency and timing compatibility

`/api/change-request` now reads its comparison from the same SQLite publication as revised summary/answers. Compatibility JSON exports are not API authority, so an interrupted export cannot mix new readings with stale comparison evidence. Existing databases are supported by reconstructing substantive comparison fields from their retained SQLite documents. Legacy complete-call time existed only in JSON, so the compatibility response labels its retained publication timing accurately in `execution.scope`.

New candidate transactions store comparison/execution before atomic replacement. Their API `execution.elapsed_seconds` measures preparation through publication readiness, with explicit exclusions in `scope`; the legacy `incremental.elapsed_seconds_to_publication` key is retained and represents that publication-readiness checkpoint. Complete end-to-end duration remains in compatibility `execution.json` and the CLI return value. Do not relabel scopes as universal benchmark timings. All existing top-level comparison fields remain available.
