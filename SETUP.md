# NightWatch initial setup

NightWatch is a DigiPlus IT campus assessment project: a telecom Network Operations Console with a strict three-hour deadline. This checkpoint contains scaffolding and skill discovery only; application implementation awaits the next requirements.

## Intended stack

Python, FastAPI, SQLite, React, Vite and TypeScript. No dependencies have been installed or pinned yet.

Available tooling verified at setup: Python 3.10.0, Node.js 20.20.2, npm 10.8.2 and Git 2.55.0.windows.3.

## Workspace inspection

The initial directory contained only these original datasets, which remain unchanged at the project root:

| File | Bytes | Columns |
| --- | ---: | --- |
| cells.csv | 19,939 | cell_id, site_id, cluster, vendor, band_mhz, status, decommissioned_at |
| kpi_5min.csv | 18,624,515 | ingest_seq, ts, cell_id, dl_bytes_total, prb_util, rrc_conn, drop_calls, call_attempts, avail_sec |
| maintenance.csv | 708 | ticket, site_id, activity, start_ist, end_ist |

Only headers and the first record were inspected; data semantics and quality have not yet been validated. KPI timestamps include UTC offsets; maintenance columns explicitly use IST. Preserve this distinction when implementation requirements arrive.

No existing Git repository, project agent instructions, application files or dependency manifests were found. A local repository was initialized on `main`, with no commit or remote created.

## Directory layout

- `data/`: local datasets and generated data; ignored except the placeholder and optional README.
- `backend/`: future FastAPI and SQLite implementation.
- `frontend/`: future React, Vite and TypeScript implementation.
- `tests/`: future behavior and correctness tests.
- `output/`: generated exports and reports; ignored except the placeholder.

`.gitkeep` files preserve the empty directory layout. `.gitignore` excludes the original CSVs, local data, generated databases and sidecars, generated output and builds, dependencies, virtual environments, caches, logs and common secret files. Dependency lockfiles and example environment files remain trackable.

## Implementation direction

Use a compact engineering console: clear typography, restrained borders, dense readable tables, interactive charts and meaningful status colors paired with text. Prioritize visual hierarchy, keyboard access, visible focus, readable contrast, accessible chart summaries and reduced motion. Avoid excessive rounded cards, gradients, glass effects, decorative icons, oversized headings and unnecessary animation.

Prioritize correct calculations, maintainable code and working functionality within the deadline. Choose behavior tests after concrete requirements arrive; no application tests are appropriate at this scaffold-only checkpoint.

See `SKILLS.md` for the installed skill inventory, relevant readings, applicability and gaps.
