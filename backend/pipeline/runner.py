"""Bounded CSV routing, process supervision, and atomic result publication."""
import csv
import json
import multiprocessing as mp
import os
from pathlib import Path
from queue import Empty, Full
from tempfile import TemporaryDirectory
from time import perf_counter, sleep
from backend.config import ROOT, DATABASE, Rules, interval_of
from backend.inspect_data import locate
from backend.pipeline.cleaning import KPI_FIELDS
from backend.pipeline.reader import load_metadata, check_schema
from backend.pipeline.worker import worker_main
from backend.pipeline.aggregation import aggregate

BATCH_SIZE = 512
QUEUE_BATCHES = 4


def publish_database(source, destination):
    """Allow short-lived Windows read handles to close before atomic replacement."""
    deadline = perf_counter() + 5
    while True:
        try:
            os.replace(source, destination)
            return
        except PermissionError:
            if perf_counter() >= deadline:
                raise
            sleep(0.05)


def run_pipeline(root=ROOT, database=DATABASE, workers=4, rules=Rules(), artifacts=True, verbose=True):
    if not 1 <= workers <= 64:
        raise ValueError("workers must be between 1 and 64")
    began = perf_counter()
    root, database = Path(root), Path(database)
    database.parent.mkdir(parents=True, exist_ok=True)
    cells, maintenance = load_metadata(root)
    # Stable partitioning independent of Python's randomized hash seed.
    partition = {cell_id: index % workers for index, cell_id in enumerate(sorted(cells))}
    ctx = mp.get_context("spawn")
    reports = ctx.Queue(maxsize=workers * 3)
    queues = [ctx.Queue(maxsize=QUEUE_BATCHES) for _ in range(workers)]
    processes = []
    staged, done = {}, set()
    raw = late = 0
    maximum_interval = -1
    succeeded = False

    def accept(message):
        if message["kind"] == "error":
            raise RuntimeError(f"Worker {message['worker']} failed:\n{message['traceback']}")
        if message["kind"] == "staged":
            staged[message["worker"]] = message["clean"]
        elif message["kind"] == "done":
            done.add(message["worker"])

    def check_workers():
        while True:
            try:
                accept(reports.get_nowait())
            except Empty:
                break
        for process in processes:
            if process.exitcode is not None and process.exitcode != 0:
                raise RuntimeError(f"Worker {process.name} exited with code {process.exitcode}")

    def send(index, batch):
        while True:
            check_workers()
            try:
                queues[index].put(batch, timeout=0.2)
                return
            except Full:
                continue

    with TemporaryDirectory(prefix="nightwatch-", dir=database.parent) as directory:
        work = Path(directory)
        paths = [work / f"worker-{index}.db" for index in range(workers)]
        published = work / "result.db"
        try:
            for index in range(workers):
                subset = {key: cell for key, cell in cells.items() if partition[key] == index}
                process = ctx.Process(target=worker_main, name=f"nightwatch-{index}",
                                      args=(index, queues[index], reports, str(paths[index]), subset, rules))
                process.start()
                processes.append(process)
            buffers = [[] for _ in range(workers)]
            with locate("kpi_5min.csv", root).open(newline="", encoding="utf-8-sig") as stream:
                reader = csv.DictReader(stream)
                check_schema(reader, KPI_FIELDS, "kpi_5min.csv")
                for row in reader:
                    try:
                        if None in row or any(v is None for v in row.values()):
                            raise ValueError("Wrong number of CSV fields")
                        index = partition[row["cell_id"]]
                        interval = interval_of(row["ts"])
                        raw += 1
                        late += interval < maximum_interval
                        maximum_interval = max(maximum_interval, interval)
                        buffers[index].append((reader.line_num, row))
                        if len(buffers[index]) >= BATCH_SIZE:
                            send(index, buffers[index])
                            buffers[index] = []
                    except (ValueError, KeyError, TypeError) as error:
                        raise ValueError(f"kpi_5min.csv line {reader.line_num}: {error}") from error
            for index in range(workers):
                if buffers[index]:
                    send(index, buffers[index])
                send(index, None)
            announced = False
            while len(done) < workers:
                try:
                    accept(reports.get(timeout=0.2))
                except Empty:
                    check_workers()
                    if all(p.exitcode is not None for p in processes) and len(done) < workers:
                        raise RuntimeError("Workers exited without all completion reports")
                if len(staged) == workers and not announced:
                    clean = sum(staged.values())
                    if verbose:
                        print(f"A1 - Clean readings: {clean:,} ({raw - clean:,} duplicates removed)", flush=True)
                    if artifacts:
                        (database.parent / "deduplication.json").write_text(json.dumps(
                            {"raw_readings": raw, "clean_readings": clean, "duplicate_readings": raw - clean}, indent=2), encoding="utf-8")
                    announced = True
            for process in processes:
                process.join(timeout=10)
                if process.exitcode != 0:
                    raise RuntimeError(f"Worker {process.name} did not exit successfully")
            answers, summary, diagnostics, vendor_stats = aggregate(published, paths, cells, maintenance, raw, late, rules)
            # No partially built DB is ever visible to API readers.
            publish_database(published, database)
            if artifacts:
                for filename, value in (("answers.json", answers), ("summary.json", summary),
                                        ("vendor_prb_evidence.json", vendor_stats)):
                    (database.parent / filename).write_text(json.dumps(value, indent=2), encoding="utf-8")
            if verbose:
                for key, value in answers.items():
                    print(f"{key}: {value if value is not None else 'pending change request'}", flush=True)
            elapsed = perf_counter() - began
            succeeded = True
            return {"answers": answers, "summary": summary, "workers": workers,
                    "elapsed_seconds": elapsed, "rows_per_second": raw / elapsed, "raw_readings": raw}
        finally:
            for process in processes:
                if process.is_alive():
                    process.terminate()
                process.join(timeout=5)
            for queue in queues + [reports]:
                if not succeeded:
                    # Drain bounded in-flight messages after terminating failed workers.
                    # Otherwise closing the reader under the queue feeder can emit a
                    # secondary Windows BrokenPipeError, obscuring the original error.
                    while True:
                        try:
                            queue.get(timeout=0.05)
                        except Empty:
                            break
                queue.close()
                queue.join_thread()
