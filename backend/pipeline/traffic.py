"""R3: integer traffic from the previous available event-time reading."""


def traffic_delta(previous, current):
    if previous is None:
        return 0, False
    reset = current < previous
    return (current if reset else current - previous), reset


def calculate_traffic(readings):
    previous, previous_interval = None, None
    for reading in readings:
        amount, reset = traffic_delta(previous, reading["dl_bytes_total"])
        reading["traffic_bytes"] = amount
        reading["counter_reset"] = int(reset)
        reading["contiguous"] = int(previous_interval is not None and reading["interval"] == previous_interval + 1)
        previous = reading["dl_bytes_total"]
        previous_interval = reading["interval"]
    return readings
