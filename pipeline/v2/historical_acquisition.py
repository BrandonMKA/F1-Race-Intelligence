#!/usr/bin/env python3
"""WP 7.8: local-only orchestration of the existing full-race engines."""

import argparse
import gzip
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path


def size(path):
    return sum(p.stat().st_size for p in path.rglob("*") if p.is_file())


def save(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(mode="w", dir=path.parent, delete=False) as f:
        name = f.name
        json.dump(value, f, indent=2)
    try:
        os.replace(name, path)
    finally:
        Path(name).unlink(missing_ok=True)


def inventory(root, start, end, event=None):
    selected = []
    for path in (root / "frontend/public/data/races").glob("*/summary.json"):
        code = path.parent.name
        if not re.fullmatch(r"\d{4}-\d{2,3}-race", code):
            continue
        if not start <= int(code[:4]) <= end or (event and code != event):
            continue
        summary = json.loads(path.read_text())
        if summary["event"]["event_id"] != code:
            raise ValueError(f"Identity mismatch: {path}")
        selected.append((code, summary["event"]["digest"], len(summary["results"])))
    return sorted(
        selected, key=lambda x: tuple(map(int, x[0].split("-")[:2])), reverse=True
    )


def coverage(root, event, digest, count, stage):
    if stage == "telemetry":
        report = json.loads(
            (root / "local-data/full-telemetry-report.json").read_text()
        )[event]
        return {
            "drivers_reported": len(report),
            "drivers_expected": count,
            "eligible": sum(len(r.get("eligible", [])) for r in report.values()),
            "ready": sum(len(r.get("ready", [])) for r in report.values()),
            "drivers_without_eligible": [
                k for k, r in report.items() if not r.get("eligible")
            ],
            "driver_reports": report,
            "ok": len(report) == count
            and any(r.get("ready") for r in report.values())
            and all(
                not r.get("error")
                and not r.get("failed")
                and set(r.get("ready", [])) == set(r.get("eligible", []))
                for r in report.values()
            ),
        }
    path = root / "frontend/telemetry-packed" / event / "circuit-manifest.pack"
    manifest = json.loads(gzip.decompress(path.read_bytes()))
    windows = manifest["windows"]
    expected = __import__("math").ceil(manifest["duration"] / manifest["window"])
    return {
        "drivers_expected": count,
        "drivers_reported": len(manifest["drivers"]),
        "windows": len(windows),
        "expected_windows": expected,
        "empty_driver_windows": sum(len(w["empty"]) for w in windows),
        "ready_driver_windows": sum(len(w["ready"]) for w in windows),
        "manifest": manifest,
        "ok": manifest["race_digest"] == digest
        and manifest["event_id"] == event
        and len(manifest["drivers"]) == count
        and len(windows) == expected
        and bool(manifest["bounds"])
        and not manifest["errors"]
        and all(
            not w["failed"] and set(w["ready"] + w["empty"]) == set(manifest["drivers"])
            for w in windows
        ),
    }


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--start", type=int, default=2023)
    p.add_argument("--end", type=int, default=2026)
    p.add_argument("--event")
    p.add_argument("--archive-budget-mb", type=int, default=5000)
    p.add_argument("--browser-budget-mb", type=int, default=500)
    p.add_argument("--min-free-mb", type=int, default=2000)
    p.add_argument("--continue-on-error", action="store_true")
    p.add_argument("--apply", action="store_true")
    args = p.parse_args()
    root = Path.cwd()
    if (
        not 2023 <= args.start <= args.end
        or min(args.archive_budget_mb, args.browser_budget_mb, args.min_free_mb) <= 0
    ):
        p.error("Invalid season range or storage limits")
    for file in (
        "pipeline/v2/full_telemetry.py",
        "pipeline/v2/full_circuit.py",
        "pipeline/v2/packed_telemetry.py",
        "frontend/public/data/manifest.json",
    ):
        if not (root / file).is_file():
            p.error(f"Missing {file}; run from prepared repository root")
    sys.path.insert(0, str(root))
    from pipeline.v2.publish import verify

    verify(root / "frontend/public/data")
    events = inventory(root, args.start, args.end, args.event)
    if not events:
        p.error("No matching archived events")
    missing = (
        sorted(set(range(args.start, args.end + 1)) - {int(e[0][:4]) for e in events})
        if not args.event
        else []
    )
    if missing:
        print("WARNING: no archived races for seasons", missing)
    archive = root / "local-data/full-telemetry"
    browser = root / "frontend/telemetry-packed"
    legacy = root / "frontend/telemetry-local"
    a_limit, b_limit = (
        args.archive_budget_mb * 1000000,
        args.browser_budget_mb * 1000000,
    )
    reserve = args.min_free_mb * 1000000

    def storage():
        return {
            "archive_bytes": size(archive),
            "packed_bytes": size(browser),
            "legacy_bytes": size(legacy),
            "disk_free_bytes": shutil.disk_usage(root).free,
        }

    def check():
        s = storage()
        if s["archive_bytes"] >= a_limit or s["packed_bytes"] >= b_limit:
            raise RuntimeError(
                "Configured storage cap reached; inspect usage before increasing budget"
            )
        remaining = a_limit - s["archive_bytes"] + b_limit - s["packed_bytes"]
        if s["disk_free_bytes"] < remaining + reserve:
            raise RuntimeError(
                "Insufficient free disk for remaining configured budgets and reserve"
            )

    print("Archived events:", ", ".join(e[0] for e in events))
    print("Storage:", json.dumps(storage(), indent=2))
    print("Only existing snapshot races; no deletion, publication or snapshot rebuild.")
    if not args.apply:
        print("Preview only. Add --apply to acquire.")
        return 0
    report_path = root / "local-data/historical-acquisition.json"
    report = {"events": {}, "missing_seasons": missing, "storage": storage()}
    if report_path.exists():
        previous = json.loads(report_path.read_text())
        report["events"] = previous.get("events", {})
    failed = bool(missing)
    for event, digest, count in events:
        item = report["events"].setdefault(event, {})
        if item.get("digest") != digest:
            item.clear()
        item["digest"] = digest
        for stage, module, flags in (
            (
                "telemetry",
                "full_telemetry",
                [
                    "--archive-budget-mb",
                    str(args.archive_budget_mb),
                    "--browser-budget-mb",
                    str(args.browser_budget_mb),
                ],
            ),
            ("circuit", "full_circuit", ["--budget-mb", str(args.browser_budget_mb)]),
        ):
            check()
            item[stage] = {"status": "running"}
            save(report_path, report)
            cmd = [
                sys.executable,
                "-m",
                "pipeline.v2." + module,
                "--event",
                event,
                *flags,
                "--apply",
            ]
            print("Running:", " ".join(cmd), flush=True)
            rc = subprocess.run(cmd, cwd=root, check=False).returncode
            try:
                result = coverage(root, event, digest, count, stage)
            except (OSError, ValueError, KeyError, TypeError, EOFError) as exc:
                result = {"ok": False, "error": str(exc)}
            result["exit_code"] = rc
            result["status"] = (
                "reported-complete" if rc == 0 and result["ok"] else "incomplete"
            )
            item[stage] = result
            report["storage"] = storage()
            save(report_path, report)
            if result["status"] != "reported-complete":
                failed = True
                print(f"{event} {stage}: incomplete; see {report_path}", flush=True)
                if not args.continue_on_error or rc < 0:
                    return 1
    print("Report:", report_path)
    return int(failed)


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (RuntimeError, OSError, ValueError, KeyboardInterrupt) as exc:
        print(f"Stopped: {exc}", file=sys.stderr)
        raise SystemExit(1) from exc
