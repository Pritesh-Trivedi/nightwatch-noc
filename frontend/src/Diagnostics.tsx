import { useState } from "react";
import { Copy, Check, ArrowRight } from "lucide-react";
import { fmt, ids, Metrics, useConsole } from "./shared";
export function Answer({
  code,
  label,
  value,
}: {
  code: string;
  label: string;
  value?: string;
}) {
  const [status, set] = useState("");
  async function copy() {
    try {
      await navigator.clipboard.writeText(value!);
      set("Copied");
    } catch {
      set("Select and copy manually");
    }
    setTimeout(() => set(""), 1800);
  }
  return (
    <div className="answer">
      <b>{code}</b>
      <span>{label}</span>
      <code>{value ?? "—"}</code>
      <small aria-live="polite">{status}</small>
      {value && (
        <button aria-label={"Copy " + code} onClick={copy}>
          {status === "Copied" ? <Check /> : <Copy />}
        </button>
      )}
    </div>
  );
}
import type { Dataset, ComparisonReport } from "./api";
export type ReportProps = {
  report?: ComparisonReport | null;
  retry: () => void;
};
export function RevisedAnswers({ report, retry }: ReportProps) {
  if (!report)
    return report === null ? (
      <p role="status">
        Change results unavailable.{" "}
        <button onClick={retry}>Retry comparison</button>
      </p>
    ) : (
      <p role="status">Loading change results…</p>
    );
  return (
    <>
      <Answer
        code="A6"
        label="Revised traffic (GB)"
        value={report.assessment_answers.A6}
      />
      <Answer
        code="A7"
        label="Revised unplanned incidents"
        value={String(report.assessment_answers.A7)}
      />
    </>
  );
}
export function Diagnostics({
  baseline,
  report,
  retry,
}: ReportProps & { baseline: Dataset }) {
  const { diagnostics: d, cache } = useConsole(),
    { summary: s, runs } = baseline,
    bench = baseline.diagnostics.benchmarks ?? [],
    one = bench.find((b) => b.workers === 1),
    four = bench.find((b) => b.workers === 4);
  return (
    <>
      <div className="split">
        <section>
          <h2>
            Assessment answers <small>A1–A5 baseline · A6–A7 revised</small>
          </h2>
          <Answer
            code="A1"
            label="Clean readings"
            value={String(s.clean_readings)}
          />
          <Answer
            code="A2"
            label="Total traffic (GB)"
            value={s.total_traffic_gb.toFixed(2)}
          />
          <Answer
            code="A3"
            label="Unplanned incidents"
            value={String(s.unplanned_incidents)}
          />
          <Answer
            code="A4"
            label="Mean PRB (%)"
            value={s.mean_prb_pct?.toFixed(2)}
          />
          <Answer
            code="A5"
            label="Sleeping cells"
            value={ids(runs).join(",")}
          />
          <RevisedAnswers report={report} retry={retry} />
        </section>
        <section>
          <h2>
            Data quality <small>{cache.version}</small>
          </h2>
          {Object.entries({
            "Raw readings": d.raw_readings,
            "Clean readings": d.clean_readings,
            "Duplicates removed": d.duplicate_readings,
            "Late readings": d.late_readings,
            "Counter resets": d.counter_resets,
            "Missing PRB readings": d.missing_prb_readings,
          }).map(([k, v]) => (
            <div className="answer" key={k}>
              {k}
              <code>{fmt(v, 0)}</code>
            </div>
          ))}
        </section>
      </div>
      <div className="split">
        <section>
          <h2>PRB dictionary discrepancy</h2>
          <p>{d.dictionary_finding}</p>
          <div className="table">
            <table>
              <thead>
                <tr>
                  <th>Vendor</th>
                  <th>Raw min</th>
                  <th>Raw max</th>
                  <th>Multiplier</th>
                  <th>Interpretation</th>
                </tr>
              </thead>
              <tbody>
                {d.vendor_prb_stats.map((v) => (
                  <tr key={v.vendor}>
                    <td>{v.vendor}</td>
                    <td>{v.raw_min ?? "—"}</td>
                    <td>{v.raw_max ?? "—"}</td>
                    <td>× {v.multiplier}</td>
                    <td>
                      {v.multiplier === 100
                        ? "Ratio → percent"
                        : v.multiplier === 1
                          ? "Percent"
                          : "Scaled to percent"}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
        <section>
          <h2>
            Original full-feed benchmarks <small>Baseline only</small>
          </h2>
          <small>Execution time (seconds) · Shorter is better</small>
          {bench.map((b) => (
            <div key={b.workers}>
              <p>
                {b.workers} worker{b.workers === 1 ? "" : "s"} ·{" "}
                {fmt(b.elapsed_seconds)} s · {fmt(b.rows_per_second, 0)} rows/s
              </p>
              <div className="bar">
                <div
                  style={{
                    width:
                      (b.elapsed_seconds /
                        Math.max(
                          ...bench.map((m) => m.elapsed_seconds),
                          0.001,
                        )) *
                        100 +
                      "%",
                    background: "var(--accent)",
                  }}
                />
              </div>
            </div>
          ))}
          {one &&
          four &&
          one.elapsed_seconds > 0 &&
          four.elapsed_seconds > 0 ? (
            <Metrics
              items={[
                [
                  "Speedup",
                  fmt(one.elapsed_seconds / four.elapsed_seconds),
                  "×",
                ],
                [
                  "Time reduction",
                  fmt((1 - four.elapsed_seconds / one.elapsed_seconds) * 100),
                  "%",
                ],
              ]}
            />
          ) : (
            <p>Benchmark comparison unavailable.</p>
          )}
        </section>
      </div>
      <section>
        <h2>Backend processing and delivery</h2>
        <div className="filters">
          {[
            "CSV stream",
            "Cell-based worker partitioning",
            "Deduplication and chronological processing",
            "Network aggregation",
            "SQLite",
            "FastAPI",
            "NightWatch",
          ].map((x, j) => (
            <span className="row" key={x}>
              {j > 0 && <ArrowRight />}
              {x}
            </span>
          ))}
        </div>
      </section>
    </>
  );
}
