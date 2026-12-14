import { useId, useMemo } from "react";
import {
  usePlotArea,
  AreaChart,
  ResponsiveContainer,
  Area,
  ReferenceLine,
  ReferenceArea,
  CartesianGrid,
  XAxis,
  YAxis,
  Tooltip,
} from "recharts";
import { fmt, index, useConsole } from "./shared";
import type { Run, Reading } from "./api";
type Series = {
  ts: string;
  traffic_gb: number | null;
  avail_sec?: number | null;
  prb_pct?: number | null;
  mean_prb_pct?: number | null;
};
const amber = "#f2b84b",
  green = "#a4b99b";
function PlotBounds() {
  const plot = usePlotArea();
  return plot ? (
    <rect {...plot} className="plot-bounds" fill="none" pointerEvents="none" />
  ) : null;
}
export function Chart({
  data,
  field = "traffic_gb",
  runs = [],
  compare = false,
}: {
  data: Series[];
  field?: keyof Omit<Series, "ts">;
  runs?: Run[];
  compare?: boolean;
}) {
  const { i, seek, time, zone, summary } = useConsole(),
    id = useId().replaceAll(":", ""),
    traffic = field === "traffic_gb",
    color = traffic && !compare ? amber : green;
  const values = useMemo(
    () =>
      data.slice(0, compare ? 288 : 576).map((r, k) => ({
        k,
        first: r[field],
        second: data[k + 288]?.[field],
      })),
    [data, compare, field],
  );
  const pos = compare ? i % 288 : i,
    unit = traffic ? " GB" : field === "avail_sec" ? " s" : "%",
    ticks = compare ? [0, 72, 144, 216, 287] : [0, 144, 288, 432, 575];
  return (
    <div
      className="chart"
      onClick={(e) => {
        const plot = e.currentTarget
          .querySelector(".plot-bounds")
          ?.getBoundingClientRect();
        if (
          !plot?.width ||
          e.clientX < plot.left ||
          e.clientX > plot.right ||
          e.clientY < plot.top ||
          e.clientY > plot.bottom
        )
          return;
        const fraction = (e.clientX - plot.left) / plot.width;
        seek(Math.round(fraction * (values.length - 1)) + (compare ? 288 : 0));
      }}
      role="group"
      aria-label={
        (traffic
          ? "Traffic in GB"
          : field === "avail_sec"
            ? "Availability seconds"
            : "PRB percent") +
        " by five-minute interval in " +
        zone
      }
    >
      <ResponsiveContainer width="100%" height="100%" minWidth={0}>
        <AreaChart
          data={values}
          margin={{ top: 12, right: 26, bottom: 0, left: 0 }}
        >
          <defs>
            <linearGradient id={id} x1="0" y1="0" x2="0" y2="1">
              <stop offset="0%" stopColor={color} stopOpacity={0.28} />
              <stop offset="100%" stopColor={color} stopOpacity={0.015} />
            </linearGradient>
          </defs>
          <CartesianGrid
            vertical={false}
            stroke="#3c4038"
            strokeDasharray="3 4"
          />
          <XAxis
            dataKey="k"
            ticks={ticks}
            tickFormatter={(k) =>
              !compare && (k === 0 || k === 288)
                ? "Day " + (k === 0 ? 1 : 2)
                : time(data[k].ts, true)
            }
            tick={{ fill: "#b6b9ad", fontSize: 11 }}
            tickLine={false}
            axisLine={false}
            tickMargin={8}
            minTickGap={6}
          />
          <YAxis
            width={43}
            tick={{ fill: "#b6b9ad", fontSize: 11 }}
            tickLine={false}
            axisLine={false}
            tickFormatter={(v) => v + (unit === "%" ? "%" : "")}
            tickCount={5}
          />
          <Tooltip
            filterNull={false}
            isAnimationActive={false}
            content={({ active, label }) => {
              const k = Number(label);
              return active && values[k] ? (
                <div className="tip">
                  {compare ? "Day 1 · " : ""}
                  {time(data[k].ts)} {zone}
                  <b>{fmt(values[k].first, traffic ? 4 : 2, unit)}</b>
                  {compare && (
                    <>
                      Day 2 · {time(data[k + 288].ts)} {zone}
                      <b>{fmt(values[k].second, 4, unit)}</b>
                    </>
                  )}
                </div>
              ) : null;
            }}
          />
          {runs.map((r) => (
            <ReferenceArea
              key={r.start_ts}
              x1={index(r.start_ts, summary.start_ts) - (compare ? 288 : 0)}
              x2={Math.min(
                values.length - 1,
                index(r.end_ts, summary.start_ts) - (compare ? 288 : 0),
              )}
              fill="#f2b84b"
              fillOpacity={0.18}
            />
          ))}
          {!compare && (
            <ReferenceLine x={288} stroke="#91968a" strokeDasharray="4 4" />
          )}
          <Area
            dataKey="first"
            stroke={color}
            fill={"url(#" + id + ")"}
            strokeWidth={1.6}
            isAnimationActive={false}
            dot={false}
          />
          {compare && (
            <Area
              dataKey="second"
              stroke="#f2b84b"
              fill="none"
              strokeWidth={2}
              isAnimationActive={false}
              dot={false}
            />
          )}
          <ReferenceLine x={pos} stroke="#fffdeb" strokeWidth={1.5} />
          <PlotBounds />
        </AreaChart>
      </ResponsiveContainer>
    </div>
  );
}
export function Comparison({ data, runs }: { data: Reading[]; runs: Run[] }) {
  return (
    <>
      <h3>Matching time of day · GB</h3>
      <div className="row">
        <span className="green">━ Day 1</span>
        <span className="amber">━ Day 2</span>
        {runs.length > 0 && <small>Shaded periods show sleeping runs</small>}
      </div>
      <Chart data={data} compare runs={runs} />
    </>
  );
}
