"""Fresh end-to-end 1/4-worker runs, isolated from the API database."""
import argparse
import hashlib
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter
from backend.config import ROOT, OUTPUT
from backend.inspect_data import locate
from backend.pipeline.runner import run_pipeline


def fingerprint(root):
    result = {}
    for name in ("cells.csv", "kpi_5min.csv", "maintenance.csv"):
        digest = hashlib.sha256()
        with locate(name, root).open("rb") as stream:
            for block in iter(lambda: stream.read(1024 * 1024), b""):
                digest.update(block)
        result[name] = digest.hexdigest()
    return result


def benchmark(root=ROOT, output=OUTPUT):
    output = Path(output)
    output.mkdir(parents=True, exist_ok=True)
    source_hashes = fingerprint(root)
    measurements, expected, expected_summary = [], None, None
    with TemporaryDirectory(prefix="benchmark-", dir=output) as directory:
        for workers in (1, 4):
            began = perf_counter()
            result = run_pipeline(root, Path(directory) / f"workers-{workers}.db", workers,
                                  artifacts=False, verbose=False)
            # Measure outside the call so process/queue teardown and staging cleanup
            # are included, rather than stopping the clock at result publication.
            result["elapsed_seconds"] = perf_counter() - began
            result["rows_per_second"] = result["raw_readings"] / result["elapsed_seconds"]
            if expected is not None and (result["answers"] != expected or result["summary"] != expected_summary):
                raise AssertionError("One-worker and four-worker results differ")
            expected, expected_summary = result["answers"], result["summary"]
            measurements.append({key: result[key] for key in ("workers", "elapsed_seconds", "rows_per_second")})
            print(json.dumps(measurements[-1]), flush=True)
    if fingerprint(root) != source_hashes:
        raise RuntimeError("Input files changed while benchmarking")
    report = {"benchmarks": measurements, "source_sha256": source_hashes, "answers": expected,
              "scope": "End-to-end: metadata, spawn, streaming CSV, disk-backed deduplication, cell analysis, "
                       "site aggregation, complete states/timeline, atomic SQLite publication and cleanup. "
                       "Fresh staging/final databases per run; no writes to the frontend's database. "
                       "External inspection, source hashing, verification and JSON artifact exports excluded."}
    temporary = output / "benchmarks.json.tmp"
    temporary.write_text(json.dumps(report, indent=2), encoding="utf-8")
    os.replace(temporary, output / "benchmarks.json")
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument("--output", type=Path, default=OUTPUT)
    args = parser.parse_args()
    benchmark(args.root, args.output)
