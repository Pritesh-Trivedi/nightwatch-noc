"""Official late-feed update: baseline copy, incremental traffic, global 3-slot incidents."""
import argparse
import csv
from contextlib import closing
from dataclasses import replace
import hashlib
import json
from pathlib import Path
import sqlite3
import sys
from tempfile import TemporaryDirectory
from time import perf_counter

from backend.config import ROOT, OUTPUT, Rules
from backend.database import document, read_database
from backend.pipeline.aggregation import aggregate, save_document
from backend.pipeline.cleaning import KPI_FIELDS, UPSERT, parse_reading
from backend.pipeline.incidents import cell_incidents
from backend.pipeline.reader import check_schema
from backend.pipeline.runner import publish_database
from backend.pipeline.sleeping import detect_sleeping
from backend.pipeline.traffic import calculate_traffic

OFFICIAL_REQUEST = [
    "Late rows. A collector was offline and has now sent what it held. Download kpi_late.csv. "
    "These rows are more than 2 hours late. Some fill gaps, some replace readings you have (R1 still applies).",
    "New rule. An incident now needs 3 down intervals in a row, not 2.",
    "Apply both, then fill A6 and A7 and generate a new receipt. Try not to re-read the whole feed.",
]


def sha256(path):
    value = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for block in iter(lambda: stream.read(1024*1024), b""):
            value.update(block)
    return value.hexdigest()


def inspect_late(path, cells):
    pairs, affected, count = set(), set(), 0
    with Path(path).open(newline="", encoding="utf-8-sig") as stream:
        reader = csv.DictReader(stream)
        check_schema(reader, KPI_FIELDS, Path(path).name)
        for row in reader:
            if None in row or any(v is None for v in row.values()):
                raise ValueError(f"Late CSV line {reader.line_num}: wrong field count")
            parsed = parse_reading(row, cells)
            count += 1
            pairs.add((parsed[0], parsed[1]))
            affected.add(parsed[0])
    return {"late_rows": count, "unique_cell_timestamp_pairs": len(pairs), "input_affected_cells": len(affected)}


def verify_baseline_artifacts(baseline):
    manifest_path = Path(baseline).parent / "manifest.json"
    if not manifest_path.exists():
        return {}
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    results = {}
    for name, expected in manifest["files_sha256"].items():
        path = manifest_path.parent / name
        results[name] = path.is_file() and sha256(path) == expected
    if not all(results.values()):
        raise ValueError(f"Baseline artifact integrity check failed: {results}")
    return results


def apply_change(late_file, baseline=OUTPUT / "baseline" / "nightwatch.db", output=OUTPUT / "change-request"):
    began = perf_counter()
    late_file, baseline, output = Path(late_file).resolve(), Path(baseline).resolve(), Path(output).resolve()
    if output.is_relative_to(baseline.parent) or baseline.is_relative_to(output):
        raise ValueError("Output directory must not contain the protected baseline")
    output.mkdir(parents=True, exist_ok=True)
    baseline_hash = sha256(baseline)
    baseline_integrity = verify_baseline_artifacts(baseline)
    with read_database(baseline) as source:
        cells = {r["cell_id"]: dict(r) for r in source.execute("SELECT * FROM cells")}
        maintenance = [dict(r) for r in source.execute("SELECT * FROM maintenance")]
        baseline_answers = document(source, "answers")
        baseline_summary = document(source, "summary")
        baseline_diagnostics = document(source, "diagnostics")
        before_totals = {r["cell_id"]: (r["bytes"], r["resets"]) for r in source.execute(
            "SELECT cell_id,SUM(traffic_bytes) bytes,SUM(counter_reset) resets FROM readings GROUP BY cell_id")}
        original_rules = Rules(**document(source, "rules"))
        rules = replace(original_rules, min_down_intervals=3)
        inspection = inspect_late(late_file, cells)
        print("Late input inspection: " + json.dumps(inspection), flush=True)
        with TemporaryDirectory(prefix="incremental-", dir=output) as directory:
            work = Path(directory)
            working, final = work / "working.db", work / "result.db"
            db = sqlite3.connect(working)
            db.row_factory = sqlite3.Row
            try:
                source.backup(db)
                db.execute("CREATE TABLE evidence(kind TEXT, payload TEXT)")
                inserted = replaced = ignored = late_count = 0
                changed = set()
                max_interval = db.execute("SELECT MAX(interval) FROM readings").fetchone()[0]
                with late_file.open(newline="", encoding="utf-8-sig") as stream:
                    reader = csv.DictReader(stream)
                    check_schema(reader, KPI_FIELDS, late_file.name)
                    for row in reader:
                        if None in row or any(v is None for v in row.values()):
                            raise ValueError(f"Late CSV line {reader.line_num}: wrong field count")
                        try:
                            parsed = parse_reading(row, cells)
                        except (ValueError, KeyError, TypeError) as error:
                            raise ValueError(f"Late CSV line {reader.line_num}: {error}") from error
                        cell_id, interval, _, seq = parsed[:4]
                        late_count += max_interval is not None and interval < max_interval
                        max_interval = interval if max_interval is None else max(max_interval, interval)
                        previous = db.execute("SELECT ingest_seq FROM readings WHERE cell_id=? AND interval=?",
                                              (cell_id, interval)).fetchone()
                        if previous is None:
                            inserted += 1
                        elif seq > previous[0]:
                            replaced += 1
                        else:
                            ignored += 1
                            continue
                        db.execute(UPSERT, parsed)
                        changed.add(cell_id)
                per_cell = []
                for cell_id, cell in sorted(cells.items()):
                    rows = [dict(r) for r in db.execute("SELECT * FROM readings WHERE cell_id=? ORDER BY interval", (cell_id,))]
                    if cell_id in changed:
                        before_bytes, before_resets = before_totals.get(cell_id, (0, 0))
                        calculate_traffic(rows)
                        db.executemany("UPDATE readings SET traffic_bytes=?,counter_reset=?,contiguous=? WHERE cell_id=? AND interval=?",
                                       ((r["traffic_bytes"], r["counter_reset"], r["contiguous"], cell_id, r["interval"]) for r in rows))
                        per_cell.append({"cell_id": cell_id, "clean_readings": len(rows),
                                         "traffic_before_bytes": before_bytes,
                                         "traffic_after_bytes": sum(r["traffic_bytes"] for r in rows),
                                         "resets_before": before_resets, "resets_after": sum(r["counter_reset"] for r in rows)})
                    # GLOBAL rule update, including the 449 cells not present in the late file.
                    evidence = [("incident", json.dumps(r)) for r in cell_incidents(cell, rows, rules.min_down_intervals)]
                    evidence += [("sleeping", json.dumps(r)) for r in detect_sleeping(cell, rows, rules)]
                    db.executemany("INSERT INTO evidence VALUES (?, ?)", evidence)
                db.commit()
            finally:
                db.close()
            revised_answers, revised_summary, _, _ = aggregate(
                final, [working], cells, maintenance,
                baseline_summary["raw_readings"] + inspection["late_rows"],
                baseline_diagnostics["late_readings"] + late_count, rules)
            assessment_answers = {**baseline_answers, "A6": revised_answers["A2"], "A7": revised_answers["A3"]}
            evidence = {**inspection, "inserted_readings": inserted, "replaced_readings": replaced,
                        "ignored_readings": ignored, "traffic_cells_recalculated": len(changed),
                        "incident_cell_histories_scanned": len(cells), "min_down_intervals": 3,
                        "original_kpi_csv_opened": False, "late_file_sha256": sha256(late_file),
                        "baseline_db_sha256": baseline_hash, "baseline_artifacts_verified": baseline_integrity,
                        "traffic_recalculation": per_cell, "official_request": OFFICIAL_REQUEST}
            if sha256(baseline) != baseline_hash:
                raise AssertionError("Protected baseline database changed")
            verify_baseline_artifacts(baseline)
            evidence["elapsed_seconds_to_publication"] = perf_counter()-began
            execution = {"elapsed_seconds": evidence["elapsed_seconds_to_publication"],
                         "scope": "Candidate preparation through publication readiness; excludes final metadata commit, atomic replacement, exports and cleanup"}
            comparison = {"baseline": baseline_summary, "revised": revised_summary,
                          "assessment_answers": assessment_answers, "incremental": evidence, "execution": execution}
            with closing(sqlite3.connect(final)) as result, result:
                save_document(result, "answers", assessment_answers)
                save_document(result, "baseline_summary", baseline_summary)
                save_document(result, "revised_answers", revised_answers)
                save_document(result, "change_request", evidence)
                save_document(result, "execution", execution)
                save_document(result, "comparison", comparison)
            publish_database(final, output / "nightwatch.db")
            exports = {"answers.json": assessment_answers, "revised_metrics.json": revised_summary,
                       "revised_answers.json": revised_answers, "incremental_evidence.json": evidence,
                       "comparison.json": comparison}
            for name, value in exports.items():
                temporary = output / (name + ".tmp")
                temporary.write_text(json.dumps(value, indent=2), encoding="utf-8")
                temporary.replace(output / name)
    elapsed = perf_counter()-began
    (output / "execution.json").write_text(json.dumps({"elapsed_seconds": elapsed,
        "scope": "Complete incremental call, including exports, integrity checks and temporary cleanup"}, indent=2), encoding="utf-8")
    print(f"A6 = {assessment_answers['A6']} GB\nA7 = {assessment_answers['A7']}", flush=True)
    print(json.dumps({**{k: evidence[k] for k in ("inserted_readings", "replaced_readings", "ignored_readings",
                     "traffic_cells_recalculated", "incident_cell_histories_scanned", "original_kpi_csv_opened")},
                     "elapsed_seconds": elapsed}), flush=True)
    return {"answers": assessment_answers, "revised_summary": revised_summary, "evidence": evidence, "elapsed_seconds": elapsed}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--late-file", type=Path, default=ROOT / "data" / "kpi_late.csv")
    parser.add_argument("--baseline", type=Path, default=OUTPUT / "baseline" / "nightwatch.db")
    parser.add_argument("--output", type=Path, default=OUTPUT / "change-request")
    args = parser.parse_args()
    # A process-local audit guard makes accidental original-feed rereads fail loudly.
    def guard(event, values):
        if event == "open" and values and isinstance(values[0], (str, bytes)):
            if Path(values[0]).name == "kpi_5min.csv":
                raise RuntimeError("Incremental command must not open the original KPI CSV")
    sys.addaudithook(guard)
    apply_change(args.late_file, args.baseline, args.output)


if __name__ == "__main__":
    main()
