# NightWatch backend

The official change request is implemented and verified: **A6 = 61760.13 GB; A7 = 13**. See [OFFICIAL_CHANGE_REQUEST.md](OFFICIAL_CHANGE_REQUEST.md) for incremental execution, measurements, verification and versioned API access. Existing requests remain baseline; append `?dataset=revised` for revised data or use `/api/change-request` for comparison. Original A1-A5 are preserved.

This backend processes the assessment CSV feed and serves the fixed frontend API. Run commands from the project root (`E:\digiplus` on this machine). The original datasets are read only and remain excluded from Git. No application data is sent to an external service.

## Install and run

Python 3.10 is supported. Dependencies are pinned to the versions actually available and tested on the assessment machine. A virtual environment is optional but recommended on a fresh checkout:

```powershell
python -m venv backend/.venv
backend/.venv/Scripts/python.exe -m pip install -r backend/requirements.txt
backend/.venv/Scripts/python.exe -m backend.pipeline --workers 4
backend/.venv/Scripts/python.exe -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
```

Alternatively, with the dependencies installed in the active Python environment:

```powershell
python -m pip install -r backend/requirements.txt
python -m backend.pipeline --workers 4
python -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
```

Place `cells.csv`, `maintenance.csv` and `kpi_5min.csv` in the project root or `data/`. Each filename is located independently, preferring the root. Launching from another directory also works with `python -m` when the project is on `PYTHONPATH`; all default filesystem paths are relative to the package's project root, not the shell's current directory.

The pipeline accepts `--root PATH`, `--db PATH` and `--workers N` (1–64). It prints A1 as soon as all worker staging results arrive and saves `output/deduplication.json`, then prints A1–A5 and saves `output/answers.json` and `output/nightwatch.db`. A2/A4 are formatted strings in the answers file to preserve exactly two decimal places; API numeric values retain precision. A6/A7 remain JSON null pending the actual change request.

Set `NIGHTWATCH_DB` to an alternate database path before starting Uvicorn if needed. The service never starts processing implicitly. A missing or incomplete database produces HTTP 503. API documentation is available at `http://localhost:8000/docs`. Use the frontend's relative `/api` Vite proxy to `http://localhost:8000`; direct CORS requests from `localhost:5173` and `127.0.0.1:5173` are also allowed.

## Verified assessment answers

| Answer | Result |
| --- | --- |
| A1 — clean readings | **273058** |
| A2 — total decimal GB | **61751.27** |
| A3 — unplanned merged site incidents | **17** |
| A4 — normalized mean PRB percent | **42.05** |
| A5 — distinct sleeping cells | **MH2657-3,MH3032-1,MH4500-1,MH6628-2,MH6628-3** |
| A6/A7 | 61760.13 GB / 13 after the official late feed and three-slot incident rule |

There are 278,674 raw readings, 5,616 removed duplicates, 480 cells, 160 sites, 87 counter resets, 8 planned site incidents and 25 total site incidents. Exact aggregated traffic is **61,751,266,897,429 bytes**. Mean PRB before display rounding is approximately **42.05055775382%**. The feed is `[2026-12-07T00:00:00Z, 2026-12-09T00:00:00Z)`.

## Architecture and assessment rules

1. The parent opens `csv.DictReader` and reads the KPI file one row at a time. Sorted cell IDs are assigned deterministically by index modulo worker count. All arrivals for a given cell always reach the same worker. The parent holds at most one 512-record buffer per worker; each process queue holds at most four batches.
2. Spawned multiprocessing workers validate complete records and own separate temporary SQLite databases. Batches are committed with an UPSERT on `(cell_id, interval)` that replaces every source field only when the new `ingest_seq` is higher. Late and non-adjacent duplicates are handled without a watermark or whole-file memory buffer. Every final partial batch is flushed at EOF. Malformed records abort publication with a CSV line/error; nothing is silently skipped.
3. Each worker queries its clean readings in chronological order, one cell at a time (at most 576 rows). The first counter contributes zero; subsequent counters contribute their difference or the current value after a reset. Missing intervals use the previous available counter, without interpolation. Byte calculations use integers throughout.
4. Workers identify runs of at least two consecutive `avail_sec == 0` readings. Missing, partial availability and nonzero availability break a run. Single down readings do not participate in incident merging. The parent merges strictly overlapping, including transitive, same-site qualifying runs; adjacent ranges remain separate. All ranges are half-open. A site incident is planned only if one same-site approved window fully contains it, after converting IST to UTC. Adjacent maintenance windows are not combined.
5. Workers compare suitable Day 2 readings to matching Day 1 slots to identify sleeping runs. The parent aggregates incidents, vendor statistics and complete interval states into one fresh final database. Workers never contend for a shared SQLite writer.
6. The parent generates every cell/interval state and the 576-point timeline, writes all result documents, closes the final database and atomically replaces the published database. Failed processing leaves an existing published database intact. API requests use short-lived, read-only connections that can move between FastAPI thread-pool threads while remaining exclusive to one request.

Clean readings preserve `ingest_seq`, timestamps, cumulative counters, raw PRB, normalized PRB, availability, users, call attempts and dropped calls. Derived integer deltas, reset flags and adjacency flags are retained too. Future rule changes can query the retained clean source data or adjust the small rule modules and rerun the unchanged streaming input. No A6/A7 rule has been invented.

`late_readings` is a diagnostic count over **raw arrivals**, including duplicates: an arrival is late when its event timestamp is strictly earlier than the greatest event timestamp seen in any previous CSV row, across the whole network. Equal timestamps are not late. This yields **32,387** late arrivals; it is not a measured delivery delay, because the dataset has no explicit arrival clock.

## Data dictionary discrepancy

The supplied dictionary says ALPHA and CHARLIE send percentages and BRAVO sends ratios. The actual data supports **ALPHA percent, BRAVO percent, CHARLIE ratio**. BRAVO and CHARLIE's described formats are reversed. We report both contradictions rather than forcing the brief's assertion that exactly one dictionary line is wrong.

| Vendor | Raw range | Raw non-null rows | Raw rows > 1 | Clean non-null rows | Clean rows > 1 | Multiplier |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| ALPHA | 0–99.5 | 131815 | 131590 | 129143 | 128923 | 1 |
| BRAVO | 0–99.5 | 91551 | 91356 | 89726 | 89534 | 1 |
| CHARLIE | 0–0.995 | 53904 | 0 | 52810 | 0 | 100 |

Representative raw BRAVO values include 12.56, 2.5 and 10.34; CHARLIE examples include 0.1046, 0.1166 and 0.121. The full inspection includes additional examples and null/zero counts in `output/inspection.json`. Clean evidence is in `output/vendor_prb_evidence.json` and the database's `vendor_evidence` document. Normalization is vendor-based, never inferred per individual value: BRAVO `0.5` stays `0.5%`, while CHARLIE `0.5` becomes `50%`. Empty values are excluded from the mean; valid zeros are included. There are **1,379 clean null PRB readings**. The overall mean weights every clean non-null reading equally.

## Sleeping-cell method and evidence

Defaults require six consecutive five-minute slots (30 minutes), Day 2 traffic at most 2% of matching Day 1 traffic, Day 1 baseline at least 1,000,000 bytes per slot, and full 300-second availability on both days. Both days must have adjacent previous readings and no counter reset in the candidate slot. Missing slots, ambiguous multi-interval deltas, actual outages, partial availability and decommissioned periods break the run. This favors precision and may split or omit uncertain portions of a real anomaly.

Paired data inspection found 124,085 comparable intervals with meaningful Day 1 traffic, 1,341 zero-traffic Day 2 slots, and **no positive-traffic slots at or below 2% of baseline**. The smallest positive ratio was about 19.17%. The five IDs, nine runs and 236 qualifying slots are unchanged at 0%, 1%, 2% and 5% thresholds. Isolated zeros elsewhere fail the sustained-run rule. The 1 MB floor is conservative relative to the smallest qualifying paired baseline of 2,800,117 bytes. The analysis, comparisons and sensitivity results are saved in `output/sleeping_analysis.json`.

| Cell | Qualifying runs | Total qualifying minutes | Matching Day 1 GB | Day 2 GB | Availability |
| --- | ---: | ---: | ---: | ---: | ---: |
| MH2657-3 | 1 | 220 | 33.673158486 | 0 | 100% |
| MH3032-1 | 3 | 230 | 32.030492287 | 0 | 100% |
| MH4500-1 | 2 | 230 | 36.725587144 | 0 | 100% |
| MH6628-2 | 2 | 255 | 12.326026780 | 0 | 100% |
| MH6628-3 | 1 | 245 | 17.394521291 | 0 | 100% |

All timestamps and per-run evidence are returned by `/api/sleeping-cells` and retained in `output/verification.json`. Multiple runs count as one distinct cell for A5. Snapshot sleeping state applies only inside the reported qualifying runs.

Configure thresholds without changing code:

```powershell
python -m backend.pipeline --workers 4 --sleep-min-intervals 6 --sleep-max-ratio 0.02 --sleep-min-day1-bytes 1000000 --sleep-min-avail-sec 300
python -m backend.analyze_sleeping
```

## API contract

All nine endpoints are implemented with Pydantic response models in `schemas.py`:

- `GET /api/health`
- `GET /api/summary`
- `GET /api/cells`
- `GET /api/timeline`
- `GET /api/snapshot?interval=288`
- `GET /api/incidents`
- `GET /api/sleeping-cells`
- `GET /api/cells/{cell_id}/history`
- `GET /api/diagnostics`

Responses use snake_case, decimal GB and UTC ISO timestamps. Snapshot/history nulls represent absent measurements. Every snapshot includes all 480 cells and every cell history includes all 576 positions. State precedence is decommissioned, missing, down, sleeping, available; counts are mutually exclusive. Before its decommissioning timestamp a cell can still be available or missing regardless of its metadata's final status. Incident IDs derive from site and interval bounds and are stable across equivalent runs. Unknown cell IDs return 404; invalid interval queries return 422.

## Tests and independent verification

```powershell
python -m pytest tests -q
python -m backend.verify
python -m backend.verify_source
python -m backend.check_api --base http://127.0.0.1:8000
```

The latest automated run passed **82 tests, 0 failures** (67 original plus 15 change-request/API tests). Tests cover full duplicate replacement, out-of-order arrivals, zero/normal/reset/missing-interval traffic, PRB blanks/zero/vendor formats, invalid rows, worker failure under backpressure, cell and site incident boundaries, transitive overlap, adjacent incidents, full/partial maintenance containment, IST conversion, decommissioning, sleeping exclusions, multiple sleeping runs, threshold configuration, identical results with one/four workers, concurrent API requests and SQLite thread handoff. Small synthetic feeds also exercise root/data discovery, preservation of an existing publication on failure and retry after a transient Windows reader lock during atomic publication.

Independent real-data SQL uses `LAG` to recalculate every counter delta, a separate PRB expression to recompute the weighted mean, row-number grouping to identify consecutive down runs, and SQLite datetime conversion to verify maintenance classification. A separate disk-backed source audit streams original arrivals into a fresh table and uses SQL `GROUP BY/MAX` to independently check deduplication and every retained field of every winning source reading. All 576 snapshot status totals match timeline counts, every interval contains 480 states, normalized PRB is in range, traffic is nonnegative and timeline traffic sums to the network total. Live checks cover all nine routes, six snapshot intervals, all sleeping/decommissioned cell histories and expected HTTP errors. Reports are saved in `output/verification.json`, `output/source_verification.json` and `output/api_verification.json`.

Two dependency deprecation warnings occur in the installed Starlette test client (httpx compatibility and AnyIO's portal alias); tests and live HTTP requests pass. They are not suppressed. The dependency stack can be revised after the assessment if desired.

## Benchmarks

```powershell
python -m backend.benchmark
```

The benchmark runs serially with one and four actual spawned workers against the same original dataset. Each run gets fresh worker staging and final databases in an isolated temporary benchmark directory. It never overwrites the database used by the frontend. SHA-256 hashes confirm the inputs remain unchanged; assessment answers and network summaries must match across runs or the benchmark fails. Actual elapsed seconds and `278674 / elapsed_seconds` throughput are saved atomically in `output/benchmarks.json`, which `/api/diagnostics` reads.

Timing uses `time.perf_counter()` around the complete pipeline call, including metadata reading, process startup, CSV streaming, validation, deduplication, traffic/incidents/sleeping analysis, merging, full states/timeline generation, final SQLite publication, process/queue teardown and staging cleanup. External inspection, source hashing, verification and JSON artifact exports are excluded equally from both runs. OS disk caching and machine load can affect results; these are single-run measurements, not statistical performance claims.

| Workers | Elapsed seconds | Raw rows/second |
| ---: | ---: | ---: |
| 1 | 51.275051 | 5434.884870 |
| 4 | 22.701982 | 12275.316090 |

These are the latest complete measurements saved in `output/benchmarks.json`. Four workers were about 2.26 times faster in this run; both runs produced identical assessment answers and network summaries.

## Files and limitations

- `config.py`: feed grid, paths, vendor multipliers and configurable detection rules.
- `pipeline/reader.py`, `cleaning.py`, `worker.py`, `runner.py`: validated bounded ingestion and worker lifecycle.
- `pipeline/traffic.py`, `incidents.py`, `sleeping.py`, `aggregation.py`: independently testable assessment rules and publication.
- `database.py`, `schemas.py`, `main.py`: read-only database access and fixed FastAPI contract.
- `inspect_data.py`, `analyze_sleeping.py`, `verify.py`, `verify_source.py`, `check_api.py`, `benchmark.py`: reproducible evidence and verification commands.
- `requirements.txt` and `tests/`: tested dependencies and automated synthetic fixtures.
- `output/`: ignored database, answer files and evidence reports; source CSVs are never copied into tracked files.

The 48-hour grid is intentionally fixed by the assessment. PRB multipliers reflect the supplied dataset's verified vendor formats. Invalid KPI rows stop the run; there is no quarantine or fabricated replacement data. Decommissioned state takes precedence from the metadata timestamp. Conflicting duplicate records with identical maximum ingest sequence are resolved by first arrival; the feed's arrival sequence is expected to identify a reading uniquely. Core rules do not infer availability during missing intervals. Sleeping detection is a documented heuristic, not telecom ground truth, and deliberately omits ambiguous slots. Only one pipeline publisher should target a given final DB at once; workers write independently and publication is atomic. During a rebuild the API continues serving a previously completed database; before the first successful run it returns 503.

No receipt was supplied, so none was generated. Root README, frontend files and Git configuration are outside backend ownership and were not edited. No Git commits were made by this backend implementation. The official change request is complete: A6=61760.13 GB and A7=13. An official portal receipt remains unavailable; see OFFICIAL_CHANGE_REQUEST.md.

For an interview: “I stream each arrival to the worker responsible for that cell. Each worker uses SQLite to keep only the latest version of each reading, then calculates traffic and sustained faults in event-time order. The parent combines overlapping site incidents, checks maintenance, builds all interval states and publishes one complete results database. FastAPI reads that database, while tests and independent SQL validate the answers.”
