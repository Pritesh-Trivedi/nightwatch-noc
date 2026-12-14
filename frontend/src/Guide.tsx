import { useState } from "react";
import { BookOpen, X } from "lucide-react";
const key = "nightwatch.guide.dismissed";
const tips = [
  [
    "Network Fingerprint",
    "Open Network Explorer. Filter by cluster or state, then select a cell to inspect its history.",
  ],
  [
    "Flight Recorder",
    "Drag the timeline or select an event marker to pause at its start. One step is five minutes.",
  ],
  [
    "Datasets",
    "Switch from Baseline to Revised to see late readings and the new rule at the same interval.",
  ],
  [
    "Incidents",
    "Select an incident to seek its start. Inspect its site or open an affected cell.",
  ],
  [
    "Sleeping Cells",
    "Compare the shaded runs against Day 1. Check whether traffic fell while the cell stayed available.",
  ],
  [
    "Change Impact",
    "Compare both datasets and review which histories were recalculated. Copy A6 and A7 here.",
  ],
];
export function Guide() {
  const [open, setOpen] = useState(false),
    [dismissed, dismiss] = useState(() => {
      try {
        return localStorage.getItem(key) === "yes";
      } catch {
        return false;
      }
    });
  function hide() {
    dismiss(true);
    setOpen(false);
    try {
      localStorage.setItem(key, "yes");
    } catch {
      /* Session-only in private browsing. */
    }
  }
  return (
    <div className="guide">
      <div className="row">
        <button
          className="link"
          aria-expanded={open}
          onClick={() => setOpen(!open)}
        >
          <BookOpen />
          Quick guide
        </button>
        {!dismissed && !open && (
          <small>
            Start with a replay marker, then inspect its site or cell.
          </small>
        )}
        {(!dismissed || open) && (
          <button aria-label="Dismiss guide" onClick={hide}>
            <X />
          </button>
        )}
      </div>
      {open && (
        <dl>
          {tips.map(([title, body]) => (
            <div key={title}>
              <dt>{title}</dt>
              <dd>{body}</dd>
            </div>
          ))}
        </dl>
      )}
    </div>
  );
}
