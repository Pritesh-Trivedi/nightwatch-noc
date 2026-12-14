import { RevisedAnswers, type ReportProps } from "./Diagnostics";
import { fmt } from "./shared";

function ComparisonRow({
  label,
  before,
  after,
  digits = 0,
}: {
  label: string;
  before?: number;
  after: number;
  digits?: number;
}) {
  const delta = before == null ? null : after - before;
  const percent = before && delta != null ? (delta / before) * 100 : null;
  return (
    <tr>
      <th scope="row">{label}</th>
      <td>{fmt(before, digits)}</td>
      <td>{fmt(after, digits)}</td>
      <td>
        {delta != null && delta > 0 ? "+" : ""}
        {fmt(delta, digits)}
      </td>
      <td>{fmt(percent, 2, "%")}</td>
    </tr>
  );
}
function Scope({
  label,
  count,
  total,
  children,
}: {
  label: string;
  count: number;
  total: number;
  children: string;
}) {
  return (
    <div className="scope">
      <div className="between">
        <strong>{label}</strong>
        <code>
          {count} / {total} cells
        </code>
      </div>
      <div className="bar" aria-hidden="true">
        <div style={{ width: (count / total) * 100 + "%" }} />
      </div>
      <small>{children}</small>
    </div>
  );
}
export function ChangeImpact({ report, retry }: ReportProps) {
  if (!report)
    return (
      <section className="brief">
        <h2>Change comparison</h2>
        <RevisedAnswers report={report} retry={retry} />
      </section>
    );
  const { baseline: b, revised: r, incremental: e, execution } = report;
  // Only the revised threshold is structured. Leave the original blank if
  // the API no longer includes the explicit comparison in the official rule.
  const previous = e.official_request
    .join(" ")
    .match(/down intervals in a row,\s*not\s+(\d+)/i)?.[1];
  const verified = Object.values(e.baseline_artifacts_verified);
  const processing: [string, number][] = [
    ["Late rows received", e.late_rows],
    ["Missing readings recovered", e.inserted_readings],
    ["Existing readings replaced", e.replaced_readings],
    ["Incoming rows ignored", e.ignored_readings],
    ["Affected cells", e.input_affected_cells],
  ];
  return (
    <>
      <section>
        <h2>
          <em>01 /</em>Baseline and revised results
          <small>Both datasets · full 48 hours</small>
        </h2>
        <div
          className="table impact"
          role="region"
          tabIndex={0}
          aria-label="Baseline and revised measures"
        >
          <table>
            <thead>
              <tr>
                {[
                  "Measure",
                  "Baseline",
                  "Revised",
                  "Absolute change",
                  "Change (%)",
                ].map((h) => (
                  <th key={h}>{h}</th>
                ))}
              </tr>
            </thead>
            <tbody>
              <ComparisonRow
                label="Total traffic (GB)"
                before={b.total_traffic_gb}
                after={r.total_traffic_gb}
                digits={2}
              />
              <ComparisonRow
                label="Unplanned incidents"
                before={b.unplanned_incidents}
                after={r.unplanned_incidents}
              />
              <ComparisonRow
                label="Planned incidents"
                before={b.planned_incidents}
                after={r.planned_incidents}
              />
              <ComparisonRow
                label="Clean readings"
                before={b.clean_readings}
                after={r.clean_readings}
              />
              <ComparisonRow
                label="Incident threshold (consecutive down intervals)"
                before={previous ? Number(previous) : undefined}
                after={e.min_down_intervals}
              />
            </tbody>
          </table>
        </div>
        <small>
          Changes use unrounded values. Percentages are relative to the
          baseline.
        </small>
      </section>
      <div className="split impact-grid">
        <section>
          <h2>
            <em>02 /</em>Incremental processing
          </h2>
          {processing.map(([name, value]) => (
            <div className="answer" key={name}>
              {name}
              <code>{fmt(value, 0)}</code>
            </div>
          ))}
          <div className="answer">
            Time to publication
            <code>{fmt(e.elapsed_seconds_to_publication, 3)} s</code>
          </div>
          <div className="answer">
            Complete incremental run
            <code className="amber">{fmt(execution.elapsed_seconds)} s</code>
          </div>
          <small>
            {execution.scope}. Full-feed worker benchmarks appear separately in
            Data &amp; Diagnostics.
          </small>
        </section>
        <div className="stack">
          <section>
            <h2>
              <em>03 /</em>Processing scope
            </h2>
            <Scope
              label="Traffic recalculated"
              count={e.traffic_cells_recalculated}
              total={r.total_cells}
            >
              A changed reading can alter the next counter delta. Only affected
              cells needed a fresh history calculation.
            </Scope>
            <Scope
              label="Incident histories scanned"
              count={e.incident_cell_histories_scanned}
              total={r.total_cells}
            >
              The new threshold applies to every cell, including those without
              late readings.
            </Scope>
            <p className="feed">
              {e.original_kpi_csv_opened
                ? "Original KPI CSV opened"
                : "Original KPI CSV was not opened"}{" "}
              · {verified.filter(Boolean).length}/{verified.length} baseline
              artifacts verified
            </p>
          </section>
          <section>
            <h2>
              <em>04 /</em>Change request answers
            </h2>
            <RevisedAnswers report={report} retry={retry} />
          </section>
        </div>
      </div>
    </>
  );
}
