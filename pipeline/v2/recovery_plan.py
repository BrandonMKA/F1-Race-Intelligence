"""Reconcile cached race numbers without editing source dimensions or downloading."""

import json
import pickletools
import re
import sqlite3
from collections import defaultdict
from pathlib import Path

from pipeline.v2.cache_storage import require_hot
from pipeline.v2.capabilities import public_events
from pipeline.v2.providers import race_date
from pipeline.v2.telemetry import resolve_driver, timestamp

ROOT = Path(__file__).resolve().parents[2]


def cached_results(path):
    """Read only literal response bodies. Never execute cached pickle instructions."""
    if path.is_symlink() or path.parent.is_symlink() or not path.is_file():
        raise ValueError("No safe cache available")
    rows = defaultdict(list)
    db = sqlite3.connect(path.resolve().as_uri() + "?mode=ro&immutable=1", uri=True)
    try:
        for (blob,) in db.execute(
            "SELECT value FROM responses WHERE length(value)<500000 "
            "AND instr(value,'/results.json') AND instr(value,'MRData')"
        ):
            urls, bodies = [], []
            try:
                for _, value, _ in pickletools.genops(blob):
                    if isinstance(value, str) and re.fullmatch(
                        r"https://api\.jolpi\.ca/ergast/f1/\d{4}/\d+/results.json",
                        value,
                    ):
                        urls.append(value)
                    if isinstance(value, bytes) and b'"MRData"' in value:
                        bodies.append(value)
                if len(bodies) != 1 or len(set(urls)) != 1:
                    continue
                races = json.loads(bodies[0])["MRData"]["RaceTable"]["Races"]
                if len(races) != 1:
                    continue
                race = races[0]
                year, rnd = int(race["season"]), int(race["round"])
                if urls[0].endswith(f"/{year}/{rnd}/results.json"):
                    rows[f"{year}-{rnd:02d}-race"].append(race)
            except (ValueError, TypeError, KeyError, IndexError):
                continue
    finally:
        db.close()
    return rows


def reconcile(summary, race, session=None, drivers=None):
    """Cross-check event, classification and race numbers before any correction."""
    event = summary["event"]
    if (
        not event.get("session_date")
        or int(race["season"]) != event["season"]
        or int(race["round"]) != event["round_number"]
        or race_date(race) != timestamp(event["session_date"])
    ):
        raise ValueError("Race identity or UTC start conflict")
    results = summary["results"]
    rows = race["Results"]
    by_code = {r["Driver"]["code"]: r for r in rows}
    numbers = [int(r["number"]) for r in rows]
    if (
        len(rows) != len(results)
        or len(set(numbers)) != len(rows)
        or set(by_code) != {r["driver_code"] for r in results}
        or len(by_code) != len(rows)
        or min(numbers) < 1
    ):
        raise ValueError("Incomplete or ambiguous race roster")
    corrections = {}
    for result in results:
        code = result["driver_code"]
        row = by_code[code]
        number = int(row["number"])
        if result["finish_position"] is not None and result["finish_position"] != int(
            row["position"]
        ):
            raise ValueError("Classification conflict")
        if drivers is not None:
            resolve_driver(drivers, session, dict(result, driver_number=number))
        if number != result["driver_number"]:
            corrections[code] = dict(snapshot=result["driver_number"], race=number)
    return corrections


def plan(root=ROOT):
    from pipeline.v2.archive_audit import check_snapshot
    from pipeline.v2.static_delivery import decode, safe_read

    manifest, events, *_ = check_snapshot(root / "frontend/public/data")
    require_hot(root / "cache")
    cached = cached_results(root / "cache/fastf1_http_cache.sqlite")
    packed = root / "frontend/telemetry-packed"
    selected = public_events(events)
    report = {}
    for key in selected:
        summary = json.loads(
            (root / "frontend/public/data/races" / key / "summary.json").read_bytes()
        )
        folder = packed / key
        if packed.is_symlink() or folder.is_symlink():
            raise ValueError("Unsafe recording folder")
        path = folder / "circuit-manifest.pack"
        entry = {"missing_manifest": not path.exists()}
        if path.exists():
            data = decode(safe_read(path, packed))
            if (
                data["event_id"] != key
                or data["race_digest"] != summary["event"]["digest"]
            ):
                raise ValueError("Stale manifest")
            entry["session"] = data["session_key"]
            entry["roster_errors"] = sorted(data.get("errors", {}))
            entry["failed_partitions"] = [
                [w["index"], code] for w in data["windows"] for code in w["failed"]
            ]
        if len(cached[key]) != 1:
            entry["blocked"] = "No unique cached classification"
        else:
            race = cached[key][0]
            entry["country"] = race["Circuit"]["Location"]["country"]
            entry["result_start"] = (
                race_date(race).isoformat() if race_date(race) else None
            )
            entry["snapshot_start"] = summary["event"]["session_date"]
            try:
                entry["provisional_numbers"] = reconcile(summary, race)
            except (ValueError, KeyError, TypeError) as exc:
                entry["blocked"] = str(exc)
        entry["missing_trace_drivers"] = [
            r["driver_code"]
            for r in summary["results"]
            if not any(folder.glob(r["driver_code"] + "-[0-9]*.pack"))
        ]
        report[key] = entry
    return dict(
        snapshot=manifest["snapshot_id"],
        events=report,
        note="Recheck provider session, roster and identity before acquisition. "
        "No verified records are scheduled for replacement.",
    )


if __name__ == "__main__":
    print(json.dumps(plan(), indent=2))
