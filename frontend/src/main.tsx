import { useEffect, useMemo, useState } from "react";
import { createRoot } from "react-dom/client";
import {
  LayoutDashboard,
  Network,
  TriangleAlert,
  Moon,
  Database,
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
  clearCache,
  stageSnapshot,
  health,
  load,
  useSnapshot,
  type Dataset,
} from "./api";
import { Context, formatter, pages, type Page } from "./shared";
import { Overview, Explorer, Drawer } from "./Network";
import { Incidents, Sleepers, Tracks } from "./Investigate";
import { Diagnostics } from "./Diagnostics";

function App() {
  const [data, setData] = useState<Dataset>(),
    [error, fail] = useState<Error>(),
    [attempt, retry] = useState(0);
  useEffect(() => {
    const controller = new AbortController();
    const handle = (e: Error) => {
      if (!controller.signal.aborted) fail(e);
    };
    load(controller.signal)
      .then((d) => {
        if (!controller.signal.aborted) setData(d);
      })
      .catch(handle);
    const timer = setInterval(
      () => health(controller.signal).catch(handle),
      20000,
    );
    return () => {
      controller.abort();
      clearInterval(timer);
    };
  }, [attempt]);
  if (error)
    return (
      <main className="center" role="alert">
        <h1>NightWatch · API disconnected</h1>
        <p>{error.message}</p>Check that processing is complete and start the
        backend from the project root.
        <pre>
          backend/.venv/Scripts/python.exe -m uvicorn backend.main:app --host
          127.0.0.1 --port 8000
        </pre>
        <button
          onClick={() => {
            clearCache();
            setData(undefined);
            fail(undefined);
            retry(attempt + 1);
          }}
        >
          Retry connection
        </button>
      </main>
    );
  return data ? (
    <Shell data={data} fail={fail} />
  ) : (
    <main className="center" role="status">
      Connecting to NightWatch…
    </main>
  );
}
function Shell({ data, fail }: { data: Dataset; fail: (e: Error) => void }) {
  const [visit, enter] = useState(0),
    [page, setPage] = useState<Page>("Overview"),
    [query, setQuery] = useState(""),
    [search, setSearch] = useState(""),
    [zone, setZone] = useState("UTC"),
    [drawer, open] = useState(""),
    [i, setI] = useState(288),
    [playing, play] = useState(false),
    [speed, setSpeed] = useState(1);
  const time = useMemo(() => formatter(zone), [zone]),
    snap = useSnapshot(i, fail),
    last = data.timeline.length - 1;
  function seek(n: number) {
    play(false);
    setI(Math.min(last, Math.max(0, n)));
  }
  function go(p: Page, q = "") {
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
    if (!playing) return;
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
    Promise.all([tick, stageSnapshot(i + 1, signal)])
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
  }, [i, speed, playing, last, snap, fail]);
  const icons = [LayoutDashboard, Network, TriangleAlert, Moon, Database];
  return (
    <Context.Provider
      value={{
        ...data,
        i,
        zone,
        time,
        seek,
        go,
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
                title={String(name)}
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
              <button onClick={() => seek(0)}>Day 1</button>
              <button onClick={() => seek(288)}>Day 2</button>
              <button onClick={() => seek(last)}>48 h</button>
            </div>
          </div>
          <select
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
        <main id="main" key={visit}>
          {page === "Overview" ? (
            <Overview />
          ) : page === "Network Explorer" ? (
            <Explorer key={query} initial={query} />
          ) : page === "Incidents" ? (
            <Incidents key={query} initial={query} />
          ) : page === "Sleeping Cells" ? (
            <Sleepers key={query} initial={query} />
          ) : (
            <Diagnostics />
          )}
        </main>
      </div>
      {drawer && <Drawer id={drawer} close={() => open("")} />}
    </Context.Provider>
  );
}
createRoot(document.getElementById("root")!).render(<App />);
