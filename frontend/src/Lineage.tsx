import { useState } from "react";
import { Evidence } from "./Evidence";
import type { Lineage, RetainedReading } from "./advancedTypes";
import { fmt, Tag, useConsole } from "./shared";

const changes = {
  inserted_by_late_feed: "Inserted by late feed",
  replaced_by_higher_ingest_seq: "Replaced by higher ingest sequence",
  indirectly_affected: "Indirectly affected",
  unchanged: "Unchanged",
  missing_in_both: "Missing in both datasets",
  unavailable: "Comparison unavailable",
};
const raw = (v: number | null | undefined) => (v == null ? "—" : String(v));
const bytes = (v: number | null | undefined) => fmt(v, 0);
export function LineageInspector({ id }: { id: string }) {
  const [open, toggle] = useState(false);
  const { i, seek, timeline } = useConsole();
  return (
    <div className="evidence lineage">
      <button aria-expanded={open} onClick={() => toggle(!open)}>
        Data Lineage Inspector{" "}
        <span aria-hidden="true">{open ? "−" : "+"}</span>
      </button>
      {open && (
        <>
          <form
            className="filters"
            onSubmit={(e) => {
              e.preventDefault();
              seek(Number(new FormData(e.currentTarget).get("slot")));
            }}
          >
            <label htmlFor="lineage-slot">Interval</label>
            <input
              type="number"
              name="slot"
              id="lineage-slot"
              required
              key={i}
              min={0}
              max={timeline.length - 1}
              defaultValue={i}
            />
            <button type="submit">Go</button>
            <button type="button" disabled={!i} onClick={() => seek(i - 1)}>
              Earlier
            </button>
            <button
              type="button"
              disabled={i === timeline.length - 1}
              onClick={() => seek(i + 1)}
            >
              Later
            </button>
          </form>
          <Evidence<Lineage>
            path={"cells/" + encodeURIComponent(id) + "/lineage?interval=" + i}
          >
            {(value) => <Calculation value={value} />}
          </Evidence>
        </>
      )}
    </div>
  );
}
function Calculation({ value: v }: { value: Lineage }) {
  const { time, zone, seek } = useConsole();
  const { reading: r, previous_reading: p, comparison: c } = v;
  const counter = r?.dl_bytes_total,
    previous = p?.dl_bytes_total,
    amount = v.calculated_traffic_bytes;
  const equation =
    !r || amount == null
      ? null
      : v.first_reading
        ? "First reading → " + bytes(amount)
        : v.counter_reset
          ? "Reset → current counter " + bytes(counter) + " = " + bytes(amount)
          : bytes(counter) + " − " + bytes(previous) + " = " + bytes(amount);
  const label =
    c.status === "available" && c.change_type
      ? changes[c.change_type]
      : changes.unavailable;
  const rows: [string, (r: RetainedReading) => string][] = [
    ["Winning sequence", (x) => raw(x.ingest_seq)],
    ["Cumulative bytes", (x) => bytes(x.dl_bytes_total)],
    ["Traffic bytes", (x) => bytes(x.traffic_bytes)],
    ["Counter reset", (x) => (x.counter_reset ? "Yes" : "No")],
    ["Raw PRB", (x) => raw(x.prb_raw)],
    ["Availability", (x) => fmt(x.avail_sec, 0, " s")],
  ];
  return (
    <div className="calculation">
      <h3>
        {v.dataset} · {time(v.ts)} {zone} {v.state && <Tag value={v.state} />}
      </h3>
      <p>
        Winning sequence <code>{raw(r?.ingest_seq)}</code> · Available{" "}
        {fmt(r?.avail_sec, 0, " s")} · RRC {fmt(r?.rrc_conn, 0)}
      </p>
      <div className="answer">
        Previous counter{" "}
        {p && (
          <button className="link" onClick={() => seek(p.interval)}>
            #{p.interval} · {time(p.ts)}
          </button>
        )}
        <code>{bytes(previous)} B</code>
      </div>
      <div className="answer">
        Current counter · #{v.interval}
        <code>{bytes(counter)} B</code>
      </div>
      {equation && (
        <div className="equation">
          {equation} B<br />
          {fmt(v.calculated_traffic_gb, 9, " GB")} ·{" "}
          {v.traffic_matches_stored === null
            ? "No stored comparison"
            : v.traffic_matches_stored
              ? "Matches stored traffic"
              : "Differs from stored traffic"}
        </div>
      )}
      {r && (
        <strong>
          {v.first_reading
            ? "First retained observation"
            : v.consecutive_reading
              ? "Consecutive readings"
              : v.consecutive_reading === false
                ? "Non-consecutive readings · delta spans a gap"
                : "Continuity unavailable"}
          {v.counter_reset && " · Counter reset"}
        </strong>
      )}
      <p>{v.explanation}</p>
      <h3>{v.cell.vendor} · PRB normalization</h3>
      <div className="equation">
        {r?.prb_raw == null
          ? "Raw PRB unavailable · multiplier × " + v.vendor_multiplier
          : raw(r.prb_raw) +
            " × " +
            v.vendor_multiplier +
            " = " +
            fmt(v.normalized_prb_pct, 2, "%")}
      </div>
      <h3>
        Retained winners · <span className="amber">{label}</span>
      </h3>
      {c.status === "available" && (
        <div
          className="table"
          tabIndex={0}
          role="region"
          aria-label="Retained winner comparison"
        >
          <table>
            <thead>
              <tr>
                <th>Reading evidence</th>
                <th>Baseline</th>
                <th>Revised</th>
              </tr>
            </thead>
            <tbody>
              {rows.map(([name, format]) => (
                <tr key={name}>
                  <th scope="row">{name}</th>
                  <td>{c.baseline ? format(c.baseline) : "—"}</td>
                  <td>{c.revised ? format(c.revised) : "—"}</td>
                </tr>
              ))}
              <tr>
                <th scope="row">Previous interval</th>
                <td>{raw(c.baseline_predecessor?.interval)}</td>
                <td>{raw(c.revised_predecessor?.interval)}</td>
              </tr>
              <tr>
                <th scope="row">Previous bytes</th>
                <td>{bytes(c.baseline_predecessor?.dl_bytes_total)}</td>
                <td>{bytes(c.revised_predecessor?.dl_bytes_total)}</td>
              </tr>
            </tbody>
          </table>
        </div>
      )}
      {c.predecessor_counter_or_position_changed && (
        <p>The previous counter or interval changed between versions.</p>
      )}
      <p>{c.note}</p>
      {!v.discarded_duplicates_available && (
        <small>
          Discarded duplicate records were not retained. Only winning
          observations can be inspected.
        </small>
      )}
    </div>
  );
}
