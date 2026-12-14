"""Fresh end-to-end configurable worker runs, isolated from the API database."""
import argparse
import hashlib
import json
import os
import platform
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter
from backend.config import ROOT, OUTPUT
from backend.inspect_data import locate
from backend.pipeline.runner import run_pipeline
from backend.database import read_database


def fingerprint(root):
    result = {}
    for name in ("cells.csv", "kpi_5min.csv", "maintenance.csv"):
        digest = hashlib.sha256()
        with locate(name, root).open("rb") as stream:
            for block in iter(lambda: stream.read(1024 * 1024), b""):
                digest.update(block)
        result[name] = digest.hexdigest()
    return result


def result_fingerprint(database):
    """Stream all semantic result rows; exclude SQLite layout and wall-clock timing."""
    digest=hashlib.sha256()
    with read_database(database) as db:
        for table,order in (('readings','cell_id,interval'),('states','cell_id,interval'),('documents','name')):
            digest.update(table.encode())
            for row in db.execute(f'SELECT * FROM {table} ORDER BY {order}'):
                digest.update(json.dumps(tuple(row),separators=(',',':')).encode())
                digest.update(b'\n')
    return digest.hexdigest()


def benchmark(root=ROOT, output=OUTPUT, worker_counts=(1, 4)):
    worker_counts=sorted(set(worker_counts))
    if 1 not in worker_counts or any(not 1<=n<=64 for n in worker_counts):
        raise ValueError("Benchmark configurations must include 1 worker and stay in 1..64")
    output = Path(output)
    if output.resolve().is_relative_to((OUTPUT/'baseline').resolve()):
        raise ValueError("Do not write benchmark results into the protected baseline")
    output.mkdir(parents=True, exist_ok=True)
    source_hashes = fingerprint(root)
    measurements, expected, expected_summary, expected_digest = [], None, None, None
    with TemporaryDirectory(prefix="benchmark-", dir=output) as directory:
        for workers in worker_counts:
            began = perf_counter()
            result = run_pipeline(root, Path(directory) / f"workers-{workers}.db", workers,
                                  artifacts=False, verbose=False)
            # Measure outside the call so process/queue teardown and staging cleanup
            # are included, rather than stopping the clock at result publication.
            result["elapsed_seconds"] = perf_counter() - began
            result["rows_per_second"] = result["raw_readings"] / result["elapsed_seconds"]
            semantic_digest=result_fingerprint(Path(directory) / f"workers-{workers}.db")
            if expected is not None and (result["answers"] != expected or result["summary"] != expected_summary):
                raise AssertionError("One-worker and four-worker results differ")
            if expected_digest is not None and semantic_digest!=expected_digest:
                raise AssertionError('Worker configurations produced different clean readings, states or result documents')
            expected_digest=semantic_digest
            expected, expected_summary = result["answers"], result["summary"]
            measurements.append({key: result[key] for key in ("workers", "elapsed_seconds", "rows_per_second")})
            speedup=measurements[0]['elapsed_seconds']/result['elapsed_seconds']
            measurements[-1].update(speedup=speedup,parallel_efficiency=speedup/workers,
                                    combined_peak_process_memory_bytes=None)
            measurements[-1]['semantic_result_sha256']=semantic_digest
            print(json.dumps(measurements[-1]), flush=True)
    if fingerprint(root) != source_hashes:
        raise RuntimeError("Input files changed while benchmarking")
    report = {"benchmarks": measurements, "source_sha256": source_hashes, "answers": expected,
              "dataset":"Original baseline feed; the late-change dataset is not reprocessed by this benchmark.",
              "hardware":{"logical_cpus":os.cpu_count(),"processor":platform.processor(),
                          "platform":platform.platform(),"python":platform.python_version()},
              "memory_methodology":"Not measured: no reliable combined parent-plus-worker peak memory sampler installed. No estimate substituted.",
              "consistency":"All clean readings, states and result documents have identical semantic hashes across configurations; source hashes unchanged.",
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
    parser.add_argument("--workers",type=int,nargs='+',default=[1,4],help='Configurations to measure, including 1; e.g. 1 2 4 8')
    args = parser.parse_args()
    benchmark(args.root, args.output, args.workers)
