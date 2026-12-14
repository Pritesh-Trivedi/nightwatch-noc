# Final verification evidence

A1-A5 are unchanged. No core processing rule, threshold or API schema changed in Phase 2. Detailed results are in ignored `output/final_audit.json`. All intervals below are half-open and all timestamps UTC.

## Independent assessment verification

The source audit independently selected 273058 highest-sequence winners from 278674 raw rows, removing 5616 duplicates, with zero retained-field mismatches. A separate arrival scan found 32387 earlier-than-previous-maximum event timestamps, zero non-increasing ingest-sequence pairs and a maximum event-time backstep of 115 minutes. A backstep is not measured delivery latency. Source hashes still match the original benchmark hashes; datasets currently reside under data/.

SQL LAG independently reproduced 61751266897429 bytes and 87 counter resets. All 480 first readings contributed zero. There were 1989 deltas correctly spanning missing positions and zero stored delta or adjacency-flag mismatches. Independent SQL site grouping found 25 incidents, 8 planned and 17 unplanned, excluding 14 isolated down runs. There are no adjacent final site-incident pairs or partial-maintenance-overlap incidents in the actual data; synthetic tests cover these boundary rules.

The independent PRB mean is 42.05055775381978%, with 271679 non-null clean observations including 421 zeros and excluding 1379 nulls. There were zero vendor-multiplier errors. All 276480 grid states were checked: no missing reading was marked down; no partial availability was marked down; no decommissioning boundary was misrepresented.

## Sleeping evidence by run

Every run has complete comparison slots, adjacent prior readings on both days, zero reset intervals, positive matching Day 1 traffic and 100% availability. Thus missing-counter ambiguity, resets and actual outages do not explain the retained evidence.

| Cell | Start UTC | End UTC | Minutes | Day 1 GB | Day 2 GB | Availability | Missing / non-adjacent / reset slots |
| --- | --- | --- | ---: | ---: | ---: | ---: | --- |
| MH2657-3 | 2026-12-08T03:50:00Z | 2026-12-08T07:30:00Z | 220 | 33.673158486 | 0.000000000 | 100% | 0 / 0 / 0 |
| MH3032-1 | 2026-12-08T09:55:00Z | 2026-12-08T11:30:00Z | 95 | 11.660026102 | 0.000000000 | 100% | 0 / 0 / 0 |
| MH3032-1 | 2026-12-08T11:40:00Z | 2026-12-08T12:45:00Z | 65 | 10.056973605 | 0.000000000 | 100% | 0 / 0 / 0 |
| MH3032-1 | 2026-12-08T12:55:00Z | 2026-12-08T14:05:00Z | 70 | 10.313492580 | 0.000000000 | 100% | 0 / 0 / 0 |
| MH4500-1 | 2026-12-08T05:05:00Z | 2026-12-08T07:30:00Z | 145 | 23.287433260 | 0.000000000 | 100% | 0 / 0 / 0 |
| MH4500-1 | 2026-12-08T07:40:00Z | 2026-12-08T09:05:00Z | 85 | 13.438153884 | 0.000000000 | 100% | 0 / 0 / 0 |
| MH6628-2 | 2026-12-08T10:50:00Z | 2026-12-08T11:25:00Z | 35 | 1.553183810 | 0.000000000 | 100% | 0 / 0 / 0 |
| MH6628-2 | 2026-12-08T11:30:00Z | 2026-12-08T15:10:00Z | 220 | 10.772842970 | 0.000000000 | 100% | 0 / 0 / 0 |
| MH6628-3 | 2026-12-08T11:05:00Z | 2026-12-08T15:10:00Z | 245 | 17.394521291 | 0.000000000 | 100% | 0 / 0 / 0 |

## Distinct-cell totals

| Cell | Runs | Minutes | Day 1 GB | Day 2 GB |
| --- | ---: | ---: | ---: | ---: |
| MH2657-3 | 1 | 220 | 33.673158486 | 0.000000000 |
| MH3032-1 | 3 | 230 | 32.030492287 | 0.000000000 |
| MH4500-1 | 2 | 230 | 36.725587144 | 0.000000000 |
| MH6628-2 | 2 | 255 | 12.326026780 | 0.000000000 |
| MH6628-3 | 1 | 245 | 17.394521291 | 0.000000000 |

## Sensitivity without changing production thresholds

| Day 2 / Day 1 ceiling | Minimum minutes | Baseline MB/slot | Cells | Runs |
| ---: | ---: | ---: | ---: | ---: |
| 0% | 30 | 1 | 5 | 9 |
| 1% | 30 | 1 | 5 | 9 |
| 2% | 30 | 1 | 5 | 9 |
| 5% | 30 | 1 | 5 | 9 |
| 2% | 20 | 1 | 12 | 16 |
| 2% | 60 | 1 | 5 | 8 |
| 2% | 30 | 0.5 | 5 | 9 |
| 2% | 30 | 5 | 5 | 9 |

The same five IDs survive every ratio variant, both baseline-floor variants and the stricter 60-minute duration. The shorter 20-minute gate expands the list to 12 cells and is intentionally not adopted. Production remains six consecutive slots, 2%, 1 MB and 300-second availability.

## Strongest rejected candidates

| Cell | Longest eligible minutes | Representative UTC range | Day 1 GB | Day 2 GB | Availability |
| --- | ---: | --- | ---: | ---: | ---: |
| MH4932-1 | 25 | [2026-12-08T22:10:00Z, 2026-12-08T22:35:00Z) | 0.018008013 | 0.000000000 | 100% |
| MH3122-3 | 25 | [2026-12-08T19:25:00Z, 2026-12-08T19:50:00Z) | 0.020448078 | 0.000000000 | 100% |
| MH8126-2 | 25 | [2026-12-08T00:05:00Z, 2026-12-08T00:30:00Z) | 0.018909890 | 0.000000000 | 100% |
| MH4347-3 | 20 | [2026-12-08T23:35:00Z, 2026-12-08T23:55:00Z) | 0.013827031 | 0.000000000 | 100% |
| MH6691-3 | 20 | [2026-12-08T20:00:00Z, 2026-12-08T20:20:00Z) | 0.017887513 | 0.000000000 | 100% |

MH4932-1, MH3122-3 and MH8126-2 have only five consecutive comparable low-traffic slots. No missing/reset/availability defect explains these representative runs; the unchanged six-slot duration gate excludes them. Their connected-user count is zero and PRB is approximately 1-3% in the inspected silent slots. Nearby Day 1 slots also contain zeros and small positive deltas; Day 2 traffic resumes after each listed run. These facts support a quiet-demand interpretation, but do not prove health. Short genuine sleeping episodes cannot be conclusively excluded without ground truth. No extra IDs are added to A5.

The longest apparent rejected runs are MH3236-2 and MH3236-3 (65 minutes), MH3236-1 (60 minutes), and MH5098-2/MH5098-3 (60 minutes). They have 0% availability in every slot of those runs and are outages, not available sleeping cells.

## API responsiveness and contract

All nine endpoints passed. Every one of 480 cell histories was checked sequentially for all 576 positions. Snapshot counts match timeline states; inspected missing/decommissioned measurements are null. Five distinct sleeping IDs are represented by nine evidence runs. Invalid interval requests returned 422 and unknown cells returned 404. API schemas are unchanged and the server was not restarted.

| Snapshot interval | Response milliseconds |
| ---: | ---: |
| 0 | 21.27 |
| 100 | 34.51 |
| 242 | 19.80 |
| 288 | 50.00 |
| 345 | 45.40 |
| 400 | 50.22 |
| 500 | 39.53 |
| 575 | 36.75 |

Mean 37.19 ms, range 19.80-50.22 ms, including response-body read and JSON decoding. Six further requests across three readers all passed without locking/errors; response times ranged from 29.62 to 83.56 ms. This is a modest local probe, not a throughput guarantee.

## Interpretation and handoff

The original handout is not available in the repository. The supplied implementation brief explicitly forbids merely adjacent incident merging and permits disk-backed staging. No continuous two-hour watermark obligation is established by that material. These statements cannot establish the unavailable original handout wording. The dictionary conflicts with both BRAVO and CHARLIE formats, as detailed in SUBMISSION_NOTES.md.

No original CSVs, databases, generated outputs, caches or known credentials were tracked. Known credential-pattern scanning found no matches. No runtime Python file uses developer-specific absolute paths. A relocated source-only copy passed 67 tests using already installed dependencies; a pristine dependency installation was not repeated. Most source and test files still require the owner to commit them, so a fresh clone of the currently committed tree is incomplete.

The ignored output/baseline/ snapshot protects the original DB, answers, evidence and benchmarks. A6/A7 and the real receipt are pending. See CHANGE_REQUEST_GUIDE.md for isolated recalculation and publication. Root README, frontend, datasets and Git configuration were not modified, and no commits were made.
