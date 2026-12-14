import { useState, useEffect, type ReactNode } from "react";
import { get, type Version } from "./api";
import { useConsole } from "./shared";

// A new query gets a new component lifetime, including on dataset switches.
// Failures stay local so the operator can still use the rest of the console.
type Props<T> = { path: string; children: (value: T) => ReactNode };
export function Evidence<T extends { dataset: Version }>({
  path,
  children,
}: Props<T>) {
  const { cache } = useConsole();
  const url =
    path + (path.includes("?") ? "&" : "?") + "dataset=" + cache.version;
  return (
    <Request<T> key={url} path={url} version={cache.version}>
      {children}
    </Request>
  );
}
function Request<T extends { dataset: Version }>({
  path,
  version,
  children,
}: Props<T> & { version: Version }) {
  const [value, set] = useState<T>(),
    [error, fail] = useState(""),
    [attempt, retry] = useState(0);
  useEffect(() => {
    const controller = new AbortController();
    get<T>(path, controller.signal, undefined, 30000)
      .then((result) => {
        if (result.dataset !== version)
          throw Error("Unexpected dataset. Reload the evidence.");
        if (!controller.signal.aborted) set(result);
      })
      .catch((e) => {
        if (!controller.signal.aborted) fail(e.message);
      });
    return () => controller.abort();
  }, [attempt, path, version]);
  if (error)
    return (
      <div className="filters evidence-error" role="alert">
        Evidence unavailable · {error}
        <button
          onClick={() => {
            fail("");
            retry(attempt + 1);
          }}
        >
          Retry
        </button>
      </div>
    );
  if (!value) return <p role="status">Loading {version} evidence…</p>;
  return children(value);
}
