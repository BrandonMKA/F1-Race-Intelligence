"""Opt-in, single-writer accelerator for the existing historical acquisition."""

import os
import shutil
import sys
import tempfile
import time
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path
from unittest.mock import patch


class StorageLedger:
    """Track payload bytes, reconcile before each uncached race."""

    def __init__(self, reserve=10_000_000_000):
        self.totals = {}
        self.reserve = reserve
        self.scans = 0
        self.writes = 0

    def reconcile(self, root):
        root = Path(root).absolute()
        total = 0
        if root.is_symlink():
            raise RuntimeError(f"Unexpected storage symlink: {root}")
        for path in root.rglob("*"):
            if path.is_symlink():
                raise RuntimeError(f"Unexpected storage symlink: {path}")
            if path.is_file():
                total += path.stat().st_size
        self.totals[root] = total
        self.scans += 1
        return total

    def atomic(self, path, payload, root, limit):
        root, path = Path(root).absolute(), Path(path).absolute()
        if not path.is_relative_to(root) or not path.resolve().is_relative_to(root):
            raise RuntimeError("Unsafe storage path")
        if any(p.is_symlink() for p in (path, *path.parents)):
            raise RuntimeError("Unexpected storage symlink")
        if root not in self.totals:
            self.reconcile(root)
        old = path.stat().st_size if path.exists() else 0
        total = self.totals[root] - old + len(payload)
        if total > limit:
            raise RuntimeError(f"Local storage budget reached: {root}")
        if shutil.disk_usage(root.parent).free < self.reserve + len(payload):
            raise RuntimeError("Free-space reserve reached")
        path.parent.mkdir(parents=True, exist_ok=True)
        name = None
        try:
            with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as tmp:
                name = tmp.name
                tmp.write(payload)
            os.replace(name, path)
            self.totals[root] = total
            self.writes += 1
        finally:
            if name is not None:
                Path(name).unlink(missing_ok=True)


class PersistentHTTP:
    """Sequential requests with connection reuse and unchanged pacing."""

    def __init__(self, session, error, request_error, sleep=time.sleep):
        self.session = session
        self.error = error
        self.request_error = request_error
        self.sleep = sleep
        self.attempts = 0

    def __call__(self, url, params):
        for attempt in range(3):
            self.sleep(0.35)
            self.attempts += 1
            try:
                with self.session.get(url, params=params, timeout=(5, 30)) as response:
                    status = response.status_code
                    if status == 200:
                        try:
                            return response.json()
                        except ValueError as exc:
                            raise self.error("Provider did not return JSON") from exc
                    if status == 429 and attempt == 2:
                        raise RuntimeError(
                            "Provider rate limit persists; stop and resume later"
                        )
                    if status not in (429, 500, 502, 503, 504) or attempt == 2:
                        raise self.error(f"HTTP {status}")
                    try:
                        retry = response.headers.get("Retry-After", str(2**attempt))
                        delay = float(retry)
                    except ValueError:
                        try:
                            delay = (
                                parsedate_to_datetime(retry)
                                - datetime.now(timezone.utc)
                            ).total_seconds()
                        except (ValueError, TypeError, OverflowError):
                            delay = 2**attempt
            except self.request_error as exc:
                if attempt == 2:
                    raise self.error("Network request failed after retries") from exc
                delay = 2**attempt
            # Do not retry earlier than a numeric provider Retry-After.
            if delay > 120:
                raise RuntimeError(
                    "Provider requested an extended cooldown; resume later"
                )
            self.sleep(max(1, delay))
        raise AssertionError("Unreachable retry state")


def main():
    import argparse
    import fcntl

    import requests

    from pipeline.v2 import (
        fast_acquisition,
        full_circuit,
        full_telemetry,
        historical_acquisition,
        providers,
    )

    # The underlying CLI remains authoritative for all acquisition options.
    parser = argparse.ArgumentParser(add_help=False)
    parser.add_argument("--min-free-mb", type=int, default=10000)
    parser.add_argument("--apply", action="store_true")
    args, _ = parser.parse_known_args()
    if not args.apply or "--help" in sys.argv or "-h" in sys.argv:
        return fast_acquisition.main()
    if args.min_free_mb <= 0:
        parser.error("Invalid free-space reserve")
    root = Path.cwd()
    if not (root / "frontend/public/data/manifest.json").is_file():
        parser.error("Run from prepared repository root")
    ledger = StorageLedger(args.min_free_mb * 1_000_000)
    lock_path = root / "local-data/.performance-acquisition.lock"
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    if lock_path.is_symlink():
        raise RuntimeError("Unexpected lock symlink")
    with lock_path.open("a") as lock, requests.Session() as session:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise SystemExit("Another performance acquisition is active") from None
        http = PersistentHTTP(
            session, providers.ProviderUnavailable, requests.RequestException
        )
        begin = time.monotonic()
        try:
            with (
                patch.object(full_telemetry, "atomic", ledger.atomic),
                patch.object(full_circuit, "atomic", ledger.atomic),
                patch.object(historical_acquisition, "size", ledger.reconcile),
                patch.object(providers, "get_json", http),
            ):
                return fast_acquisition.main()
        finally:
            print(
                f"Performance: {ledger.scans} scans, {ledger.writes} writes, "
                f"{http.attempts} HTTP attempts, {time.monotonic()-begin:.1f}s",
                flush=True,
            )


if __name__ == "__main__":
    raise SystemExit(main())
