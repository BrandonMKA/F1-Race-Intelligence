"""Single-writer historical acquisition with race-scoped discovery caching."""

import argparse
import json
import shutil
import time
from pathlib import Path


def cached_http(fetch):
    cache = {}

    def get(url, params):
        key = (url, tuple(sorted(params.items())))
        # Only cache small discovery responses; never retain raw telemetry windows.
        if url.rstrip("/").split("/")[-1] not in {
            "results",
            "sessions",
            "drivers",
            "laps",
        }:
            return fetch(url, params)
        if key not in cache:
            cache[key] = fetch(url, params)
        return cache[key]

    return get


def main():
    from pipeline.v2 import full_circuit as circuit
    from pipeline.v2 import full_telemetry as telemetry
    from pipeline.v2.archive_audit import inspect_event
    from pipeline.v2.historical_acquisition import inventory, save, size
    from pipeline.v2.providers import ProviderUnavailable, get_json
    from pipeline.v2.publish import verify

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--start", type=int, default=2023)
    parser.add_argument("--end", type=int, default=2026)
    parser.add_argument("--event")
    parser.add_argument("--archive-budget-mb", type=int, default=5000)
    parser.add_argument("--browser-budget-mb", type=int, default=2000)
    parser.add_argument("--min-free-mb", type=int, default=10000)
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    if (
        not 2023 <= args.start <= args.end
        or min(args.archive_budget_mb, args.browser_budget_mb, args.min_free_mb) <= 0
    ):
        parser.error("Invalid range or limits")
    root = Path.cwd()
    data = root / "frontend/public/data"
    verify(data)
    events = inventory(root, args.start, args.end, args.event)
    if not events:
        parser.error("No archived races selected")
    archive = root / "local-data/full-telemetry"
    browser = root / "frontend/telemetry-packed"
    limits = args.archive_budget_mb * 1000000, args.browser_budget_mb * 1000000
    print(f"Selected {len(events)} races; preview={not args.apply}", flush=True)
    if not args.apply:
        return 0
    report = {"events": {}}
    report_path = root / "local-data/fast-acquisition.json"
    begin = time.monotonic()
    failed = False
    for index, (event_id, digest, _) in enumerate(events, 1):
        summary = json.loads((data / "races" / event_id / "summary.json").read_text())
        event, results = summary["event"], summary["results"]
        if event["digest"] != digest:
            raise ValueError("Snapshot changed during acquisition")
        roster = {r["driver_code"] for r in results}
        before = inspect_event(event, roster, browser, archive)
        if before["status"] == "checked":
            state = "verified-cache"
        else:
            used = size(archive), size(browser)
            remaining = sum(
                max(0, cap - n) for cap, n in zip(limits, used, strict=True)
            )
            if any(n >= cap for n, cap in zip(used, limits, strict=True)) or (
                shutil.disk_usage(root).free < remaining + args.min_free_mb * 1000000
            ):
                raise RuntimeError("Storage budget or free-space reserve reached")
            http = cached_http(get_json)
            drivers = {}
            for result in results:
                code = result["driver_code"]
                item = drivers[code] = {}
                try:
                    telemetry.run_driver(
                        event, result, http, archive, browser, *limits, 2, item
                    )
                except (ProviderUnavailable, ValueError, KeyError) as exc:
                    item["error"] = str(exc)
                print(event_id, code, len(item.get("ready", [])), "laps", flush=True)
            try:
                circuit.acquire(event, results, http, browser, limits[1])
            except (ProviderUnavailable, ValueError, KeyError) as exc:
                print(f"{event_id}: {exc}", flush=True)
            after = inspect_event(event, roster, browser, archive)
            state = "checked" if after["status"] == "checked" else "incomplete"
            before = after
            failed |= state == "incomplete"
        report["events"][event_id] = {"state": state, "audit": before}
        save(report_path, report)
        elapsed = time.monotonic() - begin
        print(
            f"{index}/{len(events)} {event_id}: {state}; {elapsed:.0f}s elapsed",
            flush=True,
        )
    return int(failed)


if __name__ == "__main__":
    raise SystemExit(main())
