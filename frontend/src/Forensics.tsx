import { useEffect, useRef, useState } from "react";
import type { IncidentForensics, ForensicPoint } from "./advancedTypes";
import { Evidence } from "./Evidence";
import { fmt, index, Tag, useConsole } from "./shared";

export function Forensics({ id }: { id: string }) {
  const [open, toggle] = useState(false);
  return (
    <div className="evidence">
      <button aria-expanded={open} onClick={() => toggle(!open)}>
        Incident Forensics <span aria-hidden="true">{open ? "−" : "+"}</span>
      </button>
      {open && (
        <Evidence<IncidentForensics>
          path={"incidents/" + encodeURIComponent(id) + "/forensics"}
        >
          {(result) => <Sectors data={result} />}
        </Evidence>
      )}
    </div>
  );
}
const flag = (v: boolean | null) =>
  v == null ? "Undetermined" : v ? "Yes" : "No";
const marks = {
  available: "·",
  down: "×",
  missing: "?",
  decommissioned: "–",
  sleeping: "S",
};
const sample = (p: ForensicPoint) =>
  [
    p.state,
    fmt(p.avail_sec, 0, " s"),
    fmt(p.traffic_gb, 5, " GB"),
    fmt(p.prb_pct, 2, "% PRB"),
    fmt(p.rrc_conn, 0, " RRC"),
  ].join(" · ");
function Sectors({ data }: { data: IncidentForensics }) {
  const { i, seek, inspect, summary, time, zone } = useConsole();
  const {
    window: w,
    sectors,
    observed_pattern: pattern,
    uncertainty: u,
    maintenance_windows: maintenance,
    incident,
  } = data;
  const start = index(incident.start_ts, summary.start_ts),
    end = index(incident.end_ts, summary.start_ts);
  const length = w.end_interval_exclusive - w.start_interval;
  const active = i >= w.start_interval && i < w.end_interval_exclusive;
  const columns = sectors[0]?.timeline ?? [];
  const viewport = useRef<HTMLDivElement>(null);
  // Keep the active slot visible without moving the document or stealing focus.
  useEffect(() => {
    const el = viewport.current;
    const slot = el?.querySelector<HTMLElement>('.slot[aria-pressed="true"]');
    if (!el || !slot) return;
    const box = el.getBoundingClientRect(),
      rect = slot.getBoundingClientRect();
    if (rect.left < box.left + 142 || rect.right > box.right - 6)
      el.scrollLeft += rect.left - box.left - (box.width + 128) / 2;
  }, [i]);
  const jump = (ts: string) => seek(index(ts, summary.start_ts));
  return (
    <div className="forensics">
      <h3>
        {pattern.sector_coverage.replaceAll("_", " ")} ·{" "}
        {pattern.affected_sector_count} of {pattern.site_sector_count} sectors
        affected{" "}
        <small>
          {data.dataset} · {zone}
        </small>
      </h3>
      <p>
        Same-slot failure · {flag(pattern.simultaneous_failure)}　 Same-slot
        recovery · {flag(pattern.simultaneous_recovery)}　 Missing readings ·{" "}
        {u.missing_readings}　 Uncertain recoveries ·{" "}
        {u.recovery_uncertain_runs}
      </p>
      <small>
        {data.inference.basis} Physical cause cannot be determined from this
        evidence.
      </small>
      <div
        ref={viewport}
        className="table evidence-scroll"
        tabIndex={0}
        role="region"
        aria-label="Sector timeline"
      >
        <div
          className="sector-grid"
          style={{
            minWidth: 158 + length * 29 + "px",
            gridTemplateColumns:
              "128px repeat(" + length + ", minmax(26px,1fr))",
          }}
        >
          <small className="pinned">5 min · {zone}</small>
          {columns.map((p, k) => (
            <small key={k}>{k % 3 === 0 ? time(p.ts, true) : ""}</small>
          ))}
          <small className="pinned">Official incident</small>
          {columns.map((p) => (
            <span
              className={
                p.interval >= start && p.interval < end ? "in-event" : ""
              }
              key={p.interval}
            />
          ))}
          {maintenance.length > 0 && (
            <>
              <small className="pinned">Maintenance</small>
              {columns.map((p) => (
                <span
                  key={p.interval}
                  className={
                    maintenance.some(
                      (m) =>
                        Date.parse(m.start_utc) < Date.parse(p.ts) + 300000 &&
                        Date.parse(m.end_utc) > Date.parse(p.ts),
                    )
                      ? "covered"
                      : ""
                  }
                />
              ))}
            </>
          )}
          {sectors.map((s) => (
            <div key={s.cell.cell_id} className="sector">
              <button
                className="link pinned"
                onClick={() => inspect(s.cell.cell_id)}
              >
                {s.cell.cell_id}
              </button>
              {s.timeline.map((p) => {
                const label =
                  s.cell.cell_id + " · " + time(p.ts) + " · " + sample(p);
                return (
                  <button
                    className="slot"
                    key={p.interval}
                    data-slot={p.interval}
                    aria-pressed={p.interval === i}
                    onClick={() => seek(p.interval)}
                    aria-label={label}
                    title={label}
                    style={{ background: "var(--" + p.state + ")" }}
                  >
                    {marks[p.state]}
                  </button>
                );
              })}
            </div>
          ))}
        </div>
      </div>
      <small>
        · Available　× Down　? Missing　S Sleeping　– Decommissioned　 Select a
        slot to synchronize all sectors.
      </small>
      {active ? (
        <>
          <h3>
            Interval {i} · {time(columns[i - w.start_interval].ts)} {zone}
          </h3>
          <div
            className="table"
            tabIndex={0}
            role="region"
            aria-label="Selected sector readings"
          >
            <table>
              <thead>
                <tr>
                  {[
                    "Cell",
                    "Membership",
                    "State",
                    "Availability",
                    "Traffic",
                    "PRB",
                    "RRC",
                  ].map((v) => (
                    <th key={v}>{v}</th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {sectors.map((s) => {
                  const p = s.timeline[i - w.start_interval];
                  return (
                    <tr key={s.cell.cell_id}>
                      <td>
                        <button
                          className="link"
                          onClick={() => inspect(s.cell.cell_id)}
                        >
                          {s.cell.cell_id}
                        </button>
                      </td>
                      <td>
                        {s.affected_by_incident ? "Affected" : "Unaffected"}
                      </td>
                      <td>
                        <Tag value={p.state} />
                      </td>
                      <td>{fmt(p.avail_sec, 0, " s")}</td>
                      <td>{fmt(p.traffic_gb, 5, " GB")}</td>
                      <td>{fmt(p.prb_pct, 2, "%")}</td>
                      <td>{fmt(p.rrc_conn, 0)}</td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        </>
      ) : (
        <p>
          Replay outside this evidence window.{" "}
          <button onClick={() => seek(start)}>Return to incident</button>
        </p>
      )}
      <h3>Outages and recovery · {zone}</h3>
      {sectors.map((s) => (
        <div className="outage" key={s.cell.cell_id}>
          <strong>
            {s.cell.cell_id} ·{" "}
            {s.affected_by_incident ? "Affected" : "Unaffected"}
          </strong>
          {!s.outages.length && <small> No down runs in this window.</small>}
          {s.outages.map((o) => (
            <div key={o.start_ts}>
              <button className="link" onClick={() => jump(o.start_ts)}>
                {time(o.start_ts)}
              </button>{" "}
              · {o.duration_minutes} min · Last down {time(o.last_down_ts)} ·{" "}
              {o.qualifies_official_rule ? "Qualifying" : "Below threshold"}
              {!o.overlaps_incident && " · Outside incident"} ·{" "}
              {o.recovery_observed && o.recovery_ts ? (
                <button className="link" onClick={() => jump(o.recovery_ts!)}>
                  Recovery observed {time(o.recovery_ts)}
                </button>
              ) : (
                <span className="amber">
                  Recovery {o.recovery_uncertain ? "uncertain" : "unobserved"}
                  {o.first_available_ts
                    ? " · First later availability " +
                      time(o.first_available_ts)
                    : " · No subsequent availability observed"}
                </span>
              )}
            </div>
          ))}
        </div>
      ))}
      <h3>Maintenance coverage</h3>
      {maintenance.length ? (
        maintenance.map((m) => (
          <p key={m.ticket}>
            {m.ticket} · {m.activity} · {time(m.start_utc)} – {time(m.end_utc)}{" "}
            {zone} · {fmt(m.overlap_minutes, 2)} min overlap ·{" "}
            {m.fully_contains_incident
              ? "Full coverage"
              : m.overlap_minutes
                ? "Partial coverage"
                : "No overlap"}
            {m.is_classification_ticket && " · Classification ticket"}
          </p>
        ))
      ) : (
        <p>No approved windows returned for this site.</p>
      )}
      <h3>
        Before / during / after · {time(w.start_ts)} – {time(w.end_ts)} {zone}
      </h3>
      <div
        className="table"
        tabIndex={0}
        role="region"
        aria-label="Phase summaries"
      >
        <table>
          <thead>
            <tr>
              <th>Cell</th>
              <th>Phase</th>
              <th>Observed / expected</th>
              <th>Missing</th>
              <th>Retired</th>
              <th>Traffic</th>
              <th>Mean PRB</th>
              <th>Mean RRC</th>
            </tr>
          </thead>
          <tbody>
            {sectors.flatMap((s) =>
              (["before", "during", "after"] as const).map((phase) => {
                const v = s.traffic[phase];
                return (
                  <tr
                    className={phase === "during" ? "phase" : ""}
                    key={s.cell.cell_id + phase}
                  >
                    <td>{s.cell.cell_id}</td>
                    <td>{phase}</td>
                    <td>
                      {v.observed_intervals} / {v.expected_intervals}
                    </td>
                    <td>{v.missing_intervals}</td>
                    <td>{v.decommissioned_intervals}</td>
                    <td>{fmt(v.traffic_gb, 5, " GB")}</td>
                    <td>{fmt(v.mean_prb_pct, 2, "%")}</td>
                    <td>{fmt(v.mean_rrc_conn)}</td>
                  </tr>
                );
              }),
            )}
          </tbody>
        </table>
      </div>
      <p>{u.traffic_attribution}</p>
    </div>
  );
}
