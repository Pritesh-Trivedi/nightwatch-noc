# Official change request: verified results

**A6 = 61760.13 GB. A7 = 13 unplanned site incidents.**

## Exact supplied assessment wording

> 1. Late rows. A collector was offline and has now sent what it held. Download kpi_late.csv. These rows are more than 2 hours late. Some fill gaps, some replace readings you have (R1 still applies).
>
> 2. New rule. An incident now needs 3 down intervals in a row, not 2.
>
> Apply both, then fill A6 and A7 and generate a new receipt. Try not to re-read the whole feed.

The primary implementation is genuinely incremental. The separate full-reference verifier rereads the original feed only to check the incremental result. There is no lateness discard cutoff.

## Baseline and revised metrics

| Metric | Baseline | Revised |
| --- | ---: | ---: |
| Raw readings | 278674 | 278774 |
| Clean readings | 273058 | 273133 |
| Duplicates | 5616 | 5641 |
| Exact traffic bytes | 61751266897429 | 61760128896174 |
| Decimal traffic GB | 61751.266897429 | 61760.128896174 |
| Rounded traffic GB | A2 = 61751.27 | A6 = 61760.13 |
| Required consecutive down slots | 2 | 3 |
| Planned site incidents | 8 | 8 |
| Unplanned site incidents | A3 = 17 | A7 = 13 |
| Total merged site incidents | 25 | 21 |
| Mean PRB percent | 42.05055775382004 | 42.05206181280292 |
| Counter resets | 87 | 87 |
| Distinct sleeping cells / runs | 5 / 9 | 5 / 9 |

Original A1-A5 remain **273058; 61751.27; 17; 42.05; MH2657-3,MH3032-1,MH4500-1,MH6628-2,MH6628-3**. The combined `output/change-request/answers.json` preserves them and adds A6/A7. `revised_metrics.json` and `revised_answers.json` contain separately labeled revised metrics; they do not replace original submission answers.

## Incremental methodology

The baseline retains all winning source fields: sequence, timestamp, cumulative counter, PRB, users, calls, availability and metadata. The command verifies saved artifact hashes, opens that DB read-only and uses SQLite backup into separate temporary state. It never ingests the original KPI CSV.

Local preflight confirmed nine expected columns, **100 rows, 100 unique cell/timestamp pairs and 31 affected cells**. The late file is streamed once for preflight and once for application. The existing complete-reading UPSERT inserts absent keys, replaces only higher sequences and ignores losers. Actual counts are **75 inserted, 25 replaced, 0 ignored**. Tests cover losing sequences and duplicate late arrivals as well.

For all 31 cells whose winning readings changed, the existing R3 function recomputes complete chronological histories. Six existing readings with unchanged counters/sequences nevertheless have changed deltas, demonstrating why simply adding late-row traffic is incorrect. The exact network change is **8861998745 bytes**. Traffic for unaffected cells is retained.

All **480** cell histories are scanned for the new three-slot incident rule, including unaffected cells. Existing strict-overlap/transitive merging and full-maintenance-containment classification remain unchanged. Sleeping evidence, summaries, PRB averages, missing states, all snapshots and timeline are rebuilt consistently. This is incremental ingestion/traffic recomputation with the required global incident-rule pass, not an O(100)-only computation.

The original pipeline defaults remain two down slots so the baseline is reproducible. The incremental entry point explicitly uses `Rules(min_down_intervals=3)`. It starts from the protected baseline on every run, rather than repeatedly updating a previous revised output. Baseline directory destinations are rejected.

## Commands and outputs

Run from the project root with backend dependencies installed:

```powershell
python -m backend.apply_change_request --late-file data/kpi_late.csv
python -m backend.verify_change_request
python -m pytest tests -q
```

Defaults are `--baseline output/baseline/nightwatch.db` and `--output output/change-request`. Both can be overridden for isolated fixtures. Output includes the revised `nightwatch.db`, combined `answers.json`, revised metrics/answers, `incremental_evidence.json`, `comparison.json` and `execution.json`. Input hashes, baseline hashes, update counts and per-cell traffic evidence are retained. Exports are local and ignored.

The CLI installs a Python audit guard that fails if anything attempts to open a file named `kpi_5min.csv`. Two successful actual runs completed with this guard active. Tests also spy on file opens. Metadata comes from the saved DB, not from reingesting source CSVs.

## Actual processing measurements

| Incremental run | Complete elapsed seconds | Rows | Insert / replace / ignore | Traffic cells | Incident histories |
| --- | ---: | ---: | --- | ---: | ---: |
| Initial successful execution | 12.449490 | 100 | 75 / 25 / 0 | 31 | 480 |
| Independent repeat | 17.272607 | 100 | 75 / 25 / 0 | 31 | 480 |

The repeat used `--output output/change-request-repeat`, and produced identical answers, summaries and clean/state results. `reproducibility.json` records the comparisons. These times include preflight, integrity hashes, backup, update/recomputation, aggregation, publication, exports and temporary cleanup. `elapsed_seconds_to_publication` is separately named and has a narrower scope.

This command is single-process and differs in scope from full-feed benchmarks. Baseline one/four-worker rates remain 5434.88 / 12275.32 rows per second. No incremental parallel speedup is claimed. Revised API diagnostics return an empty benchmark array rather than mislabeling baseline measurements as revised-rule performance.

## Verification and tests

**82 tests passed, 0 failed**, including all 67 original tests. New tests cover insertion, high/low sequence handling, duplicate late rows, successor deltas, introduced/removed resets, two/three-slot thresholds, extending/breaking runs, global application to unaffected cells, merging and maintenance, baseline immutability, repeated outputs, protected destinations and versioned APIs. Two existing test-client dependency deprecation warnings remain.

Independent SQL ranks baseline-plus-late candidates by sequence and compares every winning field: **zero mismatches**. SQL `LAG` reproduces all revised traffic. A separate SQL running-maximum union and SQLite IST conversion confirm **21 merged, 8 planned, 13 unplanned**. All 576 interval states/timeline totals are checked.

An optional full-reference verification is explicitly separate:

```powershell
python -m backend.verify_change_request --full-reference
```

This verifier streams a combined original-plus-late feed into temporary ignored state and runs the full four-worker pipeline with the three-slot rule. It matched all clean fields, traffic/reset/adjacency flags, every cell state, summaries, timeline, incidents, sleeping evidence, diagnostics and rules. It took **37.359850 seconds**, including reference preparation and comparison. That duration is not an equivalent benchmark or speedup denominator. The original feed is reread only for this optional verification. Reference temporary files are cleaned automatically.

## Live frontend integration

All nine existing API response shapes remain unchanged; baseline is still the default. After reporting verified readiness, the API was restarted once to load additive access. Frontend files were not edited, and the existing Vite `/api` proxy works as-is.

```text
GET /api/summary
GET /api/summary?dataset=revised
GET /api/timeline?dataset=revised
GET /api/snapshot?dataset=revised&interval=288
GET /api/incidents?dataset=revised
GET /api/cells/MH2657-3/history?dataset=revised
GET /api/diagnostics?dataset=revised
GET /api/change-request
```

`dataset=baseline|revised` works on all nine endpoints. Unknown values return 422; unavailable databases return 503. The comparison endpoint returns `baseline`, `revised`, `assessment_answers`, `incremental` and `execution`. Live checks passed both versions, including 480-cell snapshots and 576-position timelines/histories. `NIGHTWATCH_REVISED_DB` can override the revised path at startup; the comparison endpoint expects JSON exports in that DB's directory.

## Preservation and remaining limitations

All saved baseline artifact hashes remain valid. The original live DB and baseline benchmarks were not replaced. The late CSV is ignored under `data/` and at repository root. No source datasets, generated DBs or personalized exports are committed. No frontend/root README edits or independent Git commits were made.

The revised incident/sleeping/state aggregation is global because the rule changes globally. The finite feed grid and existing vendor multipliers remain assessment-specific. The original working baseline's detailed results remain available separately. Only one incremental publisher should target the same output directory at a time.

**Official receipt:** the assessment portal must generate it after verified A6/A7 are entered. No portal session, URL or receipt-generation procedure was supplied, so no official receipt was generated and none is fabricated. Local JSON/hash reports are verification evidence, not an assessment receipt.
