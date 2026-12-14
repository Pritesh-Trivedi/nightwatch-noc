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
  summary: Summary;
  cells: Cell[];
  timeline: Point[];
  incidents: Incident[];
  runs: Run[];
  diagnostics: Diagnostics;
};
async function get<T>(path: string, signal: AbortSignal): Promise<T> {
  const response = await fetch("/api/" + path, {
    signal: AbortSignal.any([signal, AbortSignal.timeout(10000)]),
  });
  if (!response.ok) throw Error(path + " · HTTP " + response.status);
  return response.json();
}
export const health = (signal: AbortSignal) =>
  get<{ status: "ready" }>("health", signal);
export async function load(signal: AbortSignal): Promise<Dataset> {
  const [summary, cells, timeline, incidents, runs, diagnostics] =
    await Promise.all([
      get<Summary>("summary", signal),
      get<Cell[]>("cells", signal),
      get<Point[]>("timeline", signal),
      get<Incident[]>("incidents", signal),
      get<Run[]>("sleeping-cells", signal),
      get<Diagnostics>("diagnostics", signal),
      health(signal),
    ]);
  return { summary, cells, timeline, incidents, runs, diagnostics };
}
type Snapshot = Time & { cells: NodeCell[] };
type History = { cell_id: string; readings: Reading[] };
const snapshots = new Map<string, Snapshot>(),
  histories = new Map<string, History>();
export function clearCache() {
  snapshots.clear();
  histories.clear();
}
function remember<T>(cache: Map<string, T>, path: string, value: T) {
  if (cache.size >= 32) cache.delete(cache.keys().next().value!);
  cache.set(path, value);
}
// Stage one interval so the grid remains mounted until the next sample is ready.
export async function stageSnapshot(i: number, signal: AbortSignal) {
  const path = "snapshot?interval=" + i;
  if (snapshots.has(path)) return;
  const snapshot = await get<Snapshot>(path, signal);
  if (!signal.aborted) remember(snapshots, path, snapshot);
}
function useResource<T>(
  path: string,
  cache: Map<string, T>,
  fail: (e: Error) => void,
) {
  const [, render] = useState(0);
  useEffect(() => {
    if (cache.has(path)) return;
    const request = new AbortController();
    get<T>(path, request.signal)
      .then((value) => {
        if (request.signal.aborted) return;
        remember(cache, path, value);
        render((n) => n + 1);
      })
      .catch((e) => {
        if (!request.signal.aborted) fail(e);
      });
    return () => request.abort();
  }, [path, cache, fail]);
  return cache.get(path);
}
export const useSnapshot = (i: number, fail: (e: Error) => void) =>
  useResource("snapshot?interval=" + i, snapshots, fail);
export const useHistory = (id: string, fail: (e: Error) => void) =>
  useResource("cells/" + encodeURIComponent(id) + "/history", histories, fail);
