"""Bounded concurrent coordinate acquisition; single writer and shared pacing."""

import argparse
import re
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from unittest.mock import patch
from urllib.parse import quote

from pipeline.v2 import acquisition_performance as perf
from pipeline.v2 import full_circuit as c
from pipeline.v2 import telemetry as t
from pipeline.v2.circuit import locations

SequentialHTTP = perf.PersistentHTTP


class Gate:
    """Serialize request admission, not response handling."""

    def __init__(self, interval=0.35):
        self.interval = interval
        self.lock = threading.Lock()
        self.next = 0.0
        self.stopped = False
        self.attempts = 0

    def admit(self):
        while True:
            with self.lock:
                if self.stopped:
                    raise RuntimeError("Concurrent acquisition stopped")
                now = time.monotonic()
                delay = self.next - now
                if delay <= 0:
                    self.next = now + self.interval
                    self.attempts += 1
                    return
            time.sleep(min(delay, 0.25))

    def cooldown(self, header):
        try:
            delay = float(header)
        except (ValueError, TypeError):
            try:
                delay = parsedate_to_datetime(header) - datetime.now(timezone.utc)
                delay = delay.total_seconds()
            except (ValueError, TypeError, OverflowError):
                delay = 2
        with self.lock:
            if delay > 120:
                self.stopped = True
            self.next = max(self.next, time.monotonic() + max(2, delay))

    def stop(self):
        with self.lock:
            self.stopped = True


class GatedSession:
    def __init__(self, session, gate):
        self.session, self.gate = session, gate

    def get(self, *args, **kwargs):
        self.gate.admit()
        response = self.session.get(*args, **kwargs)
        if response.status_code == 429:
            self.gate.cooldown(response.headers.get("Retry-After", "2"))
        return response


class SharedHTTP:
    """One persistent session per thread, one global admission gate."""

    def __init__(self, session_factory, error, request_error):
        self.factory = session_factory
        self.error, self.request_error = error, request_error
        self.gate = Gate()
        self.local = threading.local()
        self.sessions = []
        self.lock = threading.Lock()

    @property
    def attempts(self):
        return self.gate.attempts

    def __call__(self, url, params):
        if not hasattr(self.local, "http"):
            session = self.factory()
            with self.lock:
                self.sessions.append(session)
            self.local.http = SequentialHTTP(
                GatedSession(session, self.gate), self.error, self.request_error
            )
        try:
            return self.local.http(url, params)
        except RuntimeError as exc:
            # ProviderUnavailable is a RuntimeError subclass; ordinary missing
            # data must not stop other drivers.
            if not isinstance(exc, self.error):
                self.gate.stop()
            raise

    def close(self):
        for session in self.sessions:
            session.close()


def fetch_batches(jobs, http, url, pool, workers):
    """Bound raw responses in memory; only caller validates and writes."""
    for offset in range(0, len(jobs), workers):
        batch = []
        for job in jobs[offset : offset + workers]:
            _, session, driver, identity, path = job
            value = c.read_partition(path, identity)
            future = None
            if value is None:
                future = pool.submit(
                    http, url, {"session_key": session, "driver_number": driver}
                )
            batch.append((job, value, future))
        yield from batch


def acquire(event, results, http, root, limit, pool, workers):
    from pipeline.v2.providers import OPENF1, ProviderUnavailable

    found, errors = {}, {}
    for result in results:
        code = result["driver_code"]
        if not re.fullmatch(r"[A-Z0-9]{3}", code):
            raise ValueError("Invalid driver code")
        try:
            found[code] = t.discover(event, result, http)
        except (ProviderUnavailable, ValueError, KeyError) as exc:
            errors[code] = str(exc)
    if not found or len({v[0] for v in found.values()}) != 1:
        raise ValueError("No unique location session")
    start, end = c.bounds(found.values())
    duration = (end - start).total_seconds()
    folder = root / event["event_id"]
    base = dict(
        schema_version=1,
        event_id=event["event_id"],
        race_digest=event["digest"],
        session_key=next(iter(found.values()))[0],
        start=start.isoformat(),
    )
    manifest = dict(
        base,
        duration=duration,
        window=c.WINDOW,
        drivers=sorted(found),
        errors=errors,
        windows=[],
        bounds=None,
    )
    extrema = [float("inf"), float("inf"), -float("inf"), -float("inf")]
    for index, offset in enumerate(range(0, int(duration) + 1, c.WINDOW)):
        length = min(c.WINDOW, duration - offset)
        if length <= 0:
            break
        a = start + timedelta(seconds=offset)
        b = a + timedelta(seconds=length)
        url = (
            f"{OPENF1}/location?date>={quote(a.isoformat(), safe='')}"
            f"&date<={quote(b.isoformat(), safe='')}"
        )
        entry = dict(
            index=index, offset=offset, duration=length, ready=[], empty=[], failed={}
        )
        jobs = []
        for code, (session, driver, _) in found.items():
            identity = dict(
                base,
                code=code,
                driver_number=driver,
                index=index,
                offset=offset,
                duration=length,
            )
            path = folder / f"circuit-{index}-{code}.pack"
            jobs.append((code, session, driver, identity, path))
        for job, value, future in fetch_batches(jobs, http, url, pool, workers):
            code, session, driver, identity, path = job
            try:
                if value is None:
                    raw = future.result()
                    value = c.partition(
                        identity, locations(raw, session, driver, a, length)
                    )
                    if not c.valid_partition(value, identity):
                        raise ValueError("Invalid location partition")
                    c.atomic(path, c.packed(value), root, limit)
                columns = value["columns"]
                if columns["t"]:
                    entry["ready"].append(code)
                    extrema = [
                        min(extrema[0], min(columns["x"])),
                        min(extrema[1], min(columns["y"])),
                        max(extrema[2], max(columns["x"])),
                        max(extrema[3], max(columns["y"])),
                    ]
                else:
                    entry["empty"].append(code)
            except (ProviderUnavailable, ValueError, KeyError) as exc:
                entry["failed"][code] = str(exc)
        manifest["windows"].append(entry)
        if extrema[0] != float("inf"):
            manifest["bounds"] = extrema
        c.atomic(folder / "circuit-manifest.pack", c.packed(manifest), root, limit)
        print(
            event["event_id"], index, len(entry["ready"]), "driver traces", flush=True
        )
    return not errors and all(not w["failed"] for w in manifest["windows"])


def main():
    import requests

    parser = argparse.ArgumentParser(add_help=False)
    parser.add_argument("--workers", type=int, default=3)
    args, rest = parser.parse_known_args()
    if not 1 <= args.workers <= 4:
        parser.error("Choose 1–4 workers")
    original = sys.argv[:]
    sys.argv = [original[0], *rest]
    if "--apply" not in rest or "--help" in rest or "-h" in rest:
        try:
            return perf.main()
        finally:
            sys.argv = original
    shared = None

    def factory(_session, error, request_error):
        nonlocal shared
        shared = SharedHTTP(requests.Session, error, request_error)
        return shared

    try:
        with ThreadPoolExecutor(max_workers=args.workers) as pool:

            def concurrent(event, results, http, root, limit):
                return acquire(event, results, http, root, limit, pool, args.workers)

            with (
                patch.object(perf, "PersistentHTTP", factory),
                patch.object(c, "acquire", concurrent),
            ):
                return perf.main()
    finally:
        if shared is not None:
            shared.close()
        sys.argv = original


if __name__ == "__main__":
    raise SystemExit(main())
