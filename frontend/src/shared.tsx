import { createContext, useContext, type ReactNode } from "react";
import type { ComparisonReport, Dataset, NodeCell, Run } from "./api";
// Legacy publications include the original threshold only in the official wording.
export function originalThreshold(report?: ComparisonReport | null) {
  const n = report?.incremental.official_request
    .join(" ")
    .match(/down intervals in a row,\s*not\s+(\d+)/i)?.[1];
  return n ? Number(n) : undefined;
}
export const pages = [
  "Overview",
  "Network Explorer",
  "Incidents",
  "Sleeping Cells",
  "Data & Diagnostics",
  "Change Impact",
  "Shift Handover",
  "Rule Simulator",
] as const;
export type Page = (typeof pages)[number];
export type IncidentFilters = {
  q: string;
  cluster: string;
  kind: string;
  sort: string;
};
type Console = Dataset & {
  follow: (
    page: Page,
    query: string,
    interval: number,
    filters?: IncidentFilters & { selected: string },
  ) => void;
  restored?: IncidentFilters;
  i: number;
  zone: string;
  time: (ts: string, short?: boolean) => string;
  seek: (i: number) => void;
  go: (p: Page, q?: string) => void;
  inspect: (id: string) => void;
  snapshot?: NodeCell[];
  fail: (e: Error) => void;
};
export const Context = createContext<Console>(null!);
export const useConsole = () => useContext(Context);
export function formatter(zone: string) {
  const make = (date: boolean) =>
    new Intl.DateTimeFormat("en-GB", {
      timeZone: zone === "UTC" ? "UTC" : "Asia/Kolkata",
      ...(date ? { day: "2-digit", month: "short" } : {}),
      hour: "2-digit",
      minute: "2-digit",
    });
  const full = make(true),
    clock = make(false);
  return (ts: string, short = false) =>
    (short ? clock : full).format(new Date(ts));
}
export const index = (ts: string, start: string) =>
  Math.round((Date.parse(ts) - Date.parse(start)) / 300000);
export const fmt = (n: number | null | undefined, d = 2, u = "") =>
  n == null
    ? "—"
    : n.toLocaleString("en-US", {
        minimumFractionDigits: d,
        maximumFractionDigits: d,
      }) + u;
export const unique = (list: string[]) => Array.from(new Set(list)).sort();
export const ids = (runs: Run[]) => unique(runs.map((r) => r.cell_id));
export function Metrics({
  items,
}: {
  items: [string, ReactNode, string?, string?][];
}) {
  return (
    <div className="metrics">
      {items.map(([label, value, unit, color]) => (
        <div key={label}>
          <span>{label}</span>
          <strong style={{ color }}>
            {value} <small>{unit}</small>
          </strong>
        </div>
      ))}
    </div>
  );
}
export function Select({
  label,
  value,
  options,
  change,
}: {
  label: string;
  value: string;
  options: string[];
  change: (s: string) => void;
}) {
  return (
    <select
      aria-label={label}
      value={value}
      onChange={(e) => change(e.target.value)}
    >
      <option value="">All {label}</option>
      {options.map((x) => (
        <option key={x}>{x}</option>
      ))}
    </select>
  );
}
export function Tag({ value }: { value: string }) {
  return (
    <span className="tag" style={{ color: "var(--" + value + ")" }}>
      {value}
    </span>
  );
}
