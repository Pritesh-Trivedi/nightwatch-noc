# NightWatch submission draft

**Current change-request update:** A6 = **61760.13 GB**, A7 = **13**; **82 tests pass**. See [OFFICIAL_CHANGE_REQUEST.md](OFFICIAL_CHANGE_REQUEST.md) for the exact request, incremental method and evidence. The baseline sections below preserve the pre-change checkpoint; their references to a pending change request are historical. The official receipt is still unavailable. All nine API contracts remain baseline by default and accept additive `?dataset=revised` selection.

This is a draft for the project owner to consolidate into the final root README. The original assessment handout and receipt are not present in the repository. No receipt is invented here. The change request remains pending.

## Project overview

NightWatch helps a network operations engineer inspect a 48-hour mobile-network feed, quantify traffic, distinguish planned maintenance incidents from unplanned incidents, and investigate available cells that stop carrying traffic. The backend transforms noisy arrival-order CSVs into verified assessment answers and consistent interval data for the React console.

## Architecture

CSV streaming → deterministic cell-based worker partitioning → worker-specific SQLite staging → highest-sequence deduplication → chronological cell processing → site/network aggregation → atomically published SQLite database → read-only FastAPI endpoints.

The parent streams `csv.DictReader` records in batches of at most 512 rows per worker. Each queue holds at most four batches. A cell always reaches one worker, so counter history and duplicate resolution stay together. Real spawn-based multiprocessing works on Windows, including the one-worker configuration. Each worker owns a separate SQLite writer, avoiding shared write contention. At EOF, all partial batches are flushed; workers sort and process no more than one cell's 576 records in memory. The parent combines results into a complete publication. Failed parsing/validation raises an error instead of silently dropping records.

SQLite staging provides event-time ordering and correct late duplicate replacement without holding the complete feed in RAM. This implementation streams ingestion and computes final results at EOF; it does not emit continuous watermark-finalized results. Equivalent one/four-worker runs produce identical answers and summaries.

## Fresh clone setup on Windows

The project owner must first commit the source and dependency files. At this verification checkpoint most backend source files and tests were still untracked, so the current committed tree alone is not a runnable backend. Do not treat that as a completed submission until the owner coordinates the source commit.

Open PowerShell in the cloned project root. Use Python 3.10 and place the evaluator's supplied `cells.csv`, `kpi_5min.csv` and `maintenance.csv` in the root or `data/`. Names are located independently; root files take precedence. Original personalized CSVs, databases, results, caches, virtual environments and secrets are intentionally excluded from GitHub.

```powershell
python -m venv backend/.venv
backend/.venv/Scripts/python.exe -m pip install -r backend/requirements.txt
backend/.venv/Scripts/python.exe -m backend.pipeline --workers 4
backend/.venv/Scripts/python.exe -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
```

In a second terminal, from the same root:

```powershell
backend/.venv/Scripts/python.exe -m pytest tests -q
backend/.venv/Scripts/python.exe -m backend.verify
backend/.venv/Scripts/python.exe -m backend.verify_source
backend/.venv/Scripts/python.exe -m backend.check_api --base http://127.0.0.1:8000
backend/.venv/Scripts/python.exe -m backend.benchmark
```

The API serves `http://localhost:8000`; OpenAPI documentation is at `/docs`. The frontend uses relative `/api` requests via its Vite proxy. No frontend setup is prescribed here because the frontend agent owns that implementation. Use the project's final frontend instructions when consolidated. All executable paths above are relative; code derives default input/output paths from the package location. A relocated source-only copy passed all 67 tests using the installed dependencies; a pristine virtual-environment installation was not repeated during this phase.

## Assessment rules R1–R7

| Rule | Implementation |
| --- | --- |
| R1 | SQLite key `(cell_id, interval)` represents the canonical cell/timestamp; greater `ingest_seq` replaces the complete reading. Non-adjacent duplicates are supported. |
| R2 | Arrival order is preserved during routing, then each cell's deduplicated events are processed chronologically. All late arrivals in the file are considered before finalization. |
| R3 | First reading adds zero; increasing counters add their difference; a decrease adds the current counter. Use the previous available reading across gaps. Sum integer bytes before decimal-GB conversion and final answer rounding. |
| R4 | Only `avail_sec == 0` is down. Missing and partially available measurements are not outages. |
| R5 | Require at least two consecutive five-minute down positions. Missing/available positions break runs. Merge strictly overlapping qualifying runs at the same site, including transitive overlaps; adjacent ranges remain separate. Isolated down positions cannot extend incidents. Ranges are half-open. |
| R6 | Convert approved maintenance from IST to UTC and require full containment in one same-site window. Partial overlap is unplanned; planned incidents retain the ticket. |
| R7 | Normalize by verified vendor format, retain valid zero PRB values, omit nulls and average over every clean non-null reading. |

Expected silence becomes decommissioned from the metadata timestamp. Every snapshot explicitly contains all cells, and all histories contain 576 interval positions; missing numeric data is null. Sleeping is a state only during qualifying anomaly runs. One distinct sleeping cell may have several runs.

## Baseline assessment answers

| Answer | Result |
| --- | --- |
| A1 | 273058 clean readings |
| A2 | 61751.27 GB |
| A3 | 17 unplanned merged site incidents |
| A4 | 42.05% mean PRB |
| A5 | MH2657-3,MH3032-1,MH4500-1,MH6628-2,MH6628-3 |

Source totals are 278674 raw rows and 5616 duplicates removed. Exact traffic is 61751266897429 bytes, with 87 resets. There are 25 merged incidents: 8 planned and 17 unplanned. A1–A5 remain unchanged after final independent verification. Answers and the result database are generated locally in ignored `output/`.

## Data dictionary discrepancy

The data supports ALPHA percentages, BRAVO percentages and CHARLIE ratios. The implementation brief's dictionary says BRAVO ratios and CHARLIE percentages, so those vendor descriptions conflict with the observed data even though the assessment says one line is wrong.

| Vendor | Observed raw min–max | Raw non-null values | Raw values >1 | Multiplier |
| --- | --- | ---: | ---: | ---: |
| ALPHA | 0–99.5 | 131815 | 131590 | 1 |
| BRAVO | 0–99.5 | 91551 | 91356 | 1 |
| CHARLIE | 0–0.995 | 53904 | 0 | 100 |

Representative BRAVO values are 12.56 and 10.34; CHARLIE values include 0.1046 and 0.121. Do not infer format from an individual value below one. The clean mean includes 271679 non-null readings, including 421 zeros, and excludes 1379 nulls. Final SQL recomputed approximately 42.05055775382%, with zero vendor-multiplier mismatches.

## Sleeping-cell methodology and confidence

Compare each Day 2 interval to the same time-of-day interval on Day 1. Require six consecutive comparable intervals (30 minutes), Day 1 traffic at least 1 MB per interval, Day 2 traffic at most 2% of baseline, and full availability on both days. Exclude missing/ambiguous deltas, resets, outages and decommissioned periods. These thresholds were not changed in Phase 2.

Five distinct cells have nine qualifying runs totaling 236 intervals. Every qualifying slot has zero Day 2 traffic and 100% availability, while matching Day 1 totals per cell range from 12.33 to 36.73 GB. Independent checks found no missing comparison slots, non-adjacent deltas or resets in any reported run. All five cells persist at 0%, 1%, 2% and 5% traffic ratios, baseline floors of 0.5 and 5 MB, and a stricter 60-minute minimum duration (some individual runs differ).

The strongest rejected cells MH4932-1, MH3122-3 and MH8126-2 have maximum comparable runs of only 25 minutes and much smaller matching Day 1 totals of 0.0180, 0.0204 and 0.0189 GB. Their zero connected users and low PRB support a quiet-demand interpretation, but do not prove ground truth. Lowering the duration gate to 20 minutes expands the list to 12 cells. Longer apparent zero runs at MH3236/MH5098 have zero availability and are outages. Preserve the conservative five-cell A5; shorter anomalies cannot be conclusively ruled out without assessment ground truth.

See `VERIFICATION_NOTES.md` for every run timestamp, traffic/availability evidence and rejected-candidate analysis. This is an explainable rule-based heuristic, not machine learning.

## Performance

| Workers | End-to-end seconds | Raw rows/second |
| ---: | ---: | ---: |
| 1 | 51.275051 | 5434.884870 |
| 4 | 22.701982 | 12275.316090 |

Four workers achieved approximately 2.26× throughput on this local machine. These are single-run observations, not universal guarantees. The benchmark times the whole pipeline with `perf_counter`, including startup, streaming, disk-backed processing, complete aggregation, SQLite publication and cleanup. Each run uses fresh temporary state, identical source files and equivalent work. Source hashes and matching answers/summaries are checked. Benchmark output is isolated from the frontend's published database. Inspection, hashing, independent verification and JSON export artifacts are excluded equally.

The final local API probe measured eight snapshots at 19.80–50.22 ms, mean 37.19 ms, including JSON decoding. Six additional snapshot requests across three readers completed without locks or HTTP errors. This was a modest local check, not a sustained load test. All 480 cell histories were checked sequentially for 576 positions.

## Testing and independent verification

The 67 automated tests cover duplicate replacement, out-of-order input, exact traffic arithmetic, resets/gaps, PRB formats/nulls/zero, down-run boundaries, transitive/adjacent merging, maintenance containment and IST conversion, decommissioning, sleeping exclusions, worker-count determinism, worker failures, atomic-publication retries and API concurrency/errors. Two test-client dependency deprecation warnings remain.

Final verification did more than rerun tests: a fresh disk-backed source audit independently selected every highest-sequence winner with SQL `GROUP BY/MAX` and found zero retained-field mismatches. SQL `LAG` recalculated every traffic delta; 480 first readings contributed zero and 1989 deltas correctly spanned missing positions. A separate SQL running-maximum grouping reproduced all site incidents. Fourteen isolated down runs were excluded. SQL verified PRB weighting and all 276480 state positions, including missing/decommissioned behavior. Live checks verified all nine endpoints and status-count consistency.

Reproduce the final audit with `python -m backend.final_audit` while the API is running. It preserves the original local baseline if absent, audits the existing DB, performs sequential history validation and a small snapshot concurrency probe, and writes `output/final_audit.json`.

## Known limitations and interpretation

- The original assessment handout is unavailable in the repository. The supplied implementation brief explicitly forbids adjacent incident merging and explicitly permits disk-backed staging. No continuous two-hour watermark requirement is established by the available material. “Up to two hours late” describes the feed; there is no explicit arrival timestamp for measuring delivery delay. The diagnostic late count means event time is earlier than the previous global maximum event time.
- There are no merely adjacent merged site-incident pairs in the current result, so that interpretation does not change this dataset's A3. Partial maintenance overlap is covered synthetically; the current 25 incidents have no partial-overlap case.
- Sleeping detection prioritizes precision and omits ambiguous/short runs; planted ground truth is unavailable.
- The 48-hour grid and verified vendor multipliers are assessment-specific. Conflicting maximum-sequence ties use first arrival; all source arrival sequences in this dataset are unique.
- Readiness refers to the last fully published DB. A candidate rebuild does not replace it until complete. Only one publisher should target the same live DB.
- Benchmark results depend on disk cache and machine load. API benchmark diagnostics do not automatically validate rule-version provenance; distinguish updated-rule measurements explicitly.
- No original CSVs, generated databases, personalized output files, caches or credentials were tracked at inspection. Known credential-pattern scans found no matches. This is a focused local review, not an exhaustive security guarantee. Runtime Python files contain no developer-specific absolute execution paths.
- Most backend source/tests still require the owner's coordinated Git commit. No commits or Git configuration changes were made in this phase. Root README and frontend files remain outside backend ownership.

## Change request — pending

No A6/A7 calculation has been guessed or implemented. `output/baseline/` protects the original database, results, benchmarks and hashes locally. `CHANGE_REQUEST_GUIDE.md` maps rule categories to modules and gives isolated recalculation, verification, publication, rollback and benchmark-provenance instructions. Record the actual supplied request, implementation evidence, A6/A7 and receipt only after they are received.
