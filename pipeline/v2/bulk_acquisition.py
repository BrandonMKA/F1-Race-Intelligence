"""Opt-in bulk reads; preserve the original archive writer and partition formats."""

import sys
import threading
import time
from bisect import bisect_left, bisect_right
from collections import Counter
from datetime import timedelta
from unittest.mock import patch
from urllib.parse import quote

from pipeline.v2 import concurrent_acquisition as concurrent
from pipeline.v2 import full_circuit as circuit
from pipeline.v2 import full_telemetry as telemetry
from pipeline.v2 import telemetry as t
from pipeline.v2.circuit import locations
from pipeline.v2.providers import OPENF1, ProviderUnavailable

MAX_ROWS = 20_000
MAX_GAP = 3.0


def url_for(endpoint, start, end):
    return (
        f'{OPENF1}/{endpoint}?date>={quote(start.isoformat(), safe="")}'
        f'&date<={quote(end.isoformat(), safe="")}'
    )


def coverage(points, duration):
    """A conservative truncation heuristic, not proof of upstream completeness."""
    if not points:
        return False
    times = [point["t"] for point in points]
    return (
        times[0] <= MAX_GAP
        and duration - times[-1] <= MAX_GAP
        and all(b - a <= MAX_GAP for a, b in zip(times[:-1], times[1:], strict=True))
    )


class Stats:
    def __init__(self):
        self.counts = Counter()
        self.lock = threading.Lock()

    def add(self, name):
        with self.lock:
            self.counts[name] += 1


class Buffer:
    """One bounded driver block, indexed on absolute observed timestamps."""

    def __init__(self, rows, params, start, end):
        if not isinstance(rows, list) or not 0 < len(rows) < MAX_ROWS:
            raise ValueError("Empty or oversized bulk response")
        pairs = []
        for row in rows:
            if not isinstance(row, dict) or any(
                row.get(key) != value for key, value in params.items()
            ):
                raise ValueError("Bulk identity mismatch")
            stamp = t.timestamp(row["date"])
            if not start <= stamp <= end:
                raise ValueError("Bulk timestamp outside request")
            pairs.append((stamp, row))
        pairs.sort(key=lambda pair: pair[0])
        self.times = [pair[0] for pair in pairs]
        self.rows = [pair[1] for pair in pairs]

    def slice(self, start, end):
        return self.rows[bisect_left(self.times, start) : bisect_right(self.times, end)]


def try_bulk(http, endpoint, params, start, end, stats):
    stats.add(f"{endpoint}_bulk_calls")
    try:
        return Buffer(http(url_for(endpoint, start, end), params), params, start, end)
    except ProviderUnavailable as exc:
        # Never multiply authentication or throttling failures into smaller calls.
        if any(f"HTTP {code}" in str(exc) for code in (401, 403, 429)):
            raise
        stats.add(f"{endpoint}_bulk_rejected")
    except (ValueError, TypeError, KeyError, AttributeError, OverflowError):
        stats.add(f"{endpoint}_bulk_rejected")
    return None


def grouped_windows(groups, seconds=1800):
    """Combine adjacent original windows without changing their lap membership."""
    block = []
    for group in groups:
        if block:
            start = block[0][0][1]
            end = max(lap[2] for g in [*block, group] for lap in g)
            if (end - start).total_seconds() > seconds or len(block) >= 4:
                yield block
                block = []
        block.append(group)
    if block:
        yield block


def telemetry_driver(original, stats, *args):
    event, result, http, *rest = args
    original_windows = telemetry.windows
    state = {}

    def windows(rows, laps):
        for block in grouped_windows(original_windows(rows, laps)):
            state.clear()
            state["block"] = block
            for group in block:
                state["group"] = group
                yield group
        state.clear()

    def fetch(url, params):
        if not url.startswith(f"{OPENF1}/car_data?") or "group" not in state:
            return http(url, params)
        group, block = state["group"], state["block"]
        start, end = group[0][1], max(lap[2] for lap in group)
        if url != url_for("car_data", start, end):
            raise RuntimeError("Unexpected original telemetry request")
        stats.add("car_data_baseline_windows")
        if len(block) > 1:
            if "buffer" not in state:
                state["buffer"] = try_bulk(
                    http,
                    "car_data",
                    params,
                    block[0][0][1],
                    max(lap[2] for g in block for lap in g),
                    stats,
                )
            buffer = state["buffer"]
            if buffer is not None:
                try:
                    raw = buffer.slice(start, end)
                    for _, a, b in group:
                        duration = (b - a).total_seconds()
                        points = t.samples(
                            raw,
                            params["session_key"],
                            params["driver_number"],
                            a,
                            duration,
                        )
                        if not coverage(points, duration):
                            raise ValueError("Sparse bulk lap")
                except (ValueError, TypeError, KeyError):
                    pass
                else:
                    stats.add("car_data_bulk_served")
                    return raw
        stats.add("car_data_small_calls")
        return http(url, params)

    with patch.object(telemetry, "windows", windows):
        return original(event, result, fetch, *rest)


def circuit_race(original, stats, *args):
    """Reuse up to four coordinate windows per driver; original writer unchanged."""
    original_batches = concurrent.fetch_batches
    original_bounds = circuit.bounds
    race = {}
    buffers = {}
    lock = threading.Lock()

    def bounds(discoveries):
        start, end = original_bounds(discoveries)
        race.update(start=start, end=end)
        return start, end

    def batches(jobs, http, url, pool, workers):
        by_driver = {job[2]: job for job in jobs}

        def fetch(original_url, params):
            driver = params["driver_number"]
            code, _, _, identity, path = by_driver[driver]
            start = race["start"] + timedelta(seconds=identity["offset"])
            end = start + timedelta(seconds=identity["duration"])
            if original_url != url_for("location", start, end):
                raise RuntimeError("Unexpected original coordinate request")
            stats.add("location_baseline_windows")
            with lock:
                entry = buffers.get(code)
            if entry is None or start >= entry[0]:
                # Stop at a cached next window, so completed files are not fetched.
                stop = end
                for i in range(1, 4):
                    a = start + timedelta(seconds=circuit.WINDOW * i)
                    if a >= race["end"]:
                        break
                    b = min(a + timedelta(seconds=circuit.WINDOW), race["end"])
                    next_identity = dict(
                        identity,
                        index=identity["index"] + i,
                        offset=identity["offset"] + circuit.WINDOW * i,
                        duration=(b - a).total_seconds(),
                    )
                    next_index = next_identity["index"]
                    next_path = path.parent / f"circuit-{next_index}-{code}.pack"
                    if circuit.read_partition(next_path, next_identity) is not None:
                        break
                    stop = b
                buffer = None
                if stop > end:
                    buffer = try_bulk(http, "location", params, start, stop, stats)
                entry = (stop, buffer)
                with lock:
                    buffers[code] = entry
            stop, buffer = entry
            if buffer is not None and end <= stop:
                try:
                    raw = buffer.slice(start, end)
                    points = locations(
                        raw,
                        params["session_key"],
                        driver,
                        start,
                        identity["duration"],
                    )
                    if not coverage(points, identity["duration"]):
                        raise ValueError("Sparse bulk coordinate window")
                except (ValueError, TypeError, KeyError):
                    pass
                else:
                    stats.add("location_bulk_served")
                    return raw
            stats.add("location_small_calls")
            return http(original_url, params)

        yield from original_batches(jobs, fetch, url, pool, workers)

    with (
        patch.object(circuit, "bounds", bounds),
        patch.object(concurrent, "fetch_batches", batches),
    ):
        return original(*args)


def compare_block(http, endpoint, params, windows, normalizer):
    """Compare the actual normalized observations, not only response counts."""
    start, end = windows[0][0], max(b for _, b in windows)
    before = time.monotonic()
    baseline = [
        normalizer(http(url_for(endpoint, a, b), params), a, b) for a, b in windows
    ]
    small_seconds = time.monotonic() - before
    before = time.monotonic()
    buffer = Buffer(http(url_for(endpoint, start, end), params), params, start, end)
    merged = [normalizer(buffer.slice(a, b), a, b) for a, b in windows]
    bulk_seconds = time.monotonic() - before
    return {
        "endpoint": endpoint,
        "baseline_calls": len(windows),
        "bulk_calls": 1,
        "baseline_seconds": round(small_seconds, 3),
        "bulk_seconds": round(bulk_seconds, 3),
        "normalized_equal": baseline == merged,
        "observations": [len(points) for points in baseline],
        "coverage_ok": all(
            coverage(points, (b - a).total_seconds())
            for points, (a, b) in zip(merged, windows, strict=True)
        ),
    }


def benchmark(gate_factory):
    """One bounded live comparison, without archive writes."""
    import argparse
    import fcntl
    import json
    import re
    from pathlib import Path

    import requests

    from pipeline.v2.publish import verify

    parser = argparse.ArgumentParser(description=benchmark.__doc__)
    parser.add_argument("--benchmark", action="store_true", required=True)
    parser.add_argument("--event", required=True)
    parser.add_argument("--driver", required=True)
    args = parser.parse_args()
    if not re.fullmatch(r"\d{4}-\d{2,3}-race", args.event) or not re.fullmatch(
        r"[A-Z0-9]{3}", args.driver
    ):
        parser.error("Invalid event or driver")
    root = Path.cwd()
    data = root / "frontend/public/data"
    verify(data)
    summary = json.loads((data / "races" / args.event / "summary.json").read_text())
    event = summary["event"]
    matches = [r for r in summary["results"] if r["driver_code"] == args.driver]
    if event["event_id"] != args.event or len(matches) != 1:
        parser.error("Event or driver identity mismatch")
    lock_path = root / "local-data/.performance-acquisition.lock"
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    if lock_path.is_symlink() or lock_path.parent.is_symlink():
        parser.error("Unexpected acquisition lock symlink")
    with lock_path.open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            parser.error("Stop the existing acquisition before benchmarking")
        with patch.object(concurrent, "Gate", gate_factory):
            http = concurrent.SharedHTTP(
                requests.Session, ProviderUnavailable, requests.RequestException
            )
        try:
            session, driver, lap_rows = t.discover(event, matches[0], http)
            params = {"session_key": session, "driver_number": driver}
            blocks = grouped_windows(telemetry.windows(lap_rows, t.eligible(lap_rows)))
            block = next((b for b in blocks if len(b) >= 2), None)
            if block is None:
                raise ValueError("Choose a driver with at least two eligible windows")
            # Compare normalized observations at original request boundaries.
            telemetry_windows = [(g[0][1], max(lap[2] for lap in g)) for g in block]

            def normalize_car(raw, a, b):
                return t.samples(raw, session, driver, a, (b - a).total_seconds())

            def normalize_location(raw, a, b):
                return locations(raw, session, driver, a, (b - a).total_seconds())

            results = [
                compare_block(
                    http, "car_data", params, telemetry_windows, normalize_car
                )
            ]
            a = telemetry_windows[0][0]
            stop = min(a + timedelta(seconds=1200), telemetry_windows[-1][1])
            coordinate_windows = []
            while a < stop:
                b = min(a + timedelta(seconds=300), stop)
                coordinate_windows.append((a, b))
                a = b
            if len(coordinate_windows) >= 2:
                results.append(
                    compare_block(
                        http, "location", params, coordinate_windows, normalize_location
                    )
                )
            ok = len(results) == 2 and all(
                r["normalized_equal"] and r["coverage_ok"] for r in results
            )
            print(
                json.dumps(
                    {
                        "event": args.event,
                        "driver": args.driver,
                        "checks": results,
                        "http_attempts_including_discovery": http.attempts,
                        "archive_written": False,
                        "benchmark_passed": ok,
                    },
                    indent=2,
                )
            )
            return int(not ok)
        except (RuntimeError, ValueError, TypeError, KeyError) as exc:
            print(f"Benchmark blocked: {exc}", file=sys.stderr)
            return 1
        finally:
            http.close()


def main():
    stats = Stats()
    original_driver = telemetry.run_driver
    original_circuit = concurrent.acquire
    original_gate = concurrent.Gate
    started = time.monotonic()

    def driver(*args):
        return telemetry_driver(original_driver, stats, *args)

    def race(*args):
        return circuit_race(original_circuit, stats, *args)

    def gate():
        # 2.05 seconds between admissions: below 30 requests/minute globally.
        return original_gate(interval=2.05)

    if "--benchmark" in sys.argv:
        return benchmark(gate)

    try:
        with (
            patch.object(telemetry, "run_driver", driver),
            patch.object(concurrent, "acquire", race),
            patch.object(concurrent, "Gate", gate),
        ):
            return concurrent.main()
    finally:
        print(f"Bulk statistics ({time.monotonic() - started:.1f}s):", flush=True)
        for key, value in sorted(stats.counts.items()):
            print(f"  {key}: {value}", flush=True)


if __name__ == "__main__":
    sys.exit(main())
