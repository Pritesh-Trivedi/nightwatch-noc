import { useState } from "react";
import { useHistory, type Run, type Incident } from "./api";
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
import { Comparison } from "./Charts";

export function Tracks() {
  const { summary, incidents, runs, i, time, zone, go, seek } = useConsole();
  const lanes: [string, string, (Incident | Run)[]][] = [
    [
      "Unplanned",
      "down",
      incidents.filter((e) => e.classification === "unplanned"),
    ],
    [
      "Planned",
      "planned",
      incidents.filter((e) => e.classification === "planned"),
    ],
    ["Sleeping", "sleeping", runs],
  ];
  return (
    <div className="tracks">
      {lanes.map(([name, color, events]) => {
        const ends: number[] = [];
        const rows = events
          .slice()
          .sort((a, b) => a.start_ts.localeCompare(b.start_ts))
          .map((e) => {
            const start = index(e.start_ts, summary.start_ts),
              end = index(e.end_ts, summary.start_ts);
            let row = ends.findIndex((v) => v <= start);
            if (row === -1) row = ends.length;
            ends[row] = end;
            const label =
              name +
              " · " +
              ("cell_id" in e ? e.cell_id : e.site_id) +
              " · " +
              time(e.start_ts) +
              " – " +
              time(e.end_ts) +
              " " +
              zone;
            return { e, start, end, row, label };
          });
        return (
          <div className="lane" key={name}>
            <span>{name}</span>
            {rows.map(({ e, start, end, row, label }) => (
              <button
                key={label}
                title={label}
                aria-label={label}
                style={{
                  background: "var(--" + color + ")",
                  left: (start / 576) * 100 + "%",
                  width: ((end - start) / 576) * 100 + "%",
                  top: (row / ends.length) * 100 + "%",
                  height: 100 / ends.length + "%",
                }}
                onClick={() => {
                  seek(start);
                  if ("cell_id" in e) go("Sleeping Cells", e.cell_id);
                  else go("Incidents", e.incident_id);
                }}
              />
            ))}
          </div>
        );
      })}
      <i style={{ left: (i / 575) * 100 + "%" }} />
    </div>
  );
}
import { Forensics } from "./Forensics";
export function Incidents({ initial }: { initial: string }) {
  const { incidents, summary, time, zone, seek, inspect, follow, restored } =
    useConsole();
  const [selected, pick] = useState(initial),
    [q, search] = useState(restored?.q ?? ""),
    [cluster, setCluster] = useState(restored?.cluster ?? ""),
    [kind, setKind] = useState(restored?.kind ?? ""),
    [sort, order] = useState(restored?.sort ?? "Start ↑");
  const rows = incidents
    .filter(
      (e) =>
        (!kind || e.classification === kind) &&
        (!cluster || e.cluster === cluster) &&
        e.site_id.toLowerCase().includes(q.trim().toLowerCase()),
    )
    .sort(
      (a, b) =>
        (sort.startsWith("Start")
          ? a.start_ts.localeCompare(b.start_ts)
          : a.duration_minutes - b.duration_minutes) *
        (sort.endsWith("↑") ? 1 : -1),
    );
  const event = rows.find((e) => e.incident_id === selected);
  function select(e: Incident) {
    pick(e.incident_id);
    seek(index(e.start_ts, summary.start_ts));
    window.scrollTo(0, 0);
  }
  return (
    <>
      <Metrics
        items={[
          ["Merged incidents", incidents.length],
          ["Unplanned", summary.unplanned_incidents, "", "var(--down)"],
          ["Planned", summary.planned_incidents, "", "var(--planned)"],
          ["Affected sites", unique(incidents.map((e) => e.site_id)).length],
          [
            "Total duration",
            incidents.reduce((a, e) => a + e.duration_minutes, 0),
            "min",
          ],
        ]}
      />
      <section>
        <h2>
          Incident timeline <small>48 h · {zone}</small>
        </h2>
        <div className="gantt">
          {["unplanned", "planned"].map((k) => (
            <div key={k}>
              <Tag value={k} />
              <div>
                {rows
                  .filter((r) => r.classification === k)
                  .map((e) => (
                    <button
                      key={e.incident_id}
                      title={e.site_id + " · " + time(e.start_ts)}
                      aria-label={e.incident_id}
                      style={{
                        marginLeft:
                          index(e.start_ts, summary.start_ts) / 5.76 + "%",
                        width: e.duration_minutes / 28.8 + "%",
                        background: "var(--" + k + ")",
                      }}
                      onClick={() => select(e)}
                    />
                  ))}
              </div>
            </div>
          ))}
        </div>
        <div className="between">
          <small>Day 1</small>
          <small>Day 2</small>
          <small>48 h</small>
        </div>
      </section>
      {event && (
        <section className="detail" key={selected}>
          <h2>
            {event.incident_id}
            <Tag value={event.classification} />
            <button
              onClick={() =>
                follow(
                  "Network Explorer",
                  event.site_id,
                  index(event.start_ts, summary.start_ts),
                  { q, cluster, kind, sort, selected },
                )
              }
            >
              Inspect site
            </button>
          </h2>
          <p>
            {time(event.start_ts)} – {time(event.end_ts)} {zone} ·{" "}
            {event.duration_minutes} min · {event.cluster} ·{" "}
            {event.maintenance_ticket ?? "No maintenance ticket"}
          </p>
          <div className="filters">
            Affected cells{" "}
            {event.affected_cells.map((c) => (
              <button key={c} onClick={() => inspect(c)}>
                {c}
              </button>
            ))}
          </div>
          <button
            className="link"
            onClick={() => seek(index(event.start_ts, summary.start_ts))}
          >
            Replay incident start
          </button>
          <Forensics id={event.incident_id} />
        </section>
      )}
      <div className="filters">
        <input
          type="search"
          aria-label="Search sites"
          placeholder="Search sites"
          value={q}
          onChange={(e) => search(e.target.value)}
        />
        <Select
          label="classifications"
          value={kind}
          options={["planned", "unplanned"]}
          change={setKind}
        />
        <Select
          label="clusters"
          value={cluster}
          options={unique(incidents.map((e) => e.cluster))}
          change={setCluster}
        />
        <select
          aria-label="Sort incidents"
          value={sort}
          onChange={(e) => order(e.target.value)}
        >
          {["Start ↑", "Start ↓", "Duration ↑", "Duration ↓"].map((x) => (
            <option key={x}>{x}</option>
          ))}
        </select>
        {rows.length} incidents
      </div>
      <div className="table investigation">
        <table>
          <thead>
            <tr>
              {[
                "Incident ID",
                "Classification",
                "Site",
                "Cluster",
                "Start " + zone,
                "End " + zone,
                "Duration",
                "Affected cells",
                "Ticket",
              ].map((x) => (
                <th key={x}>{x}</th>
              ))}
            </tr>
          </thead>
          <tbody>
            {rows.map((e) => (
              <tr
                key={e.incident_id}
                onClick={() => select(e)}
                aria-selected={event === e}
              >
                <td>
                  <button className="link">{e.incident_id}</button>
                </td>
                <td>
                  <Tag value={e.classification} />
                </td>
                <td>{e.site_id}</td>
                <td>{e.cluster}</td>
                <td>{time(e.start_ts)}</td>
                <td>{time(e.end_ts)}</td>
                <td>{e.duration_minutes} min</td>
                <td>{e.affected_cells.join(", ")}</td>
                <td>{e.maintenance_ticket ?? "—"}</td>
              </tr>
            ))}
          </tbody>
        </table>
        {!rows.length && <p>No incidents match your filters.</p>}
      </div>
    </>
  );
}
function totals(rows: Run[]) {
  const duration = rows.reduce((a, r) => a + r.duration_minutes, 0);
  return {
    duration,
    one: fmt(rows.reduce((a, r) => a + r.day1_traffic_gb, 0)),
    two: fmt(rows.reduce((a, r) => a + r.day2_traffic_gb, 0)),
    availability: duration
      ? fmt(
          rows.reduce(
            (a, r) => a + r.availability_pct * r.duration_minutes,
            0,
          ) / duration,
          2,
          "%",
        )
      : "—",
  };
}
export function Sleepers({ initial }: { initial: string }) {
  const { runs } = useConsole(),
    list = ids(runs),
    [id, select] = useState(initial || list[0]),
    all = totals(runs);
  return (
    <>
      <Metrics
        items={[
          ["Unique cells", list.length],
          ["Anomaly runs", runs.length],
          ["Sites", unique(runs.map((r) => r.site_id)).length],
          ["Day 1 match", all.one, "GB"],
          ["Day 2", all.two, "GB"],
          ["Availability", all.availability],
        ]}
      />
      <div className="table investigation">
        <table>
          <thead>
            <tr>
              {[
                "Cell ID",
                "Site",
                "Cluster",
                "Runs",
                "Duration",
                "Day 1 match",
                "Day 2",
                "Availability",
              ].map((x) => (
                <th key={x}>{x}</th>
              ))}
            </tr>
          </thead>
          <tbody>
            {list.map((c) => {
              const group = runs.filter((r) => r.cell_id === c),
                s = totals(group);
              return (
                <tr key={c} onClick={() => select(c)} aria-selected={id === c}>
                  <td>
                    <button className="link">{c}</button>
                  </td>
                  <td>{group[0].site_id}</td>
                  <td>{group[0].cluster}</td>
                  <td>{group.length}</td>
                  <td>{s.duration} min</td>
                  <td>{s.one} GB</td>
                  <td>{s.two} GB</td>
                  <td>{s.availability}</td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
      {id ? (
        <Evidence key={id} id={id} />
      ) : (
        <p>No sleeping anomalies detected.</p>
      )}
    </>
  );
}
function Evidence({ id }: { id: string }) {
  const { runs, cache, fail, inspect, time, zone, summary, seek } =
      useConsole(),
    events = runs.filter((e) => e.cell_id === id),
    history = useHistory(cache, id, fail);
  return (
    <section className="detail">
      <h2>
        {id} · Sleeping evidence
        <button onClick={() => inspect(id)}>Inspect cell</button>
      </h2>
      <p>
        Traffic falls despite continued availability. The rule compares matching
        five-minute intervals across both days.
      </p>
      {history ? (
        <Comparison data={history.readings} runs={events} />
      ) : (
        <p>Loading evidence…</p>
      )}
      {events.map((e) => (
        <div className="filters run" key={e.start_ts}>
          <b>
            {time(e.start_ts)} – {time(e.end_ts)} {zone}
          </b>
          {e.duration_minutes} min · {fmt(e.availability_pct)}% available ·{" "}
          {fmt(e.day1_traffic_gb)} → {fmt(e.day2_traffic_gb)} GB
          <button onClick={() => seek(index(e.start_ts, summary.start_ts))}>
            Replay start
          </button>
          <button
            onClick={() => {
              seek(index(e.start_ts, summary.start_ts));
              inspect(id);
            }}
          >
            Inspect at start
          </button>
        </div>
      ))}
      <p>{events[0].reason}</p>
    </section>
  );
}
