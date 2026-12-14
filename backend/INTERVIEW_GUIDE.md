# NightWatch technical interview guide

**Official change-request example:** the saved clean DB accepted 100 late rows without rereading the original feed: 75 inserts and 25 replacements. Recomputing full histories for 31 changed cells correctly updated successor deltas. A global three-slot incident pass scanned all 480 cells. A6 is **61760.13 GB**, A7 is **13**, with **82 tests passing** and an independently matching full reference calculation. Baseline remains the API default; `?dataset=revised` selects updated results. See [OFFICIAL_CHANGE_REQUEST.md](OFFICIAL_CHANGE_REQUEST.md). References below to the upcoming request describe the original implementation checkpoint.

## 1. Explain the backend from input to API

“The parent streams CSV arrivals and sends each cell to its assigned worker. Each worker validates readings and keeps the highest-sequence version in its own SQLite database. At EOF it reads clean records chronologically, calculates traffic, and detects down and sleeping runs. The parent merges site incidents, checks maintenance and builds a complete cell-by-interval state grid. It publishes one finished SQLite database. FastAPI reads that database for the frontend.”

The pipeline is a separate command, not an API background job. The console gets prepared results; it does not stream newly finalized results during ingestion.

## 2. Why multiprocessing?

The assessment requires more than one worker. Spawned processes also let independent cell histories be handled concurrently. The measured four-worker run was approximately 2.26 times faster than one worker. Startup, queue serialization and disk I/O still cost time, so four workers are not guaranteed to be four times faster. One-worker mode still creates a real child process and does equivalent work.

## 3. Why partition by cell?

Duplicate keys, counter deltas and consecutive outage runs depend on one cell's history. Keeping a cell on one worker avoids cross-worker synchronization. Sorted cell IDs assigned by index modulo worker count give deterministic routing, without Python's randomized string hash. The exact assignment can change with worker count, but the final answers do not.

## 4. How does deduplication work?

SQLite uses a primary key on cell ID and interval. The interval is a canonical position for the validated UTC timestamp. An UPSERT replaces every source field only when the arriving `ingest_seq` is higher. It works even when duplicates are far apart. A source audit independently checked the maximum sequence and every winning field. All arrival sequences are unique in the supplied dataset; ambiguous tied maximum sequences would otherwise keep the first arrival.

## 5. What about out-of-order readings?

We do not calculate a delta just because a reading arrives. We first stage and deduplicate all arrivals, then query each cell ordered by interval. This ensures a late earlier timestamp reaches the correct chronological position. The implementation uses disk-backed final sorting at EOF, not a continuously advancing two-hour watermark. The available brief permits this approach; the original assessment handout is not in the repository.

## 6. How do cumulative counters become traffic?

For counters 100, 160 and 20, traffic is 0, 60 and 20 bytes. The first record has no previous baseline, so it contributes zero. A decrease means reset, so the new counter value contributes traffic. If an interval is missing, compare against the previous available reading and assign that whole difference to the current reading; do not interpolate. Keep integer bytes until aggregate conversion, with 1 GB = 1,000,000,000 bytes.

## 7. How are incidents detected and merged?

Only exactly zero availability is down. A cell needs at least two consecutive five-minute down positions. Missing or nonzero-availability positions break a run. The interval after the last down slot is the exclusive end. Then sort qualifying cell incidents by site and start, merging strict overlaps using the current maximum end. This handles transitive overlaps. Adjacent incidents stay separate, and isolated single down readings never extend them.

## 8. How does maintenance classification work?

Maintenance is supplied in IST. Subtract 5 hours 30 minutes to compare in UTC, including date changes. The entire merged site incident must lie within one approved same-site window. Partial overlap is unplanned. Return the matching ticket for a planned incident. Approval alone does not create an incident; the down readings must establish one first.

## 9. How did you identify the dictionary error?

I grouped actual PRB observations by metadata vendor before normalization. BRAVO has raw values up to 99.5, and 91356 raw non-null observations exceed one; it cannot consistently be a 0–1 ratio. CHARLIE ranges from 0 to 0.995 with none above one, and values such as 0.1046 match a ratio format. The supported mapping is ALPHA ×1, BRAVO ×1, CHARLIE ×100. The supplied dictionary describes BRAVO/CHARLIE the other way around. I do not scale individual values merely because they are below one.

## 10. How are sleeping cells detected?

Compare Day 2 traffic with matching Day 1 time-of-day traffic. Require six consecutive intervals with Day 2 at most 2% of baseline, baseline at least 1 MB per interval, and full availability on both days. Exclude missing comparisons, non-adjacent counter deltas, resets and decommissioned periods. Five distinct cells survive the conservative rule; they have nine runs. Report actual evidence, not a guessed ML probability. The same IDs survive several ratio, baseline and stricter duration settings. Shorter candidate runs remain uncertain and are excluded because wrong guesses cost marks.

## 11. Why SQLite?

It is built into Python, runs without a database server and supports indexed keys, conditional UPSERTs and ordered queries. Staging bounds memory and preserves exact integer counters. Separate worker DBs avoid shared-write locking; a single parent builds the final DB. The completed DB is compact enough for the assessment and makes API reads simple. We do not claim it is a distributed production telemetry platform.

## 12. How does the frontend talk to the API?

React calls relative `/api` URLs through Vite's proxy to port 8000. FastAPI returns the fixed snake_case response models. Snapshot requests select one of 576 positions and return every cell. A cell history returns every position, including nulls for missing readings. There are explicit available, down, missing, sleeping and decommissioned states. Invalid intervals return 422 and unknown cells return 404. Health returns 503 before a complete database is available.

Each request owns a read-only SQLite connection. FastAPI may move synchronous work between pool threads, so the connection permits thread handoff while remaining exclusive to its request. A test covers that behavior. The parent atomically replaces the finished DB; Windows transient reader locks are retried.

## 13. How were benchmarks measured?

The benchmark calls the entire pipeline serially with one and four workers, using fresh temporary databases and the same source files. `perf_counter()` surrounds the complete call, including startup, processing, publication and cleanup. Rows per second is raw input rows divided by elapsed seconds. External inspection, source hashing, independent checks and JSON exports are excluded equally. The local results were 51.275 seconds/5434.88 rows per second and 22.702 seconds/12275.32 rows per second. Answers and summaries matched exactly. OS cache and machine load can change these timings.

## 14. How do you avoid loading the CSV into RAM?

`csv.DictReader` yields one row at a time. Each worker has at most a 512-row parent buffer and four queued batches. SQLite holds the full staged history on disk. During cell analysis, a worker materializes at most 576 clean rows for one cell. Metadata, final summaries and incident evidence are small relative to the feed. Some offline audit tools materialize comparison results for analysis; they are separate from the mandatory bounded ingestion pipeline. We never use pandas to load the full KPI file.

## 15. How would you implement a new business rule?

First read the exact change and protect the original A1–A5. Change the relevant business-rule module, add a small fixture demonstrating the old/new result, regenerate into an alternate output directory and independently verify it. Only then coordinate publication to the live API. Traffic rules are in `pipeline/traffic.py`; down runs, merging and maintenance are in `pipeline/incidents.py`; thresholds are in `config.py`. Preserve clean counters so rules can be revisited. There is no generic clean-DB replay command yet; the supported regeneration command rereads the CSV. A deduplication-rule change needs original arrivals, because replaced duplicate versions are not in the clean final DB.

## Likely follow-up questions

| Question | Concise answer |
| --- | --- |
| Why not average the three vendor means? | Vendors have different reading counts; average all normalized non-null clean readings instead. |
| Does PRB zero mean missing? | No. Zero is valid and included; only empty values become null. |
| Is a missing record an outage? | No. The rules require an actual reading with zero availability. |
| Does 200 seconds available count as down? | No; only exactly zero is down. |
| Is a single down reading an incident? | No; at least two consecutive positions are required. |
| What does `[start,end)` mean? | Start is included, end is excluded. The final down slot covers five minutes up to end. |
| Can two maintenance windows jointly make an incident planned? | Not under the current rule; one window must contain it completely. |
| Why not count every zero-traffic cell as sleeping? | Quiet demand, missing data and outages can also produce zero traffic; availability, baseline and sustained-run checks add evidence. |
| Can the heuristic miss genuine anomalies? | Yes. It deliberately rejects short or ambiguous periods to favor precision. |
| How many sleeping cells versus runs? | Five distinct IDs, nine evidence runs. Summary counts distinct cells; the evidence endpoint returns runs. |
| What happens to a decommissioned cell? | From its metadata timestamp onward, expected silence is decommissioned, not missing or down. |
| What happens if a worker fails? | Supervision raises an error, terminates remaining workers and leaves an existing completed publication intact. |
| How is lateness counted? | A raw arrival is late if its event timestamp is earlier than the prior global maximum event timestamp. It is not delivery latency. |
| How do you know the answers are right? | Synthetic tests, independent source winner selection, independent SQL deltas/PRB/site merging, state-grid checks and live API checks agree. |
| What prevents partial results reaching the frontend? | The parent builds a separate DB and atomically publishes it only when complete. |
| Will the API restart for a rule update? | Normally no; publishing a validated replacement DB refreshes subsequent per-request reads. |
| Are the current benchmarks valid after any rule change? | Not automatically. Keep baseline provenance and rerun equivalent updated-rule measurements. |
| Why no Kafka or Redis? | The assessment is a finite CSV feed, so they would add setup and failure modes without a requirement. |
| What is still pending? | The actual change request/A6/A7, the real receipt and the owner's source commit/submission consolidation. |

See `VERIFICATION_NOTES.md` for detailed evidence and `CHANGE_REQUEST_GUIDE.md` for safe recalculation commands. Do not claim the original handout, receipt, ground truth labels or continuous watermark processing were available when they were not.
