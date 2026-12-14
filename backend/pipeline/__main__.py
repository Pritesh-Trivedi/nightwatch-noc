import argparse
from pathlib import Path
from backend.config import ROOT, DATABASE, Rules
from backend.pipeline.runner import run_pipeline


def main():
    parser = argparse.ArgumentParser(description="Stream, deduplicate and analyze NightWatch readings")
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument("--db", type=Path, default=DATABASE)
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--sleep-min-intervals", type=int, default=6)
    parser.add_argument("--sleep-max-ratio", type=float, default=0.02)
    parser.add_argument("--sleep-min-day1-bytes", type=int, default=1_000_000)
    parser.add_argument("--sleep-min-avail-sec", type=int, default=300)
    args = parser.parse_args()
    rules = Rules(sleep_min_intervals=args.sleep_min_intervals, sleep_max_ratio=args.sleep_max_ratio,
                  sleep_min_day1_bytes=args.sleep_min_day1_bytes, sleep_min_avail_sec=args.sleep_min_avail_sec)
    result = run_pipeline(args.root, args.db, args.workers, rules)
    print(f"Elapsed: {result['elapsed_seconds']:.3f}s; throughput: {result['rows_per_second']:.1f} raw rows/s")


if __name__ == "__main__":
    main()
