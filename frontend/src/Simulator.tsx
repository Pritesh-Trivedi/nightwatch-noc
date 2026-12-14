import { useEffect, useRef, useState } from "react";
import { Play } from "lucide-react";
import { get, type ComparisonReport } from "./api";
import type { IncidentSimulation } from "./advancedTypes";
import {
  fmt,
  index,
  Metrics,
  Tag,
  useConsole,
  originalThreshold,
} from "./shared";

const counts = [
  ["planned_incidents", "Planned"],
  ["unplanned_incidents", "Unplanned"],
  ["total_incidents", "Total"],
] as const;
const duration = (slots: number) =>
  slots + " interval" + (slots === 1 ? "" : "s") + " · " + slots * 5 + " min";

export function Simulator({
  report,
  loading,
}: {
  report?: ComparisonReport | null;
  loading: boolean;
}) {
  const { cache, summary, incidents } = useConsole();
  const [threshold, change] = useState(4),
    [result, publish] = useState<IncidentSimulation>(),
    [error, fail] = useState(""),
    [busy, setBusy] = useState(false);
  const request = useRef<AbortController | null>(null);
  const version = cache.version;
  const official =
    result?.official_min_intervals ??
    (version === "revised"
      ? report?.incremental.min_down_intervals
      : originalThreshold(report));
  const stored = {
    planned_incidents: summary.planned_incidents,
    unplanned_incidents: summary.unplanned_incidents,
    total_incidents: incidents.length,
  };
  useEffect(() => () => request.current?.abort(), []);
  function clear() {
    request.current?.abort();
    request.current = null;
    setBusy(false);
    publish(undefined);
    fail("");
  }
  async function run() {
    clear();
    const controller = new AbortController();
    request.current = controller;
    setBusy(true);
    try {
      const value = await get<IncidentSimulation>(
        "simulations/incidents?dataset=" +
          version +
          "&min_intervals=" +
          threshold,
        controller.signal,
        undefined,
        30000,
      );
      if (controller.signal.aborted) return;
      if (
        value.dataset !== version ||
        value.min_intervals !== threshold ||
        value.unofficial !== true
      )
        throw Error("Response does not match this experiment.");
      publish(value);
    } catch (e) {
      if (!controller.signal.aborted)
        fail(e instanceof Error ? e.message : "Request failed");
    } finally {
      if (!controller.signal.aborted) setBusy(false);
    }
  }
  return (
    <div className="simulator">
      <section>
        <h2>
          <em>01 /</em>Incident rule{" "}
          <span className="amber">Unofficial simulation</span>
        </h2>
        <p>
          Test the minimum consecutive down intervals on the {version} dataset.
          Official incidents, replay tracks and assessment answers stay
          unchanged.
        </p>
        <div className="sim-controls">
          <div>
            <small>Official threshold · {version}</small>
            <strong>
              {official ? duration(official) : "Available after execution"}
            </strong>
          </div>
          <div>
            <label htmlFor="minimum">Simulated threshold</label>
            <strong>{duration(threshold)}</strong>
          </div>
          <div className="scale">
            <input
              type="range"
              id="minimum"
              min={1}
              max={12}
              step={1}
              value={threshold}
              aria-valuetext={duration(threshold)}
              onChange={(e) => {
                clear();
                change(Number(e.target.value));
              }}
            />
            <div className="between">
              <small>1 · 5 min</small>
              <small>12 · 60 min</small>
            </div>
          </div>
          <button className="primary" disabled={busy || loading} onClick={run}>
            <Play />
            Run simulation
          </button>
        </div>
        {busy && (
          <div className="filters">
            <p role="status">Scanning {version} cell histories…</p>
            <button onClick={clear}>Cancel</button>
          </div>
        )}
        {error && (
          <div role="alert" className="filters evidence-error">
            Simulation failed · {error}
            <button onClick={run}>Retry</button>
          </div>
        )}
      </section>
      <section>
        <h2>
          <em>02 /</em>Incident comparison{" "}
          <small>Simulated minus official · {version}</small>
        </h2>
        <div
          className="table impact"
          role="region"
          aria-label="Incident counts"
          tabIndex={0}
        >
          <table>
            <thead>
              <tr>
                <th>Classification</th>
                <th>Official</th>
                <th>Simulated</th>
                <th>Difference</th>
              </tr>
            </thead>
            <tbody>
              {counts.map(([key, label]) => {
                const diff = result?.difference_from_official[key];
                return (
                  <tr key={key}>
                    <th scope="row">{label}</th>
                    <td>{stored[key]}</td>
                    <td className="amber">{result?.[key] ?? "—"}</td>
                    <td>
                      {diff != null && diff > 0 ? "+" : ""}
                      {diff ?? "—"}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
        {!busy && !result && !error && (
          <small>
            Choose a threshold and run the simulation to compare results.
          </small>
        )}
        {result && (
          <div className="sim-results">
            <p role="status">
              Unofficial · {result.dataset} · {result.min_intervals} consecutive
              intervals ({result.minimum_duration_minutes} min)
            </p>
            <Metrics
              items={[
                [
                  "Total incident duration",
                  fmt(result.total_incident_duration_minutes, 0),
                  "min",
                ],
                ["Affected sites", result.affected_sites.length],
                ["Affected cells", result.affected_cells.length],
                ["Server execution", fmt(result.elapsed_seconds, 3), "s"],
              ]}
            />
            <p>{result.duration_semantics}</p>
          </div>
        )}
      </section>
      {result && <SimulationEvents result={result} />}
    </div>
  );
}
function SimulationEvents({ result }: { result: IncidentSimulation }) {
  const { time, zone, seek, summary, inspect } = useConsole();
  return (
    <section className="sim-events">
      <h2>
        <em>03 /</em>Simulated incidents <small>Unofficial · {zone}</small>
      </h2>
      <p>
        Select a start time or cell to inspect the underlying official readings
        at that interval.
      </p>
      {result.incidents.length ? (
        <div
          className="table investigation"
          role="region"
          tabIndex={0}
          aria-label="Simulated incident evidence"
        >
          <table>
            <thead>
              <tr>
                {[
                  "Site",
                  "Classification",
                  "Start",
                  "End",
                  "Duration",
                  "Affected cells",
                  "Ticket",
                ].map((x) => (
                  <th key={x}>{x}</th>
                ))}
              </tr>
            </thead>
            <tbody>
              {result.incidents.map((e) => {
                const slot = index(e.start_ts, summary.start_ts);
                return (
                  <tr key={e.site_id + e.start_ts}>
                    <td>{e.site_id}</td>
                    <td>
                      <Tag value={e.classification} />
                    </td>
                    <td>
                      <button className="link" onClick={() => seek(slot)}>
                        {time(e.start_ts)}
                      </button>
                    </td>
                    <td>{time(e.end_ts)}</td>
                    <td>{e.duration_minutes} min</td>
                    <td>
                      {e.affected_cells.map((id) => (
                        <button
                          className="link"
                          key={id}
                          onClick={() => {
                            seek(slot);
                            inspect(id);
                          }}
                        >
                          {id}
                        </button>
                      ))}
                    </td>
                    <td>{e.maintenance_ticket ?? "—"}</td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      ) : (
        <p>No incidents qualify at this threshold.</p>
      )}
    </section>
  );
}
