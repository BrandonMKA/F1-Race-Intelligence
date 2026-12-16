"""Recover one race in a private, resumable candidate using corrected entries."""

import argparse
import fcntl
import json
import re
import shutil
from pathlib import Path


def safe(path):
    if any(p.is_symlink() for p in (path, *path.parents)):
        raise ValueError(f"Unexpected symlink: {path}")
    return path


def select_drivers(results, codes):
    roster = {r["driver_code"]: r for r in results}
    if len(roster) != len(results) or not codes or not set(codes) <= roster.keys():
        raise ValueError("Unknown or duplicate roster identity")
    if len(codes) != len(set(codes)):
        raise ValueError("Duplicate requested driver")
    return [roster[code] for code in codes]


def seed(source, target, limit=100_000_000):
    """Copy only missing files; never overwrite a resumed candidate."""
    safe(source)
    safe(target)
    if not source.exists():
        return
    paths = list(source.rglob("*"))
    for path in paths:
        safe(path)
    existing = sum(p.stat().st_size for p in target.rglob("*") if safe(p).is_file())
    missing = sum(
        p.stat().st_size
        for p in paths
        if p.is_file() and not safe(target / p.relative_to(source)).exists()
    )
    if existing + missing > limit:
        raise ValueError("Private recovery seed exceeds budget")
    for path in paths:
        safe(path)
        destination = safe(target / path.relative_to(source))
        if path.is_dir():
            destination.mkdir(parents=True, exist_ok=True)
        elif path.is_file() and not destination.exists():
            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(path, destination)
        elif not path.is_file():
            raise ValueError(f"Unsupported source entry: {path}")


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--event", required=True)
    p.add_argument("--driver", action="append", default=[])
    p.add_argument("--all-drivers", action="store_true")
    p.add_argument("--circuit", action="store_true")
    p.add_argument("--apply", action="store_true")
    p.add_argument("--acquisition-idle", action="store_true")
    args = p.parse_args()
    if not re.fullmatch(r"\d{4}-\d{2,3}-race", args.event):
        p.error("Invalid event")
    if args.all_drivers and args.driver:
        p.error("Choose explicit drivers or all drivers")
    if not (args.driver or args.all_drivers or args.circuit):
        p.error("Select a recovery scope")
    if args.apply and not args.acquisition_idle:
        p.error("Stop all acquisition and snapshot writers first")

    from pipeline.v2.archive_audit import check_snapshot, inspect_event
    from pipeline.v2.capabilities import public_events
    from pipeline.v2.fast_acquisition import cached_http
    from pipeline.v2.full_circuit import acquire
    from pipeline.v2.full_telemetry import run_driver
    from pipeline.v2.historical_acquisition import save
    from pipeline.v2.providers import ProviderUnavailable, get_json

    root = Path.cwd()
    data = safe(root / ".review/d4-qualified/public/data")
    manifest, events, _, rosters, _ = check_snapshot(data)
    if args.event not in public_events(events):
        p.error("Event outside corrected advanced window")
    summary = json.loads((data / "races" / args.event / "summary.json").read_text())
    event, results = summary["event"], summary["results"]
    selected = (
        results
        if args.all_drivers
        else (select_drivers(results, args.driver) if args.driver else [])
    )
    source_archive = root / "local-data/full-telemetry"
    source_packed = root / "frontend/telemetry-packed"
    candidate = safe(root / ".review/d7-recovery" / args.event)
    archive, packed = safe(candidate / "archive"), safe(candidate / "packed")
    marker = safe(candidate / "identity.json")
    identity = {
        "snapshot": manifest["snapshot_id"],
        "event": args.event,
        "digest": event["digest"],
        "roster": rosters[args.event],
    }
    print(
        json.dumps(
            identity
            | {
                "drivers": [r["driver_code"] for r in selected],
                "circuit": args.circuit,
                "apply": args.apply,
            },
            indent=2,
        )
    )
    if not args.apply:
        return 0
    if shutil.disk_usage(root).free < 1_000_000_000:
        raise RuntimeError("At least 1 GB free disk required for private recovery")
    lock = safe(root / "local-data/.performance-acquisition.lock")
    with lock.open("a") as handle:
        fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        if candidate.exists() and (
            not marker.is_file() or json.loads(marker.read_text()) != identity
        ):
            raise ValueError("Candidate belongs to another snapshot; do not overwrite")
        if not candidate.exists():
            candidate.mkdir(parents=True)
            save(marker, identity)
        seed(source_archive / args.event, archive / args.event)
        seed(source_packed / args.event, packed / args.event)
        http = cached_http(get_json)
        report = {"identity": identity, "drivers": {}, "circuit": None}
        for result in selected:
            code = result["driver_code"]
            item = report["drivers"][code] = {}
            try:
                run_driver(
                    event,
                    result,
                    http,
                    archive,
                    packed,
                    100_000_000,
                    100_000_000,
                    2,
                    item,
                )
            except (ProviderUnavailable, ValueError, KeyError) as exc:
                item["error"] = str(exc)
            save(candidate / "report.json", report)
        if args.circuit:
            try:
                report["circuit"] = acquire(
                    event,
                    results,
                    http,
                    packed,
                    100_000_000,
                    reference=safe(source_packed / args.event),
                )
            except (ProviderUnavailable, ValueError, KeyError) as exc:
                report["circuit"] = {"error": str(exc)}
        report["audit"] = inspect_event(event, rosters[args.event], packed, archive)
        save(candidate / "report.json", report)
        print(json.dumps(report, indent=2))
        return int(report["audit"]["status"] != "checked")


if __name__ == "__main__":
    raise SystemExit(main())
