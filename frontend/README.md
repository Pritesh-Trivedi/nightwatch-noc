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

- Overview separates the full observation summary from interval readings. Click traffic or PRB to seek. The briefing is assembled from summary fields and distinct anomaly IDs.
- Flight recorder starts paused at interval 288. Use the step, jump, Day 2 and slider controls. At 1× one second advances five dataset minutes. At 8× the target is eight steps per second. Click a colored track segment to pause and open its investigation. Day boundaries always follow dataset UTC intervals. The UTC/IST switch changes displayed times only. The upper date bound is exclusive.
- Network Explorer groups the fingerprint by cluster, site and cell. There are no geographic coordinates. Search in the command bar with Enter or combine local filters. Focus a tile for details, press Enter to inspect and Escape to close. Chart gaps preserve nulls. In matching-time comparisons, clicking seeks the Day 2 position.
- Incidents uses backend classifications and merged windows. Select a row to inspect the affected cells or filter the explorer to its site. Total duration sums incident minutes, including concurrent incidents.
- Sleeping Cells groups runs by cell, sums traffic within the matching windows and weights availability by qualifying duration. Amber shading shows detected periods. The backend provides the rule and evidence.
- Data & Diagnostics shows copyable answers, quality counts, vendor scaling, backend architecture and benchmark timings. Speedup divides the one-worker time by the four-worker time. Time reduction is the difference divided by the one-worker time. A6 and A7 await the change request.

## Implementation

React and TypeScript share the dataset, selected interval and timezone through context. The client in src/api.ts loads static endpoints concurrently, polls health every 20 seconds and requests histories on demand. The two bounded in-memory caches retain up to 32 snapshots and 32 histories. Playback waits for both the clock and the next snapshot, so a slow API can reduce playback speed without skipping samples. A manual seek cancels pending work. Playback stops at the last interval. Retry reloads the dataset and resets the session.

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
```

Set AUDIT=1 in the environment to report axe WCAG A/AA findings. SHOTS=1 optionally saves local screenshots under ignored node_modules. The suite compares the UI with API data, exercises the replay controls and investigations, reads copied answers and simulates a failing snapshot request in the browser only.

## Limits

The replay assumes the fixed assessment contract of two 288-interval days. Very short events have small targets on the compact track. The investigation tables provide an alternative. On narrow screens, tables scroll inside their panels and navigation uses icons. Reloading clears navigation and preferences. The interface does not edit backend results.

