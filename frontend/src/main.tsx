import { useCallback, useEffect, useMemo, useState } from "react";
import { createRoot } from "react-dom/client";
import {
  LayoutDashboard,
  Network,
  TriangleAlert,
  Moon,
  Database,
  GitCompareArrows,
  FileText,
  SlidersHorizontal,
  Search,
  CalendarDays,
  Play,
  Pause,
  SkipBack,
  SkipForward,
  StepBack,
  StepForward,
  History,
} from "lucide-react";
import "@fontsource-variable/space-grotesk/index.css";
import "@fontsource/ibm-plex-sans/latin-400.css";
import "@fontsource/ibm-plex-sans/latin-600.css";
import "@fontsource/ibm-plex-mono/latin-500.css";
import "./style.css";
import {
  comparison,
  type ComparisonReport,
  type Version,
  stageSnapshot,
  health,
  load,
  useSnapshot,
  type Dataset,
} from "./api";
import {
  Context,
  formatter,
  pages,
  type IncidentFilters,
  type Page,
} from "./shared";
import { Overview, Explorer, Drawer } from "./Network";
import { Incidents, Sleepers, Tracks } from "./Investigate";
import { Diagnostics } from "./Diagnostics";

import { Simulator } from "./Simulator";
import { Handover } from "./Handover";
import { ChangeImpact } from "./ChangeImpact";
function useSession() {
  const [page, setPage] = useState<Page>("Overview"),
    [zone, setZone] = useState("UTC"),
    [i, setI] = useState(288),
    [speed, setSpeed] = useState(1),
    [compact, setCompact] = useState(false);
  return {
    page,
    setPage,
    zone,
    setZone,
    i,
    setI,
    speed,
    setSpeed,
    compact,
    setCompact,
  };
}
function App() {
  const session = useSession();
  const [baseline, setBaseline] = useState<Dataset>(),
    [revised, setRevised] = useState<Dataset>(),
    [target, choose] = useState<Version>("baseline"),
    [notice, warn] = useState(""),
    [report, setReport] = useState<ComparisonReport | null>(),
    [revision, refresh] = useState(0),
    [error, fail] = useState<Error>(),
    [attempt, retry] = useState(0);
  useEffect(() => {
    const controller = new AbortController();
    const handle = (e: Error) => {
      if (!controller.signal.aborted) fail(e);
    };
    load(controller.signal, "baseline")
      .then((d) => {
        if (!controller.signal.aborted) setBaseline(d);
      })
      .catch(handle);
    return () => controller.abort();
  }, [attempt]);
  useEffect(() => {
    const request = new AbortController();
    setReport(undefined);
    comparison(request.signal)
      .then((result) => {
        if (!request.signal.aborted) setReport(result);
      })
      .catch(() => {
        if (!request.signal.aborted) setReport(null);
      });
    return () => request.abort();
  }, [attempt, revision]);
  const fallback = useCallback(() => {
    setRevised(undefined);
    choose("baseline");
    warn("Revised data unavailable. Showing baseline results.");
  }, []);
  useEffect(() => {
    if (target !== "revised") return;
    const request = new AbortController();
    load(request.signal, target)
      .then((result) => {
        if (!request.signal.aborted) setRevised(result);
      })
      .catch(() => {
        if (!request.signal.aborted) fallback();
      });
    return () => request.abort();
  }, [target, fallback]);
  const data = target === "revised" && revised ? revised : baseline;
  const onFailure = data?.cache.version === "revised" ? fallback : fail;
  useEffect(() => {
    if (!data || error) return;
    const request = new AbortController();
    const timer = setInterval(
      () =>
        health(request.signal, data.cache.version).catch((e) => {
          if (!request.signal.aborted) onFailure(e);
        }),
      20000,
    );
    return () => {
      request.abort();
      clearInterval(timer);
    };
  }, [data, error, onFailure]);
  function select(version: Version) {
    if (version === target) return;
    warn("");
    setRevised(undefined);
    choose(version);
  }
  const controls = {
    target,
    select,
    notice,
    report,
    retryReport: () => refresh((n) => n + 1),
  };

  if (error)
    return (
      <main className="center" role="alert">
        <h1>NightWatch · API disconnected</h1>
        <p>{error.message}</p>
        <p>
          Replay paused. If processing is underway, wait for publication and
          retry. If the service is stopped, run one of these commands from the
          project root.
        </p>
        <strong>Windows project environment</strong>
        <pre>
          backend/.venv/Scripts/python.exe -m uvicorn backend.main:app --host
          127.0.0.1 --port 8000
        </pre>
        <strong>Activated Python environment</strong>
        <pre>
          python -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
        </pre>
        <button
          onClick={() => {
            setBaseline(undefined);
            setRevised(undefined);
            choose("baseline");
            warn("");
            fail(undefined);
            retry(attempt + 1);
          }}
        >
          Retry connection
        </button>
      </main>
    );
  return data && baseline ? (
    <Shell
      data={data}
      baseline={baseline}
      controls={controls}
      fail={onFailure}
      session={session}
    />
  ) : (
    <main className="center" role="status">
      Connecting to NightWatch…
    </main>
  );
}
type ReturnPoint = {
  page: Page;
  query: string;
  interval: number;
  scroll: number;
  filters?: IncidentFilters;
};
function Shell({
  data,
  baseline,
  controls,
  fail,
  session,
}: {
  data: Dataset;
  baseline: Dataset;
  controls: {
    target: Version;
    select: (v: Version) => void;
    notice: string;
    report?: ComparisonReport | null;
    retryReport: () => void;
  };
  fail: (e: Error) => void;
  session: ReturnType<typeof useSession>;
}) {
  const {
    page,
    setPage,
    zone,
    setZone,
    i,
    setI,
    speed,
    setSpeed,
    compact,
    setCompact,
  } = session;
  const { target, select, notice, report, retryReport } = controls;
  const loading = target !== data.cache.version;
  const [trail, setTrail] = useState<ReturnPoint[]>([]),
    [restored, restore] = useState<IncidentFilters>();
  const [visit, enter] = useState(0),
    [query, setQuery] = useState(""),
    [search, setSearch] = useState(""),
    [drawer, open] = useState(""),
    [playing, play] = useState(false);
  const time = useMemo(() => formatter(zone), [zone]),
    snap = useSnapshot(data.cache, i, fail),
    last = data.timeline.length - 1;
  function seek(n: number) {
    play(false);
    setI(Math.min(last, Math.max(0, n)));
  }
  useEffect(() => {
    setTrail([]);
    restore(undefined);
  }, [data.cache]);
  function go(p: Page, q = "") {
    setTrail([]);
    restore(undefined);
    navigate(p, q);
  }
  function follow(
    p: Page,
    q: string,
    interval: number,
    filters?: IncidentFilters & { selected: string },
  ) {
    setTrail((list) => [
      ...list,
      {
        page,
        query: filters?.selected ?? query,
        interval: i,
        scroll: window.scrollY,
        filters,
      },
    ]);
    restore(undefined);
    seek(interval);
    navigate(p, q);
  }
  const previous = trail.at(-1);
  function back() {
    if (!previous) return;
    setTrail(trail.slice(0, -1));
    restore(previous.filters);
    seek(previous.interval);
    navigate(previous.page, previous.query);
    requestAnimationFrame(() => window.scrollTo(0, previous.scroll));
  }
  function navigate(p: Page, q: string) {
    if (p === "Shift Handover" || p === "Rule Simulator") play(false);
    enter((n) => n + 1);
    setPage(p);
    setQuery(q);
    window.scrollTo(0, 0);
  }
  function inspect(id: string) {
    play(false);
    open(id);
  }
  useEffect(() => {
    if (!playing || loading) return;
    if (i === last) {
      play(false);
      return;
    }
    if (!snap) return;
    const controller = new AbortController();
    const { signal } = controller;
    let timer: number;
    const tick = new Promise<void>((resolve) => {
      timer = window.setTimeout(resolve, 1000 / speed);
    });
    Promise.all([tick, stageSnapshot(data.cache, i + 1, signal)])
      .then(() => {
        if (!signal.aborted) setI(i + 1);
      })
      .catch((e) => {
        if (!signal.aborted) fail(e);
      });
    return () => {
      controller.abort();
      clearTimeout(timer);
    };
  }, [i, speed, playing, last, snap, fail, data.cache, setI, loading]);
  const icons = [
    LayoutDashboard,
    Network,
    TriangleAlert,
    Moon,
    Database,
    GitCompareArrows,
    FileText,
    SlidersHorizontal,
  ];
  return (
    <Context.Provider
      value={{
        ...data,
        i,
        zone,
        time,
        seek,
        go,
        follow,
        restored,
        inspect,
        snapshot: snap?.cells,
        fail,
      }}
    >
      <a className="skip" href="#main">
        Skip to content
      </a>
      <aside>
        <div className="brand">
          <svg width="32" height="32" viewBox="0 0 32 32" aria-hidden="true">
            <path
              stroke="currentColor"
              strokeWidth="3.5"
              d="M3 12v9m6-15v20m6-16v12m6-20v28m6-18v9"
            />
          </svg>
          <b>NightWatch</b>
        </div>
        <small>Network Operations Console</small>
        <nav>
          {pages.map((p, j) => {
            const Icon = icons[j];
            return (
              <button
                key={p}
                aria-label={p}
                title={p}
                aria-current={page === p ? "page" : undefined}
                onClick={() => go(p)}
              >
                <Icon />
                <span>{p}</span>
              </button>
            );
          })}
        </nav>
        <div className="foot">
          <History /> Historical replay
          <br />
          <small>48 hours · 5 min intervals</small>
        </div>
      </aside>
      <div className="workspace">
        <header>
          <h1>{page}</h1>
          <span className="range">
            <CalendarDays />
            {time(data.summary.start_ts)} – {time(data.summary.end_ts)}{" "}
            {data.summary.start_ts.slice(0, 4)}
          </span>
          <form
            onSubmit={(e) => {
              e.preventDefault();
              go("Network Explorer", search.trim());
              setSearch("");
            }}
          >
            <Search />
            <input
              type="search"
              placeholder="Find cell or site…"
              aria-label="Find cell or site and press Enter"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
            />
          </form>
          <span className="online">API connected</span>
          <div
            className="switch datasets"
            role="group"
            aria-label="Network dataset"
          >
            {(["baseline", "revised"] as const).map((v) => (
              <button
                key={v}
                aria-pressed={data.cache.version === v}
                onClick={() => {
                  setQuery("");
                  select(v);
                }}
              >
                {v === "baseline" ? "Baseline" : "Revised"}
              </button>
            ))}
          </div>
          <div className="switch">
            {["UTC", "IST"].map((z) => (
              <button
                key={z}
                aria-pressed={z === zone}
                onClick={() => setZone(z)}
              >
                {z}
              </button>
            ))}
          </div>
        </header>
        {(loading || notice) && (
          <div role="status" className="dataset-note">
            {loading
              ? "Loading revised results… Baseline remains visible."
              : notice}
            <button
              className="link"
              onClick={() => select(loading ? "baseline" : "revised")}
            >
              {loading ? "Cancel" : "Retry revised"}
            </button>
          </div>
        )}
        <div className="replay">
          <div className="stamp">
            <label>Flight recorder</label>
            <b>
              {time(data.timeline[i].ts)} {zone}
            </b>
            <small>
              Day {i < 288 ? 1 : 2} · Interval {i} / {last}
            </small>
          </div>
          <div className="row">
            {(
              [
                ["Start", SkipBack, 0],
                ["Previous", StepBack, i - 1],
                [playing ? "Pause" : "Play", playing ? Pause : Play, -2],
                ["Next", StepForward, i + 1],
                ["End", SkipForward, last],
              ] as const
            ).map(([name, Icon, n]) => (
              <button
                key={String(name)}
                className={n === -2 ? "primary" : ""}
                aria-label={String(name)}
                title={
                  {
                    Start: "Jump to the first interval",
                    Previous: "Step back five minutes",
                    Play:
                      i === last
                        ? "Restart replay from Day 1"
                        : "Start historical replay",
                    Pause: "Pause at the current interval",
                    Next: "Advance five minutes",
                    End: "Jump to the final interval",
                  }[name]
                }
                disabled={
                  n !== -2 && (Number(n) < 0 || Number(n) > last || n === i)
                }
                onClick={() => {
                  if (n === -2) {
                    if (i === last) setI(0);
                    play(!playing);
                  } else seek(Number(n));
                }}
              >
                <Icon />
              </button>
            ))}
          </div>
          <div className="scrub">
            <Tracks />
            <input
              title="Drag or use arrow keys to seek in five-minute steps"
              aria-label="Replay interval"
              type="range"
              min={0}
              max={last}
              value={i}
              onChange={(e) => seek(+e.target.value)}
              style={{
                background:
                  "linear-gradient(to right,var(--accent) " +
                  (i / last) * 100 +
                  "%,#505449 0)",
              }}
            />
            <div>
              <button
                title="Jump to the start of Day 1"
                onClick={() => seek(0)}
              >
                Day 1
              </button>
              <button
                title="Jump to the start of Day 2"
                onClick={() => seek(288)}
              >
                Day 2
              </button>
              <button
                title="Jump to the last five-minute interval"
                onClick={() => seek(last)}
              >
                48 h
              </button>
            </div>
          </div>
          <select
            title="Playback speed · 1× advances five dataset minutes per second"
            aria-label="Playback speed"
            value={speed}
            onChange={(e) => setSpeed(+e.target.value)}
          >
            {[1, 2, 4, 8].map((s) => (
              <option key={s} value={s}>
                {s}×
              </option>
            ))}
          </select>
          <div
            className="speed"
            title="1× advances one five-minute interval per second"
          >
            {playing ? "Running" : "Paused"}
            <small>
              {speed} step{speed > 1 ? "s" : ""}/s
            </small>
          </div>
        </div>
        <main
          id="main"
          key={visit + data.cache.version}
          data-dataset={data.cache.version}
        >
          {previous && (
            <div>
              <button className="link" onClick={back}>
                ← Back to {previous.page}
              </button>
            </div>
          )}
          {page === "Rule Simulator" ? (
            <Simulator report={report} loading={loading} />
          ) : page === "Shift Handover" ? (
            <Handover
              baseline={baseline}
              report={report}
              retry={retryReport}
              loading={loading}
            />
          ) : page === "Overview" ? (
            <Overview />
          ) : page === "Network Explorer" ? (
            <Explorer
              key={query}
              initial={query}
              compact={compact}
              setCompact={setCompact}
            />
          ) : page === "Incidents" ? (
            <Incidents key={query} initial={query} />
          ) : page === "Sleeping Cells" ? (
            <Sleepers key={query} initial={query} />
          ) : page === "Change Impact" ? (
            <ChangeImpact report={report} retry={retryReport} />
          ) : (
            <Diagnostics
              baseline={baseline}
              report={report}
              retry={retryReport}
            />
          )}
        </main>
      </div>
      {drawer && <Drawer id={drawer} close={() => open("")} />}
    </Context.Provider>
  );
}
createRoot(document.getElementById("root")!).render(<App />);
