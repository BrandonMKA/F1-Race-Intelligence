"""Acquire new weekly race detail in an isolated candidate; never publish."""

import argparse
import fcntl
import json
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

from pipeline.v2.capabilities import (
    check_history,
    coverage_counts,
    historical_events,
    public_events,
    window,
)

ROOT = Path(__file__).resolve().parents[2]


def safe(path):
    path = Path(os.path.abspath(path))
    if any(p.is_symlink() for p in (path, *path.parents)):
        raise ValueError(f"Unsafe path: {path}")
    return path


def select(previous, events, limit=1):
    """Only genuinely new completed races; historical repairs are separate."""
    if not 1 <= limit <= 3:
        raise ValueError("Choose a weekly race limit of 1–3")
    check_history(previous["analytics"], coverage_counts(events))
    if max(window(events)) < max(previous["candidate_seasons"]):
        raise ValueError("Season window regressed")
    new = sorted(set(public_events(events)) - set(previous["inventory"]))
    if len(new) > limit:
        raise ValueError("New-race limit exceeded; review the backfill separately")
    return new


def inputs(previous, state, packed, expected, limit):
    from pipeline.v2.archive_audit import check_snapshot
    from pipeline.v2.deployment_plan import fingerprint
    from pipeline.v2.weekly_gate import restore

    for root in (previous, state):
        for name in ("checkpoint.json", "warehouse.duckdb", "operations.json"):
            safe(root / name)
        restore(root)
    old = json.loads((previous / "checkpoint.json").read_bytes())
    current = json.loads((state / "checkpoint.json").read_bytes())
    key = current["snapshot"]
    if not re.fullmatch(r"[a-f0-9]{64}", key):
        raise ValueError("Invalid snapshot ID")
    snapshot = safe(state / "snapshots" / key)
    if any(p.is_symlink() for p in snapshot.rglob("*")):
        raise ValueError("Unsafe snapshot tree")
    manifest, events, inventory, rosters, _ = check_snapshot(snapshot)
    if (
        manifest["snapshot_id"] != key
        or inventory != current["inventory"]
        or coverage_counts(events) != current["analytics"]
        or window(events) != current["candidate_seasons"]
    ):
        raise ValueError("Candidate checkpoint mismatch")
    actual, files = fingerprint(packed)
    if actual != expected:
        raise ValueError("Retained detail fingerprint mismatch")
    used = sum((packed / name).stat().st_size for name in files)
    if used >= 2_000_000_000:
        raise ValueError("Retained detail budget reached")
    new = select(old, events, limit)
    if any((packed / key).exists() for key in new):
        raise ValueError("New race already has detail; reconcile separately")
    return snapshot, events, rosters, new, used, files


def download(root, event, timeout):
    # The bulk CLI uses cwd for its archive, snapshot and advisory lock.
    env = dict(os.environ, PYTHONPATH=str(ROOT))
    command = [
        sys.executable,
        "-m",
        "pipeline.v2.bulk_acquisition",
        "--event",
        event,
        "--start",
        event[:4],
        "--end",
        event[:4],
        "--workers",
        "3",
        "--archive-budget-mb",
        "5000",
        "--browser-budget-mb",
        "2000",
        "--min-free-mb",
        "10000",
        "--apply",
    ]
    subprocess.run(
        command, cwd=root, env=env, timeout=timeout, check=True, stdout=sys.stderr
    )


def _execute(
    previous,
    state,
    packed,
    expected,
    output,
    app,
    limit=1,
    *,
    apply=False,
    baseline=None,
):
    from pipeline.v2.archive_audit import inspect_event
    from pipeline.v2.deployment_plan import fingerprint
    from pipeline.v2.rollback_drill import fingerprint as state_fingerprint
    from pipeline.v2.weekly_candidate import qualify

    previous, state, packed, output, app = map(
        safe, (previous, state, packed, output, app)
    )
    if not output.is_relative_to(ROOT / ".review"):
        raise ValueError("Candidate must be under repository .review")
    if output.exists() or not output.parent.is_dir():
        raise ValueError("Choose a new output under an existing review parent")
    for source in (previous, state, packed, app):
        if output.is_relative_to(source) or source.is_relative_to(output):
            raise ValueError("Output overlaps an input")
    old_pin, state_pin = state_fingerprint(previous), state_fingerprint(state)
    snapshot, events, rosters, new, used, files = inputs(
        previous, state, packed, expected, limit
    )
    # Drop only known historical race directories from the next bundle.
    # Keep the pinned rollback source intact, including unknown files.
    expired = set(historical_events(events))
    if baseline is not None:
        from pipeline.v2.archive_audit import check_snapshot
        from pipeline.v2.release_policy import rotation

        _, old_events, *_ = check_snapshot(baseline)
        rotation(old_events, events, expired)
    original_files = {}
    omitted = {}
    for name, checksum in files.items():
        race, separator, _ = name.partition("/")
        if separator and race in expired:
            omitted[race] = omitted.get(race, 0) + (packed / name).stat().st_size
        else:
            original_files[name] = checksum
    report = dict(
        snapshot=snapshot.name,
        seasons=window(events),
        new_events=new,
        retained_detail_bytes=used - sum(omitted.values()),
        omitted_detail_bytes=omitted,
        publication_authorized=False,
        status="preview",
        acquired={},
    )
    if not apply:
        return report
    if not app.is_dir():
        raise ValueError("A current base application build is required")
    if shutil.disk_usage(output.parent).free < 18_000_000_000:
        raise ValueError("Insufficient free space for isolated acquisition budgets")
    output.mkdir()
    target = output / "frontend/telemetry-packed"
    archive = output / "local-data/full-telemetry"
    try:
        shutil.copytree(snapshot, output / "frontend/public/data")
        target.mkdir(parents=True)
        for name in original_files:
            dest = target / name
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(safe(packed / name), dest)
        copied = fingerprint(target)[1] if original_files else {}
        if copied != original_files or fingerprint(packed)[0] != expected:
            raise ValueError("Detail changed during copy")
        # Also isolate the snapshot from any subsequent changes to the source.
        from pipeline.v2.publish import verify

        isolated = output / "frontend/public/data"
        verify(isolated)
        copied_manifest = json.loads((isolated / "manifest.json").read_bytes())
        if copied_manifest["snapshot_id"] != snapshot.name:
            raise ValueError("Copied snapshot identity changed")
        start = time.monotonic()
        by_id = {e["event_id"]: e for e in events}
        for index, key in enumerate(new):
            if index:
                time.sleep(60)  # Each subprocess has a fresh provider limiter.
            remaining = 3600 - (time.monotonic() - start)
            if remaining <= 0:
                raise TimeoutError("Weekly acquisition time budget exhausted")
            download(output, key, remaining)
            audit = inspect_event(by_id[key], rosters[key], target, archive)
            report["acquired"][key] = audit
            if audit["status"] != "checked":
                raise ValueError(f"New race remains incomplete: {key}")
        if (
            state_fingerprint(previous) != old_pin
            or state_fingerprint(state) != state_pin
            or fingerprint(packed)[0] != expected
        ):
            raise ValueError("Retained inputs changed during acquisition")
        final_pin, final_files = fingerprint(target)
        if any(name.partition("/")[0] in expired for name in final_files):
            raise ValueError("Expired detail reintroduced in candidate")
        if any(
            final_files.get(name) != value for name, value in original_files.items()
        ):
            raise ValueError("Existing detail changed in candidate")
        if baseline is None:
            result = qualify(state, app, target)
        else:
            result = qualify(
                state, app, target, previous=baseline, output=output / "compact"
            )
        if state_fingerprint(state) != state_pin or fingerprint(target)[0] != final_pin:
            raise ValueError("Candidate changed during qualification")
        report["packed_sha256"] = final_pin
        report["qualification"] = result
        if baseline is None:
            if result["delivery"]["missing_features"]:
                raise ValueError("Rolling delivery still has missing features")
        else:
            from pipeline.v2.weekly_projection import validate_delivery

            validate_delivery(
                result["delivery"], json.loads((state / "checkpoint.json").read_bytes())
            )
        report["status"] = "qualified-local-candidate"
    except BaseException as exc:
        report.update(status="blocked", error=str(exc))
        raise
    finally:
        (output / "weekly-detail-report.json").write_text(
            json.dumps(report, indent=2) + "\n"
        )
    return report


def execute(
    previous,
    state,
    packed,
    expected,
    output,
    app,
    limit=1,
    *,
    apply=False,
    baseline=None,
):
    args = (previous, state, packed, expected, output, app, limit)
    if not apply:
        return _execute(*args, baseline=baseline)
    # One writer for this utility, even when output directories differ.
    lock = safe(ROOT / ".review/.weekly-detail.lock")
    with lock.open("a") as handle:
        fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        return _execute(*args, apply=True, baseline=baseline)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("previous", "state", "packed", "output", "app"):
        parser.add_argument(f"--{name}", type=Path, required=True)
    parser.add_argument("--detail-sha256", required=True)
    parser.add_argument("--max-new-races", type=int, default=1)
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--acquisition-idle", action="store_true")
    args = parser.parse_args()
    if args.apply and not args.acquisition_idle:
        parser.error("Confirm acquisition and refresh are idle before applying")
    try:
        result = execute(
            args.previous,
            args.state,
            args.packed,
            args.detail_sha256,
            args.output,
            args.app,
            args.max_new_races,
            apply=args.apply,
        )
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as exc:
        parser.exit(1, f"Weekly detail blocked: {exc}\n")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
