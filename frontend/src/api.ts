import { useEffect, useState } from "react";
export const states = [
  "available",
  "down",
  "sleeping",
  "missing",
  "decommissioned",
] as const;
export type State = (typeof states)[number];
type Nullable = number | null;
type Location = { site_id: string; cluster: string };
type Identity = Location & { cell_id: string; vendor: string };
type Cell = Identity & {
  band_mhz: number;
  status: string;
  decommissioned_at: string | null;
};
type Time = { interval: number; ts: string };
type Sample = {
  state: State;
  traffic_gb: Nullable;
  prb_pct: Nullable;
  avail_sec: Nullable;
  rrc_conn: Nullable;
};
export type Reading = Time & Sample;
export type Point = Time & {
  traffic_gb: number;
  mean_prb_pct: Nullable;
} & Record<`${State}_cells`, number>;
export type NodeCell = Identity & Sample;
type WindowEvent = Location & {
  start_ts: string;
  end_ts: string;
  duration_minutes: number;
};
export type Incident = WindowEvent & {
  incident_id: string;
  classification: "planned" | "unplanned";
  affected_cells: string[];
  maintenance_ticket: string | null;
};
export type Run = WindowEvent & {
  cell_id: string;
  day1_traffic_gb: number;
  day2_traffic_gb: number;
  availability_pct: number;
  reason: string;
};
type Quality = {
  raw_readings: number;
  clean_readings: number;
  duplicate_readings: number;
  counter_resets: number;
};
type Summary = Quality & {
  total_cells: number;
  total_sites: number;
  total_traffic_gb: number;
  mean_prb_pct: Nullable;
  planned_incidents: number;
  unplanned_incidents: number;
  sleeping_cells: number;
  total_intervals: number;
  start_ts: string;
  end_ts: string;
};
type Diagnostics = Quality & {
  late_readings: number;
  missing_prb_readings: number;
  dictionary_finding: string;
  vendor_prb_stats: {
    vendor: string;
    raw_min: Nullable;
    raw_max: Nullable;
    multiplier: number;
  }[];
  benchmarks: {
    workers: number;
    elapsed_seconds: number;
    rows_per_second: number;
  }[];
};
export type Dataset = {
  cache: DatasetCache;
  summary: Summary;
  cells: Cell[];
  timeline: Point[];
  incidents: Incident[];
  runs: Run[];
  diagnostics: Diagnostics;
};
export type Version = "baseline" | "revised";
export type ComparisonReport = {
  baseline: Summary;
  revised: Summary;
  assessment_answers: {
    A1: number;
    A2: string;
    A3: number;
    A4: string;
    A5: string;
    A6: string;
    A7: number;
  };
  incremental: {
    late_rows: number;
    inserted_readings: number;
    replaced_readings: number;
    ignored_readings: number;
    input_affected_cells: number;
    traffic_cells_recalculated: number;
    incident_cell_histories_scanned: number;
    min_down_intervals: number;
    original_kpi_csv_opened: boolean;
    official_request: string[];
    baseline_artifacts_verified: Record<string, boolean>;
    elapsed_seconds_to_publication: number;
  };
  execution: { elapsed_seconds: number; scope: string };
};
export const comparison = (signal: AbortSignal) =>
  get<ComparisonReport>("change-request", signal);
export async function get<T>(
  path: string,
  signal: AbortSignal,
  version?: Version,
  timeout = 10000,
): Promise<T> {
  if (version === "revised")
    path += (path.includes("?") ? "&" : "?") + "dataset=" + version;
  const response = await fetch("/api/" + path, {
    cache: "no-store",
    signal: AbortSignal.any([signal, AbortSignal.timeout(timeout)]),
  });
  if (!response.ok) throw Error(path + " · HTTP " + response.status);
  return response.json();
}
export const health = (signal: AbortSignal, version: Version) =>
  get<{ status: "ready" }>("health", signal, version);
export async function load(
  signal: AbortSignal,
  version: Version,
): Promise<Dataset> {
  const [summary, cells, timeline, incidents, runs, diagnostics] =
    await Promise.all([
      get<Summary>("summary", signal, version),
      get<Cell[]>("cells", signal, version),
      get<Point[]>("timeline", signal, version),
      get<Incident[]>("incidents", signal, version),
      get<Run[]>("sleeping-cells", signal, version),
      get<Diagnostics>("diagnostics", signal, version),
      health(signal, version),
    ]);
  return {
    summary,
    cells,
    timeline,
    incidents,
    runs,
    diagnostics,
    cache: new DatasetCache(version),
  };
}
type Snapshot = Time & { cells: NodeCell[] };
type History = { cell_id: string; readings: Reading[] };
// A fresh scope per load prevents even a late response from an earlier
// revision of the same dataset from populating the active cache.
class DatasetCache {
  readonly snapshots = new Map<string, Snapshot>();
  readonly histories = new Map<string, History>();
  constructor(readonly version: Version) {}
  key(path: string) {
    return JSON.stringify([this.version, path]);
  }
}
function remember<T>(cache: Map<string, T>, path: string, value: T) {
  if (cache.size >= 32) cache.delete(cache.keys().next().value!);
  cache.set(path, value);
}
// Stage one interval so the grid remains mounted until the next sample is ready.
export async function stageSnapshot(
  scope: DatasetCache,
  i: number,
  signal: AbortSignal,
) {
  const path = "snapshot?interval=" + i;
  const key = scope.key(path);
  if (scope.snapshots.has(key)) return;
  const snapshot = await get<Snapshot>(path, signal, scope.version);
  if (!signal.aborted) remember(scope.snapshots, key, snapshot);
}
function useResource<T>(
  scope: DatasetCache,
  path: string,
  cache: Map<string, T>,
  fail: (e: Error) => void,
) {
  const [, render] = useState(0);
  const key = scope.key(path);
  useEffect(() => {
    if (cache.has(key)) return;
    const request = new AbortController();
    get<T>(path, request.signal, scope.version)
      .then((value) => {
        if (request.signal.aborted) return;
        remember(cache, key, value);
        render((n) => n + 1);
      })
      .catch((e) => {
        if (!request.signal.aborted) fail(e);
      });
    return () => request.abort();
  }, [path, key, cache, fail, scope]);
  return cache.get(key);
}
export const useSnapshot = (
  scope: DatasetCache,
  i: number,
  fail: (e: Error) => void,
) => useResource(scope, "snapshot?interval=" + i, scope.snapshots, fail);
export const useHistory = (
  scope: DatasetCache,
  id: string,
  fail: (e: Error) => void,
) =>
  useResource(
    scope,
    "cells/" + encodeURIComponent(id) + "/history",
    scope.histories,
    fail,
  );
