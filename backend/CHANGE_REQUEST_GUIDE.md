# Change request guide

**Official request now implemented:** A6 = **61760.13 GB**, A7 = **13**. Run `python -m backend.apply_change_request --late-file data/kpi_late.csv`, then `python -m backend.verify_change_request`. The verified command updates a baseline copy, recalculates 31 traffic histories and applies the three-slot incident rule to all 480 cells. See [OFFICIAL_CHANGE_REQUEST.md](OFFICIAL_CHANGE_REQUEST.md) for authoritative current instructions. The following planning notes are retained as the pre-request checkpoint; their pending-rule and publication instructions are superseded. Do not replace the live baseline DB: both versions are now exposed through optional `dataset` selection.

The actual request has not been supplied. A6 and A7 remain pending. Do not alter the baseline rules speculatively.

## Protected baseline

`output/baseline/` contains a consistent SQLite backup plus the original answers, summary, PRB evidence, inspection, verification and benchmarks. `manifest.json` records artifact and Python source hashes. These files remain ignored and local. The baseline answers are A1=273058, A2=61751.27 GB, A3=17, A4=42.05%, A5=MH2657-3,MH3032-1,MH4500-1,MH6628-2,MH6628-3.

Do not use `output/baseline/` as a pipeline or benchmark destination. Do not overwrite its files. `python -m backend.final_audit` only creates missing baseline files; it does not refresh existing ones. Retain the original module versions through the owner's coordinated Git commit before editing rules. This guide and the baseline snapshot do not replace source version control.

## Find the rule

| Change category | Main implementation | Related checks |
| --- | --- | --- |
| Counter/reset/traffic attribution | `pipeline/traffic.py`: `traffic_delta`, `calculate_traffic` | `tests/test_traffic.py`, independent SQL in `verify.py` |
| Qualifying down runs | `pipeline/incidents.py`: `cell_incidents` | `tests/test_incidents.py` |
| Site overlap/adjacency merging | `pipeline/incidents.py`: `merge_site_incidents` | Transitive/adjacent tests; `final_audit.py` SQL union |
| Maintenance containment or time conversion | `pipeline/incidents.py`: `classify`, `ist_to_utc` | Containment/partial overlap and timezone tests |
| Deduplication/validation | `pipeline/cleaning.py`: `UPSERT`, `parse_reading` | `test_cleaning.py`, `verify_source.py` |
| PRB formats | `config.py`: `VENDOR_MULTIPLIERS`; `cleaning.py`: `normalize_prb` | Vendor tests and SQL mean |
| Sleeping thresholds | `config.py`: immutable `Rules`; CLI options in `pipeline/__main__.py` | `test_sleeping.py`, evidence/sensitivity analysis |
| Sleeping eligibility | `pipeline/sleeping.py`: `detect_sleeping` | Missing/reset/decommissioning exclusions |
| Totals, answers, interval states | `pipeline/aggregation.py`: `aggregate` | API and grid invariants |
| Feed grid/boundaries | `config.py`; also fixed API contract assumptions | Requires coordination before any schema/boundary changes |

Do not edit route handlers to change business calculations. Keep the API contract intact. Before changing core logic, state the supplied rule, the affected old behavior and the intended new behavior. Add a focused regression fixture for the actual change.

## Recalculate in isolation

From the project root, using the same active Python environment:

```powershell
python -m backend.pipeline --workers 4 --db output/change-request/nightwatch.db
python -m pytest tests -q
```

The pipeline creates the destination directory and saves updated `answers.json`, `summary.json`, `deduplication.json` and PRB evidence beside that alternate database. The running API continues using `output/nightwatch.db`; baseline files are untouched. The current pipeline still labels its traffic/incident answers A2/A3 and leaves A6/A7 null. Only after receiving and implementing the real request should the response/export logic explicitly record the revised traffic as A6 and revised unplanned count as A7, while retaining the original A1–A5. Do not relabel or fabricate results beforehand.

The clean DB retains all original winning counter, availability, PRB and call fields. For calculation-only changes these can be used for a focused recalculation, but no generic clean-DB replay command currently exists. The supported full regeneration command rereads the original CSV feed. Changes to duplicate policy require the original arrivals because older duplicate versions are not retained in the published clean DB.

## Independent verification

The callable verification functions accept an alternate database; the current module command-line wrappers default to `output/nightwatch.db`. Use these explicit calls for isolated updated output:

```powershell
python -c "from pathlib import Path; from backend.verify import verify; print(verify(Path('output/change-request/nightwatch.db')))"
python -c "from pathlib import Path; from backend.verify_source import verify_source; print(verify_source(database=Path('output/change-request/nightwatch.db')))"
```

If a supplied rule changes traffic, incidents, deduplication or thresholds, revise the corresponding independent expectation and synthetic tests deliberately. Keep a baseline verifier/source version in Git. `final_audit.py` intentionally asserts baseline-specific counts and findings; it should continue auditing the baseline rather than being presented as a general changed-rule verifier. `verify_source` assumes R1 remains unchanged and source arrival sequences are unique, as verified for this feed.

## API publication and rollback

After validating updated results, coordinate the publication moment with the project owner. Do not interrupt the frontend integration or publish unverified calculations. To refresh the current API without restarting it, use the existing atomic publisher:

```powershell
python -c "from pathlib import Path; from backend.pipeline.runner import publish_database; publish_database(Path('output/change-request/nightwatch.db'), Path('output/nightwatch.db'))"
python -m backend.check_api --base http://127.0.0.1:8000
```

Publication moves the validated candidate DB into place. Copy the candidate to another ignored filename first if it must remain available separately. API requests open read-only connections per request, so subsequent requests see the published DB; an in-flight request can finish on its previous connection. Windows transient reader locks are retried for up to five seconds; a failed replacement preserves the current published DB. Summary/evidence JSON outside SQLite is not automatically synchronized by this standalone publisher: copy the validated candidate JSON exports into the live output directory at the same coordinated handover, preserving baseline copies. Do not mix a new DB with old assessment-export claims.

Rollback should copy the protected baseline DB to a temporary ignored candidate and atomically publish that copy. Never move or consume the protected baseline file itself. The original API continues reporting readiness while an alternate candidate is being computed; it is serving the last completed publication, not progress for the new run.

## Benchmark provenance

Existing throughput belongs to the original baseline code and rules. `/api/diagnostics` reads `benchmarks.json` beside the published DB; it does not automatically verify that benchmark rules match a newly published DB. This is an explicit provenance limitation. Do not leave baseline numbers beside changed results and imply that they measure the new rules.

After the real change, run equivalent fresh-state measurements separately:

```powershell
python -m backend.benchmark --output output/change-request
```

This uses the then-current default rules; if the real change is supplied only through non-default CLI thresholds, adapt the benchmark to accept/use those same thresholds before comparing performance. Keep baseline measurements under `output/baseline/benchmarks.json`. At publication, place the corresponding newly measured benchmark file beside the updated live DB. If no updated benchmark is available, retain baseline data only in the baseline directory and remove the live baseline benchmark file from that role by moving it to a clearly labeled ignored archive; the endpoint then returns an empty benchmark array. Coordinate this handover rather than silently changing what the frontend displays.

## Pending actual request

Record the exact request and receipt when supplied, the changed rule, focused test, updated evidence, A6/A7 and benchmark provenance. No receipt or hypothetical rule is present here.
