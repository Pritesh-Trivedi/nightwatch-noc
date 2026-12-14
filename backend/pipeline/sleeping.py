"""High precision Day 2 detection against matching Day 1 traffic."""
from backend.config import DAY_INTERVALS, Rules, timestamp
from backend.pipeline.incidents import active_at, consecutive_runs


def detect_sleeping(cell, readings, rules=Rules()):
    by_interval = {r["interval"]: r for r in readings}
    candidates = []
    for interval, day2 in by_interval.items():
        day1 = by_interval.get(interval - DAY_INTERVALS)
        if interval < DAY_INTERVALS or day1 is None or not active_at(cell, interval):
            continue
        # A delta spanning a missing interval cannot be attributed to one five-minute slot.
        if not day1["contiguous"] or not day2["contiguous"] or day1["counter_reset"] or day2["counter_reset"]:
            continue
        if day1["avail_sec"] < rules.sleep_min_avail_sec or day2["avail_sec"] < rules.sleep_min_avail_sec:
            continue
        if (day1["traffic_bytes"] >= rules.sleep_min_day1_bytes and
                day2["traffic_bytes"] <= rules.sleep_max_ratio * day1["traffic_bytes"]):
            candidates.append(interval)
    suspects = []
    for start, end in consecutive_runs(sorted(candidates)):
        if end - start < rules.sleep_min_intervals:
            continue
        day1_bytes = sum(by_interval[i - DAY_INTERVALS]["traffic_bytes"] for i in range(start, end))
        day2_bytes = sum(by_interval[i]["traffic_bytes"] for i in range(start, end))
        availability = sum(by_interval[i]["avail_sec"] for i in range(start, end)) / ((end - start) * 300) * 100
        suspects.append({"cell_id": cell["cell_id"], "site_id": cell["site_id"], "cluster": cell["cluster"],
                         "start": start, "end": end, "start_ts": timestamp(start), "end_ts": timestamp(end),
                         "duration_minutes": (end - start) * 5, "day1_traffic_bytes": day1_bytes,
                         "day2_traffic_bytes": day2_bytes, "day1_traffic_gb": day1_bytes / 1e9,
                         "day2_traffic_gb": day2_bytes / 1e9, "availability_pct": availability,
                         "reason": f"At least {rules.sleep_min_intervals} consecutive intervals with traffic <= "
                         f"{rules.sleep_max_ratio:.1%} of matching Day 1 traffic (baseline >= "
                         f"{rules.sleep_min_day1_bytes:,} bytes/interval), availability >= "
                         f"{rules.sleep_min_avail_sec}/300 seconds; missing/reset deltas excluded."})
    return suspects
