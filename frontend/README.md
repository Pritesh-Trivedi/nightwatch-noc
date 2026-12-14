# NightWatch frontend

NightWatch replays a historical 48-hour network observation. API connectivity refers to the local results service. The console never presents this data as live telemetry.

## Local startup

Use Node 20.20.2 and npm 10.8.2. From the project root, with the processed FastAPI service already running on 127.0.0.1 port 8000, run

```powershell
cd frontend
npm install
npm run dev
```

Open http://localhost:5173. The Vite dev server requires that port and forwards relative /api requests to http://127.0.0.1:8000. If the service is down, follow the backend README from the project root. An incomplete publication can return HTTP 503 even when the server is running. The frontend does not run ingestion.

## Operator workflow

- The header selector starts on Baseline. Revised loads the late readings and new incident rule. Switching keeps the current page, interval, timezone, speed and density. A running replay waits for the selected dataset and resumes at the same position. Page filters and investigation selections reset on a version change.
- Overview separates the full observation summary from interval readings. Click traffic or PRB to seek. The briefing is assembled from summary fields and distinct anomaly IDs.
- Flight recorder starts paused at interval 288. Use the step, jump, Day 2 and slider controls. At 1× one second advances five dataset minutes. At 8× the target is eight steps per second. Click a colored track segment to pause and open its investigation. Day boundaries always follow dataset UTC intervals. The UTC/IST switch changes displayed times only. The upper date bound is exclusive.
- Network Explorer offers Standard and Compact layouts with the same filters and cell interactions. It groups the fingerprint by cluster, site and cell. There are no geographic coordinates. Search in the command bar with Enter or combine local filters. Focus a tile for details, press Enter to inspect and Escape to close. Chart gaps preserve nulls. In matching-time comparisons, clicking seeks the Day 2 position.
- Incidents uses backend classifications and merged windows. Select a row to inspect the affected cells or filter the explorer to its site. Total duration sums incident minutes, including concurrent incidents.
- Sleeping Cells groups runs by cell, sums traffic within the matching windows and weights availability by qualifying duration. Amber shading shows detected periods. The backend provides the rule and evidence.
- Change Impact always compares both versions using /api/change-request. The table uses unrounded summaries. The original threshold is extracted from the official request text because only the revised threshold is a numeric field. If that wording changes, the original value displays a dash. The scope bars compare affected traffic histories with the global incident pass. The execution scope comes from the publication. Publication timing excludes later exports and cleanup unless the service explicitly includes them. The repeat run is not supplied by the endpoint.
- Data & Diagnostics shows copyable answers, quality counts, vendor scaling, backend architecture and benchmark timings. Speedup divides the one-worker time by the four-worker time. Time reduction is the difference divided by the one-worker time. Benchmarks always describe baseline full-feed processing. A1–A5 use the baseline summary and sorted sleeping IDs in both modes. A6 and A7 come from assessment_answers on the comparison endpoint. Data quality follows the selected version.

## Shift handover and investigation links

Open Shift Handover from the navigation or Preview handover on Overview. The Quick guide on Overview expands inline, remembers dismissal locally when storage is available and can be reopened at any time. Opening the report pauses playback. The preview follows the selected dataset, timezone and replay interval. Use Markdown or Plain text to download, Copy report to copy plain text, or Print / PDF to open the browser print dialog and select Save as PDF.

One structured report supplies every format. Full-period observations and the selected five-minute snapshot are labeled separately. For review, the console ranks up to three unplanned incidents by affected cell count, then duration, then earliest start and ID. This is a deterministic investigation order, not a backend severity assignment. The sleeping-cell section lists each qualifying window with matching traffic and availability. Full-feed performance is always baseline. The change comparison covers both versions and explicitly reports unavailable evidence when comparison loading fails.

Use Investigate to jump to a window, Inspect site to filter the fingerprint or Inspect at start to open a sleeping cell at its anomaly. Back links restore the prior interval, incident selection, search, filters and sorting. Direct navigation and dataset changes clear that return path.

## Advanced investigations

**Incident Forensics.** Select an incident, then expand Incident Forensics below its affected cells. The aligned five-minute strips include every sector, the official incident and approved maintenance. Select a slot to move the flight recorder and compare availability, attributed traffic, PRB and RRC across sectors. Open a cell for history or follow an outage or observed recovery time. The phase table uses the service's before, during and after summaries.

The service supplies six slots of context on each side, clipped at the dataset boundaries. A late first available reading does not establish the precise recovery time across a gap. Same-slot observations have five-minute resolution. Coverage is an observed pattern and cannot establish a physical cause. Traffic attributed after a gap may span earlier slots. The official ticket and classification remain authoritative even when another window overlaps.

**Data Lineage Inspector.** Open a cell and expand the inspector below the selected-interval metrics. Use Earlier, Later, the previous observation link, or enter an interval and choose Go. Changing this position also moves replay. The inspector shows the retained sequence, counter calculation, first observation, reset or gap behavior, stored-delta check, vendor normalization and winner comparison. Dashes represent missing observations. Only retained winners and their predecessors are available. Discarded duplicates and collector arrival times cannot be reconstructed. If one publication is unavailable, the selected calculation can still be inspected.

**Rule Simulator.** Choose 1–12 consecutive down slots (5–60 minutes) and press Run simulation. Compare unofficial counts and signed differences with official counts from the same publication. Before execution the original threshold comes from the official request wording when available. The returned official threshold is authoritative after execution. The server timing excludes network and serialization time. Duration sums merged site minutes and can count concurrent events separately. Select a simulated start or cell to inspect the underlying official replay. No simulated incidents enter the official tracks, answers, reports or caches.

The three read-only endpoints are /api/incidents/{incident_id}/forensics, /api/cells/{cell_id}/lineage and /api/simulations/incidents. All use the current dataset. Lineage includes the interval and simulation includes min_intervals. Investigations load on expansion and can be retried independently. Changing the simulation input invalidates prior results without launching another scan. Cancellation discards client responses but may not stop a scan already running on the server. The client timeout is 30 seconds.

## Implementation

React and TypeScript share the dataset, selected interval and timezone through context. The client in src/api.ts loads static endpoints concurrently, polls health every 20 seconds and requests histories on demand. The two bounded in-memory caches retain up to 32 snapshots and 32 histories. Playback waits for both the clock and the next snapshot, so a slow API can reduce playback speed without skipping samples. A manual seek cancels pending work. Playback stops at the last interval. Retry reloads the dataset, pauses playback and restores the interval, speed, timezone, active page and fingerprint density. Filters and open drawers reset. Each load owns its own caches, keyed by dataset version and API path. Baseline uses default API paths. Revised requests append dataset=revised, including snapshots, history and health. The baseline is retained in memory. Revised loads use fresh cache instances and cancelled requests cannot publish stale data. If revised loading fails, the console shows a notice and keeps baseline available. The comparison request has independent retry handling.

Recharts renders the histories. The fingerprint uses semantic buttons and the drawer uses a native modal dialog. CSS tokens pair warm charcoal surfaces with amber controls, state symbols and text. Locally bundled Space Grotesk, IBM Plex Sans and IBM Plex Mono distinguish headings, interface text and readings. CSS respects reduced motion.

## Verification and production

From frontend, run

```powershell
npm run check
npm run build
npm run preview
```

The build writes dist. Production hosting needs a same-origin /api reverse proxy to FastAPI. No environment secrets are required.

With the development server and backend running, use a second frontend terminal for the integration suite. It requires installed Google Chrome. Set BROWSER_CHANNEL to msedge to use an installed Edge browser instead.

```powershell
npm test
npm run test:advanced
```

The advanced suite checks sector and recovery views, lineage, slider behavior, simulation counts, retries and isolation. It runs axe checks and layout checks at four widths. To run one group, append -- forensics, -- lineage or -- simulation to npm run test:advanced. Optional LINEAGE_CASES accepts comma-separated cellID:interval pairs for local checks without storing personalized fixtures.

Set AUDIT=1 in the environment to report axe WCAG A/AA findings. SHOTS=1 optionally saves local screenshots under ignored node_modules. The suite compares the UI with API data, exercises the replay controls and investigations, checks all seven copied answers, compares both versions of a recovered reading, switches during playback and simulates snapshot, comparison and revised-data failures inside Chrome only. The test needs both versions and the comparison endpoint available.

## Limits

The replay assumes the fixed assessment contract of two 288-interval days. Very short events have small targets on the compact track. The investigation tables provide an alternative. On narrow screens, tables scroll inside their panels and navigation uses icons. Reloading clears navigation and preferences. The interface does not edit backend results.

