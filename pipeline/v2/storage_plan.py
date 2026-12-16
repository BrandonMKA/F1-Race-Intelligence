"""Measure private static detail delivery and select whole races under a budget."""

import argparse
import json
import sys
from pathlib import Path

from pipeline.v2.capabilities import delivery_bytes
from pipeline.v2.release_audit import inspect_build
from pipeline.v2.static_delivery import EVENT, stage

ROOT = Path(__file__).resolve().parents[2]
REQUIRED = {
    "build_inventory",
    "build_budget",
    "entrypoint",
    "relative_entry_assets",
    "snapshot_integrity",
}


def index_bytes(ids):
    return len(json.dumps(ids).encode())


def select(rows, base, budget, preferred=(), snapshot=None):
    """Private review only. Use static_delivery --profile public for rotation."""

    def overhead(tracks, traces):
        extra = (
            delivery_bytes(snapshot, "review", [], tracks, traces) if snapshot else b""
        )
        return len(extra) + index_bytes(traces) + index_bytes(tracks)

    priority = {event: i for i, event in enumerate(preferred)}
    ordered = sorted(rows, key=lambda r: r["event"], reverse=True)
    ordered.sort(key=lambda r: priority.get(r["event"], len(priority)))
    chosen, deferred, telemetry, tracks = [], [], [], []
    detail = 0
    for row in ordered:
        event = row["event"]
        t = telemetry + ([event] if row["telemetry_laps"] else [])
        c = tracks + ([event] if row["coordinate_partitions"] else [])
        candidate = detail + row["detail_bytes"]
        total = base + candidate + overhead(c, t)
        if total >= budget:
            deferred.append(event)
            continue
        chosen.append(event)
        detail, telemetry, tracks = candidate, t, c
    return {
        "selected": chosen,
        "deferred": deferred,
        "bytes": base + detail + overhead(tracks, telemetry),
    }


def measure(build, packed, output, budget, start, end, preferred=(), progress=None):
    audit = inspect_build(build)
    passed = {c["check"] for c in audit["checks"] if c["status"] == "pass"}
    if not passed >= REQUIRED:
        raise ValueError("Base build failed technical release audit")
    if output.exists() or output.is_symlink():
        raise ValueError("Preview path must not exist")
    base = audit["build_bytes"]
    if base + 4 >= budget:
        raise ValueError("Base build already exceeds selected budget")
    events = json.loads((build / "data/events.json").read_text())
    ids = sorted(
        (e["event_id"] for e in events if start <= int(e["event_id"][:4]) <= end),
        reverse=True,
    )
    if not ids or any(e not in ids for e in preferred):
        raise ValueError("No matching races or priority outside selected years")
    rows, blocked, absent = [], [], []
    for event in ids:
        folder = packed / event
        if not folder.is_symlink() and not folder.exists():
            absent.append(event)
            continue
        try:
            report = stage(build, packed, output, [event], 10**12)
            if (
                report["bytes"]
                - report["metadata_bytes"]
                - sum(f["bytes"] for f in report["files"].values())
                != base
            ):
                raise ValueError("Base build size changed during measurement")
            detail = sum(
                f["bytes"]
                for name, f in report["files"].items()
                if name.startswith("telemetry-packed/")
            )
            rows.append(
                {"event": event, "detail_bytes": detail, **report["events"][event]}
            )
            if progress:
                progress(event, "measured")
        except (OSError, ValueError, KeyError, TypeError, EOFError) as exc:
            blocked.append({"event": event, "reason": str(exc)})
            if progress:
                progress(event, "blocked")
    snapshot = json.loads((build / "data/manifest.json").read_text())["snapshot_id"]
    plan = select(rows, base, budget, preferred, snapshot)
    full = select(rows, base, 10**12, snapshot=snapshot)
    # Revalidate the actual selected set, including shared index overhead.
    if plan["selected"]:
        checked = stage(build, packed, output, plan["selected"], budget)
        if checked["bytes"] != plan["bytes"]:
            raise ValueError("Source changed during planning; rerun after acquisition")
    return {
        "private_review_only": True,
        "publication_authorized": False,
        "base_bytes": base,
        "budget_bytes": budget,
        "requested_events": len(ids),
        "measured_events": rows,
        "absent_events": absent,
        "blocked_events": blocked,
        "all_measured_bytes": full["bytes"],
        **plan,
        "selection_policy": "Explicit priorities, then newest first; whole races",
        "coverage_note": (
            "Validated available files, not proof of complete provider coverage"
        ),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--start", type=int, default=2023)
    parser.add_argument("--end", type=int, default=2026)
    parser.add_argument("--budget-mb", type=int, default=250)
    parser.add_argument("--prefer", action="append", default=[])
    args = parser.parse_args()
    if (
        not 1950 <= args.start <= args.end <= 2100
        or not 1 <= args.budget_mb <= 500
        or len(set(args.prefer)) != len(args.prefer)
        or any(not EVENT.fullmatch(e) for e in args.prefer)
    ):
        parser.error("Invalid years, budget or preferred events")
    report = measure(
        ROOT / "frontend/dist",
        ROOT / "frontend/telemetry-packed",
        ROOT / ".review/storage-plan-preview",
        args.budget_mb * 1_000_000,
        args.start,
        args.end,
        args.prefer,
        lambda event, status: print(event, status, file=sys.stderr, flush=True),
    )
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
