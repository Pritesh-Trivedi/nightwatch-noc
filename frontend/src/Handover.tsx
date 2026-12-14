import { useState } from "react";
import { Copy, Download, Printer, ArrowUpRight } from "lucide-react";
import { states, type Dataset, type ComparisonReport } from "./api";
import { fmt, ids, index, useConsole, type Page } from "./shared";
import type { ReportProps } from "./Diagnostics";

type Evidence = {
  text: string;
  link?: { page: Page; query: string; start: string };
};
type Block = { title: string; lines: Evidence[]; recommendation?: boolean };
const heading = "NightWatch — Shift handover";
const gb = (n: number) => fmt(n, 2, " GB");
const pct = (n: number | null) => fmt(n, 2, "%");

// Build one evidence document for all renderers. Ranking is a review
// recommendation, independent of the backend's incident classification.
function buildHandover(
  data: ReturnType<typeof useConsole>,
  baseline: Dataset,
  report?: ComparisonReport | null,
) {
  const {
    summary: s,
    diagnostics: d,
    incidents,
    runs,
    timeline,
    i,
    time,
    zone,
    cache,
  } = data;
  const version = cache.version === "baseline" ? "Baseline" : "Revised";
  const slot = timeline[i];
  const range = (start: string, end: string) =>
    time(start) + " – " + time(end) + " " + zone;
  const period =
    version +
    " dataset · " +
    range(s.start_ts, s.end_ts) +
    " · " +
    s.start_ts.slice(0, 4) +
    " · End exclusive";
  const unplanned = incidents
    .filter((e) => e.classification === "unplanned")
    .sort(
      (a, b) =>
        b.affected_cells.length - a.affected_cells.length ||
        b.duration_minutes - a.duration_minutes ||
        a.start_ts.localeCompare(b.start_ts) ||
        a.incident_id.localeCompare(b.incident_id),
    );
  const top = unplanned.slice(0, 3);
  const ordered = runs
    .slice()
    .sort(
      (a, b) =>
        a.cell_id.localeCompare(b.cell_id) ||
        a.start_ts.localeCompare(b.start_ts),
    );
  const longest = runs
    .slice()
    .sort(
      (a, b) =>
        b.duration_minutes - a.duration_minutes ||
        a.start_ts.localeCompare(b.start_ts),
    )[0];
  const actions: Evidence[] = [];
  if (top.length)
    actions.push({
      text:
        "Check recovery at " +
        top[0].site_id +
        " first. Compare affected sectors with neighbouring intervals and confirm the last down reading.",
    });
  if (longest)
    actions.push({
      text:
        "Review " +
        longest.cell_id +
        " at " +
        time(longest.start_ts) +
        " " +
        zone +
        " first among sleeping cells. Its " +
        longest.duration_minutes +
        " min run is the longest. Check traffic counters alongside availability before escalating.",
    });
  if (slot.down_cells || slot.missing_cells)
    actions.push({
      text: "Inspect down and missing cells at the replay position. Check collection gaps separately from service outages.",
    });
  if (d.missing_prb_readings)
    actions.push({
      text: "Check PRB coverage and vendor scaling before comparing utilization across vendors.",
    });
  const performance: Evidence[] = baseline.diagnostics.benchmarks.map((b) => ({
    text:
      "Baseline full feed · " +
      b.workers +
      " worker" +
      (b.workers === 1 ? "" : "s") +
      " · " +
      fmt(b.elapsed_seconds) +
      " s · " +
      fmt(b.rows_per_second, 0) +
      " rows/s.",
  }));
  if (!performance.length)
    performance.push({ text: "Baseline full-feed benchmarks unavailable." });
  const change: Evidence[] = [];
  if (report) {
    const { baseline: original, revised, incremental: e, execution } = report;
    change.push(
      {
        text:
          "Baseline → revised · Traffic " +
          gb(original.total_traffic_gb) +
          " → " +
          gb(revised.total_traffic_gb) +
          " · Unplanned incidents " +
          original.unplanned_incidents +
          " → " +
          revised.unplanned_incidents +
          " · Clean readings " +
          fmt(original.clean_readings, 0) +
          " → " +
          fmt(revised.clean_readings, 0) +
          ".",
      },
      {
        text:
          e.late_rows +
          " incoming rows · " +
          e.inserted_readings +
          " inserted · " +
          e.replaced_readings +
          " replaced · " +
          e.ignored_readings +
          " ignored. Traffic recalculated for " +
          e.traffic_cells_recalculated +
          " cells. The " +
          e.min_down_intervals +
          "-interval incident rule scanned " +
          e.incident_cell_histories_scanned +
          " histories. Original KPI CSV " +
          (e.original_kpi_csv_opened ? "opened" : "not opened") +
          ".",
      },
    );
    performance.push({
      text:
        "Incremental run · " +
        fmt(execution.elapsed_seconds) +
        " s. " +
        execution.scope +
        ". The workload differs from the full-feed benchmarks.",
    });
  } else
    change.push({
      text: "Comparison and incremental processing evidence unavailable. The selected dataset observations remain valid.",
    });
  const blocks: Block[] = [
    {
      title: "Network health",
      lines: [
        {
          text:
            "Full period · " +
            s.total_sites +
            " sites · " +
            s.total_cells +
            " cells · " +
            gb(s.total_traffic_gb) +
            " traffic · " +
            pct(s.mean_prb_pct) +
            " mean PRB utilization.",
        },
        {
          text:
            "Replay interval " +
            i +
            " · " +
            time(slot.ts) +
            " " +
            zone +
            " · " +
            gb(slot.traffic_gb) +
            " traffic · " +
            pct(slot.mean_prb_pct) +
            " mean PRB · " +
            states.map((st) => slot[`${st}_cells`] + " " + st).join(" · ") +
            ".",
        },
        {
          text:
            incidents.length +
            " merged incidents · " +
            s.unplanned_incidents +
            " unplanned · " +
            s.planned_incidents +
            " planned · " +
            ids(runs).length +
            " unique sleeping cells in " +
            runs.length +
            " runs.",
        },
      ],
    },
    {
      title: "Priority investigations",
      recommendation: true,
      lines: [
        {
          text: "Review up to three unplanned incidents, ordered by affected cell count, then longest duration and earliest start.",
        },
        ...top.map((e, n): Evidence => ({
          text:
            n +
            1 +
            " · " +
            e.incident_id +
            " · " +
            e.site_id +
            " / " +
            e.cluster +
            " · " +
            range(e.start_ts, e.end_ts) +
            " · " +
            e.duration_minutes +
            " min · " +
            e.affected_cells.join(", "),
          link: { page: "Incidents", query: e.incident_id, start: e.start_ts },
        })),
        ...actions,
      ],
    },
    {
      title: "Sleeping-cell evidence",
      lines: ordered.length
        ? [
            {
              text: "Matching Day 1 → Day 2 traffic during each detected window. Availability is measured within the run.",
            },
            ...ordered.map((e): Evidence => ({
              text:
                e.cell_id +
                " · " +
                e.site_id +
                " / " +
                e.cluster +
                " · " +
                range(e.start_ts, e.end_ts) +
                " · " +
                e.duration_minutes +
                " min · " +
                gb(e.day1_traffic_gb) +
                " → " +
                gb(e.day2_traffic_gb) +
                " · " +
                pct(e.availability_pct) +
                " available",
              link: {
                page: "Sleeping Cells",
                query: e.cell_id,
                start: e.start_ts,
              },
            })),
            ...[...new Set(runs.map((e) => e.reason))].map((text) => ({
              text,
            })),
          ]
        : [{ text: "No sleeping runs detected." }],
    },
    {
      title: "Data quality and vendor PRB normalization",
      lines: [
        {
          text:
            fmt(d.raw_readings, 0) +
            " raw readings · " +
            fmt(d.clean_readings, 0) +
            " clean · " +
            fmt(d.duplicate_readings, 0) +
            " duplicates removed · " +
            fmt(d.late_readings, 0) +
            " late · " +
            d.counter_resets +
            " counter resets · " +
            fmt(d.missing_prb_readings, 0) +
            " missing PRB readings.",
        },
        { text: d.dictionary_finding },
      ],
    },
    { title: "Official change impact", lines: change },
    { title: "Processing performance", lines: performance },
  ];
  return { period, blocks };
}

function serialize(
  { period, blocks }: ReturnType<typeof buildHandover>,
  markdown: boolean,
) {
  const lines = [(markdown ? "# " : "") + heading, "", period];
  for (const block of blocks) {
    const label = block.recommendation ? "Recommendations" : "Observed";
    lines.push("", (markdown ? "## " : "") + label + " — " + block.title, "");
    for (const line of block.lines) lines.push("- " + line.text);
  }
  return lines.join("\n") + "\n";
}

export function Handover({
  baseline,
  report,
  retry,
  loading,
}: ReportProps & { baseline: Dataset; loading: boolean }) {
  const data = useConsole(),
    [status, setStatus] = useState("");
  const doc = buildHandover(data, baseline, report);
  const text = serialize(doc, false);
  const busy = loading || report === undefined;
  const name =
    "nightwatch-" +
    data.cache.version +
    "-" +
    data.summary.start_ts.slice(0, 10) +
    "-interval-" +
    data.i;
  function download(markdown: boolean) {
    const blob = new Blob([markdown ? serialize(doc, true) : text], {
      type: (markdown ? "text/markdown" : "text/plain") + ";charset=utf-8",
    });
    const url = URL.createObjectURL(blob),
      anchor = document.createElement("a");
    anchor.href = url;
    anchor.download = name + (markdown ? ".md" : ".txt");
    anchor.click();
    setTimeout(() => URL.revokeObjectURL(url), 30000);
  }
  async function copy() {
    try {
      await navigator.clipboard.writeText(text);
      setStatus("Report copied");
    } catch {
      setStatus("Clipboard unavailable. Select the preview to copy manually.");
    }
  }
  return (
    <>
      <div className="filters report-tools">
        <button disabled={busy} onClick={() => download(true)}>
          <Download />
          Markdown
        </button>
        <button disabled={busy} onClick={() => download(false)}>
          <Download />
          Plain text
        </button>
        <button disabled={busy} onClick={copy}>
          <Copy />
          Copy report
        </button>
        <button disabled={busy} onClick={() => window.print()}>
          <Printer />
          Print / PDF
        </button>
        <small role="status">{status}</small>
        {report === null && <button onClick={retry}>Retry comparison</button>}
      </div>
      <article className="handover" aria-label="Report preview">
        <h2>{heading}</h2>
        <p>{doc.period}</p>
        {doc.blocks.map((block, j) => (
          <section
            key={block.title}
            className={block.recommendation ? "recommend" : ""}
          >
            <h3>
              <em>
                0{j + 1} /{" "}
                {block.recommendation ? "Recommendations" : "Observed"}
              </em>
              {block.title}
            </h3>
            <ul>
              {block.lines.map(({ text, link }, n) => (
                <li key={n}>
                  {text}
                  {link && (
                    <button
                      className="link"
                      aria-label={
                        "Investigate " +
                        link.query +
                        " at " +
                        data.time(link.start)
                      }
                      onClick={() =>
                        data.follow(
                          link.page,
                          link.query,
                          index(link.start, data.summary.start_ts),
                        )
                      }
                    >
                      Investigate <ArrowUpRight />
                    </button>
                  )}
                </li>
              ))}
            </ul>
          </section>
        ))}
      </article>
    </>
  );
}
