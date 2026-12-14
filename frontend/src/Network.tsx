import { useEffect, useRef, useState } from "react";
import {
  ArrowUpRight,
  X,
  Activity,
  RadioTower,
  ChartSpline,
} from "lucide-react";
import { states, useHistory, type NodeCell } from "./api";
import {
  fmt,
  ids,
  index,
  Metrics,
  Select,
  Tag,
  unique,
  useConsole,
} from "./shared";
import { Chart, Comparison } from "./Charts";
const symbols = {
  available: "",
  down: "×",
  sleeping: "S",
  missing: "?",
  decommissioned: "–",
};
import { Guide } from "./Guide";
export function Overview() {
  const {
      summary: s,
      timeline,
      i,
      snapshot,
      go,
      seek,
      inspect,
      runs,
      incidents,
      time,
      zone,
    } = useConsole(),
    p = timeline[i];
  const recent = incidents
    .slice()
    .sort(
      (a, b) =>
        Math.abs(Date.parse(a.start_ts) - Date.parse(p.ts)) -
        Math.abs(Date.parse(b.start_ts) - Date.parse(p.ts)),
    )
    .slice(0, 3);
  return (
    <>
      <div className="between">
        <h2>
          <em>01 /</em> Dataset summary <small>Full 48 hours</small>
        </h2>
        <button className="link" onClick={() => go("Shift Handover")}>
          Preview handover <ArrowUpRight />
        </button>
      </div>
      <Guide />
      <Metrics
        items={[
          ["Total traffic", fmt(s.total_traffic_gb), "GB"],
          ["Mean PRB", fmt(s.mean_prb_pct), "%"],
          ["Cells / sites", s.total_cells + " / " + s.total_sites],
          ["Unplanned", s.unplanned_incidents, "incidents", "var(--down)"],
          ["Planned", s.planned_incidents, "incidents", "var(--planned)"],
          ["Sleeping", ids(runs).length, "unique cells", "var(--sleeping)"],
        ]}
      />
      <div className="overview">
        <div className="stack">
          {(["traffic_gb", "mean_prb_pct"] as const).map((field, j) => (
            <section key={field}>
              <h2>
                <em>{j ? "04" : "02"} /</em>
                {j ? <ChartSpline /> : <Activity />}
                {j ? "PRB utilization" : "Network traffic"}
                <small>5 min · {zone}</small>
                <b className={j ? "green" : "amber"}>
                  {fmt(p[field], 2, j ? "%" : " GB")}
                </b>
              </h2>
              <Chart data={timeline} field={field} />
            </section>
          ))}
        </div>
        <div className="stack">
          <section>
            <h2>
              <em>03 /</em>
              <RadioTower />
              Network health
              <small>
                {time(p.ts, true)} {zone}
              </small>
              <button className="link" onClick={() => go("Network Explorer")}>
                Explore <ArrowUpRight />
              </button>
            </h2>
            <div className="bar">
              {states.map((st) => (
                <div
                  key={st}
                  style={{
                    flex: p[`${st}_cells`],
                    background: "var(--" + st + ")",
                  }}
                />
              ))}
            </div>
            <div className="legend">
              {states.map((st) => (
                <div key={st}>
                  <Tag value={st} />
                  <b>{p[`${st}_cells`]}</b>
                </div>
              ))}
            </div>
            <h3>Network fingerprint</h3>
            <div className="matrix" aria-label="Cells by cluster and site">
              {snapshot
                ?.slice()
                .sort(
                  (a, b) =>
                    a.cluster.localeCompare(b.cluster) ||
                    a.cell_id.localeCompare(b.cell_id),
                )
                .map((c) => (
                  <button
                    key={c.cell_id}
                    tabIndex={-1}
                    title={c.cell_id + " · " + c.state}
                    aria-label={"Inspect " + c.cell_id + " " + c.state}
                    style={{ background: "var(--" + c.state + ")" }}
                    onClick={() => inspect(c.cell_id)}
                  />
                ))}
            </div>
          </section>
          <section>
            <h2>
              <em>05 /</em>Nearest incidents
              <button className="link" onClick={() => go("Incidents")}>
                View all <ArrowUpRight />
              </button>
            </h2>
            {recent.map((r) => (
              <button
                key={r.incident_id}
                className="event"
                onClick={() => {
                  seek(index(r.start_ts, s.start_ts));
                  go("Incidents", r.incident_id);
                }}
              >
                <Tag value={r.classification} />
                <b>{r.site_id}</b>
                <small>{time(r.start_ts)}</small>
                <span>{r.duration_minutes} min</span>
              </button>
            ))}
            <button
              className="link sleepLink"
              onClick={() => go("Sleeping Cells")}
            >
              {runs.length} sleeping runs across {ids(runs).length} cells{" "}
              <ArrowUpRight />
            </button>
          </section>
        </div>
      </div>
      <section className="brief">
        <h2>
          <em>06 /</em>Shift handover briefing
        </h2>
        <p>
          From {time(s.start_ts)} to {time(s.end_ts)} {zone}, the network
          recorded{" "}
          <button className="link" onClick={() => go("Incidents")}>
            {s.unplanned_incidents} unplanned and {s.planned_incidents} planned
            incidents
          </button>
          .{" "}
          <button className="link" onClick={() => go("Sleeping Cells")}>
            {ids(runs).length} cells
          </button>{" "}
          showed traffic loss while available. Processing removed{" "}
          {fmt(s.duplicate_readings, 0)} duplicate readings and detected{" "}
          {s.counter_resets} counter resets.
        </p>
      </section>
    </>
  );
}
function Tile({ cell: c }: { cell: NodeCell }) {
  const { inspect } = useConsole();
  const [pos, show] = useState<{ left: number; top: number }>();
  function reveal(el: HTMLElement) {
    const r = el.getBoundingClientRect();
    show({
      left: Math.max(8, Math.min(innerWidth - 234, r.left - 60)),
      top: r.top > 340 ? r.top - 158 : r.bottom + 6,
    });
  }
  const label = [
    c.cell_id,
    c.site_id,
    c.cluster,
    c.vendor,
    c.state,
    fmt(c.traffic_gb, 5, " GB"),
    fmt(c.prb_pct, 2, "% PRB"),
    fmt(c.avail_sec, 0, " s available"),
  ].join(" · ");
  return (
    <>
      <button
        className="tile"
        aria-label={label}
        onMouseEnter={(e) => reveal(e.currentTarget)}
        onFocus={(e) => reveal(e.currentTarget)}
        onMouseLeave={() => show(undefined)}
        onBlur={() => show(undefined)}
        onKeyDown={(e) => {
          if (e.key === "Escape") show(undefined);
        }}
        onClick={() => {
          show(undefined);
          inspect(c.cell_id);
        }}
        style={{ background: "var(--" + c.state + ")" }}
      >
        {symbols[c.state] || c.cell_id.split("-").pop()}
      </button>
      {pos && (
        <div role="tooltip" className="tip floating" style={pos}>
          <b>
            {c.cell_id} · {c.site_id}
          </b>
          {c.cluster} · {c.vendor}
          <br />
          <Tag value={c.state} />
          <br />
          Traffic {fmt(c.traffic_gb, 5, " GB")}
          <br />
          PRB {fmt(c.prb_pct, 2, "%")} · Available {fmt(c.avail_sec, 0, " s")}
        </div>
      )}
    </>
  );
}
export function Explorer({
  initial,
  compact,
  setCompact,
}: {
  initial: string;
  compact: boolean;
  setCompact: (value: boolean) => void;
}) {
  const { snapshot, cells, i } = useConsole(),
    [q, search] = useState(initial),
    [cluster, setCluster] = useState(""),
    [vendor, setVendor] = useState(""),
    [state, setState] = useState("");
  const matches =
    snapshot?.filter(
      (c) =>
        (!cluster || cluster === c.cluster) &&
        (!vendor || vendor === c.vendor) &&
        (!state || state === c.state) &&
        [c.cell_id, c.site_id].some((x) =>
          x.toLowerCase().includes(q.trim().toLowerCase()),
        ),
    ) ?? [];
  return (
    <>
      <div className="between">
        <h2>
          Network fingerprint <small>Cluster / site / cell</small>
        </h2>
        <div className="switch" role="group" aria-label="Fingerprint density">
          {["Standard", "Compact"].map((view, n) => (
            <button
              key={view}
              aria-pressed={compact === Boolean(n)}
              onClick={() => setCompact(Boolean(n))}
            >
              {view}
            </button>
          ))}
        </div>
      </div>
      <div className="filters">
        <input
          type="search"
          placeholder="Cell or site ID"
          aria-label="Cell or site ID"
          value={q}
          onChange={(e) => search(e.target.value)}
        />
        <Select
          label="clusters"
          value={cluster}
          change={setCluster}
          options={unique(cells.map((c) => c.cluster))}
        />
        <Select
          label="vendors"
          value={vendor}
          change={setVendor}
          options={unique(cells.map((c) => c.vendor))}
        />
        <Select
          label="states"
          value={state}
          change={setState}
          options={[...states]}
        />
        <button
          onClick={() => {
            search("");
            setCluster("");
            setVendor("");
            setState("");
          }}
        >
          Reset filters
        </button>
        <b>
          {snapshot ? matches.length : "…"} / {cells.length} cells
        </b>
      </div>
      <div className="filters">
        {states.map((st) => (
          <span key={st}>
            <Tag value={st} /> {symbols[st]}
          </span>
        ))}
        <small>Interval {i} · Cell numbers within each site</small>
      </div>
      {!snapshot ? (
        "Loading snapshot…"
      ) : !matches.length ? (
        "No cells match these filters."
      ) : (
        <div className={compact ? "clusters compact" : "clusters"}>
          {unique(matches.map((c) => c.cluster)).map((name) => {
            const group = matches.filter((c) => c.cluster === name);
            return (
              <section key={name}>
                <h2>
                  {name}
                  <small>
                    {group.length} {group.length === 1 ? "cell" : "cells"}
                  </small>
                </h2>
                <div className="filters">
                  {states.map((st) => {
                    const n = group.filter((c) => c.state === st).length;
                    return n ? (
                      <span key={st}>
                        <Tag value={st} /> {n}
                      </span>
                    ) : null;
                  })}
                </div>
                <div className="sites">
                  {unique(group.map((c) => c.site_id)).map((site) => (
                    <div key={site}>
                      {site}
                      <div>
                        {group
                          .filter((c) => c.site_id === site)
                          .map((c) => (
                            <Tile cell={c} key={c.cell_id} />
                          ))}
                      </div>
                    </div>
                  ))}
                </div>
              </section>
            );
          })}
        </div>
      )}
    </>
  );
}
import { LineageInspector } from "./Lineage";
export function Drawer({ id, close }: { id: string; close: () => void }) {
  const ref = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    const el = ref.current!;
    el.showModal();
    return () => el.close();
  }, []);
  const { cells, i, runs, time, zone, fail, cache } = useConsole(),
    meta = cells.find((c) => c.cell_id === id)!,
    history = useHistory(cache, id, fail)?.readings,
    r = history?.[i],
    events = runs.filter((e) => e.cell_id === id);
  return (
    <dialog ref={ref} aria-labelledby="cellTitle" onCancel={close}>
      <h2 id="cellTitle">
        {id}{" "}
        <small>
          {meta.site_id} · {meta.cluster}
        </small>
        <button aria-label="Close drawer" onClick={close}>
          <X />
        </button>
      </h2>
      <p>
        {meta.vendor} · {meta.band_mhz} MHz · {meta.status}{" "}
        {meta.decommissioned_at && time(meta.decommissioned_at) + " " + zone}
      </p>
      {r && history ? (
        <>
          <h3>
            <Tag value={r.state} /> · {time(r.ts)} {zone}
          </h3>
          <Metrics
            items={[
              ["Traffic", fmt(r.traffic_gb, 5), "GB"],
              ["PRB", fmt(r.prb_pct), "%"],
              ["Available", fmt(r.avail_sec, 0), "s"],
              ["Users", r.rrc_conn ?? "—"],
            ]}
          />
          <LineageInspector id={id} />
          <h3>Traffic · GB</h3>
          <Chart data={history} runs={events} />
          <h3>PRB utilization · %</h3>
          <Chart data={history} field="prb_pct" runs={events} />
          <h3>Availability · seconds per interval</h3>
          <Chart data={history} field="avail_sec" runs={events} />
          <Comparison data={history} runs={events} />
          <h3>Sleeping anomalies</h3>
          {events.length
            ? events.map((e) => (
                <p key={e.start_ts}>
                  {time(e.start_ts)} – {time(e.end_ts)} {zone} ·{" "}
                  {e.duration_minutes} min
                </p>
              ))
            : "No sleeping anomalies detected."}
        </>
      ) : (
        "Loading cell history…"
      )}
    </dialog>
  );
}
