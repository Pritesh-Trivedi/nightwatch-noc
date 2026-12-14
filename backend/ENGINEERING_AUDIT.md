# Engineering maturity audit

## Submission fallback

The mandatory implementation is committed at `7d20868`. Root README now begins with an explicit official-receipt placeholder and provides relative-path Windows setup, evaluator dataset placement, baseline preservation, incremental execution, API/frontend startup and synthetic testing. No receipt is fabricated. Original/revised answers are derived from preserved/generated databases, not hardcoded calculation branches.

## Repository and data security

The audit inspects tracked files and ignore rules separately from local working data. Original/late CSVs, SQLite files/sidecars, output, virtual environments, dependencies, caches and common secret formats are ignored. Personalized result JSON stays in output; CI must not upload it. Existing documentation intentionally records assessment findings; raw dataset content must not be added to source or fixtures. Known credential signatures and runtime absolute developer paths are checked separately; a pattern scan is not a complete security guarantee.

Frontend working changes belong to its independent agent and are left untouched. No commits or Git configuration changes are made by this phase.

## Validated reliability findings

1. **Publication consistency: confirmed.** The existing incremental code replaces the DB, then modifies its evidence and publishes comparison/execution JSON separately. The comparison endpoint reads those JSON files independently. An interrupted export can expose inconsistent evidence. Correction: store complete API comparison/execution evidence in the candidate SQLite transaction before atomic replacement; JSON files remain compatibility exports, not API authority. Treat a failed post-publication export as a reporting failure with the new DB still authoritative.
2. **Implicit before-evidence: confirmed.** The old code sums copied derived fields after UPSERT; those happen to survive replacement today. Correction: query before traffic/reset totals explicitly from the protected baseline connection before recalculating changed histories. No traffic formula changes are needed.
3. **Existing safeguards.** Separate working DB, read-only baseline, integrity hashes, preflight validation, deterministic reruns and transient Windows reader-lock retry already exist. New failure-injection tests should target uncovered publication/interrupt/export boundaries rather than repeat ordinary arithmetic tests.

## Investigation principles

Forensics, lineage and rule simulation query persisted data with read-only connections. They must use existing traffic, incident, site-merging and maintenance functions. Observation, missing evidence and inferred temporal patterns are separate fields. No physical root cause can be identified from this telemetry alone. Simulations are explicitly unofficial and cannot modify assessment results.

## Completion evidence

Milestone test counts, security scan results, API contracts and remaining limitations will be recorded as work completes. The running API remains on the committed implementation until a coordinated restart is approved. Extended benchmarks are lower priority and must preserve baseline evidence.
