"""Resumable full-race telemetry acquisition; local use only."""

import argparse
import gzip
import json
import os
import re
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import quote

from pipeline.v2 import telemetry as t


def windows(rows, laps, seconds=480):
    """Group complete laps into bounded time windows, including only needed laps."""
    group = []
    for lap in sorted(laps, key=lambda n: t.timestamp(rows[n]["date_start"])):
        start = t.timestamp(rows[lap]["date_start"])
        end = start + timedelta(seconds=rows[lap]["lap_duration"])
        if (
            group
            and (max(end, max(x[2] for x in group)) - group[0][1]).total_seconds()
            > seconds
        ):
            yield group
            group = []
        group.append((lap, start, end))
    if group:
        yield group


def compact(samples, hz):
    """Keep first/last samples per time bin and observed brake/gear transitions."""
    selected = {0, len(samples) - 1}
    previous = None
    for i, row in enumerate(samples):
        bucket = int(row["t"] * hz)
        if previous is None or bucket != previous:
            selected.update((max(0, i - 1), i))
        if i and any(row[k] != samples[i - 1][k] for k in ("brake", "n_gear")):
            selected.update((i - 1, i))
        previous = bucket
    return [samples[i] for i in sorted(selected)]


def encode(record):
    return json.dumps(record, separators=(",", ":"), allow_nan=False).encode()


def atomic(path, payload, root, limit):
    total = sum(p.stat().st_size for p in root.rglob("*") if p.is_file())
    if total - (path.stat().st_size if path.exists() else 0) + len(payload) > limit:
        raise RuntimeError(
            f"Local storage limit reached: {root}; resume with a larger explicit budget"
        )
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as tmp:
        tmp.write(payload)
        name = tmp.name
    try:
        os.replace(name, path)
    finally:
        Path(name).unlink(missing_ok=True)


def read_archive(path, event, result, lap, session):
    try:
        with gzip.open(path, "rt") as stream:
            record = json.load(stream)
        if (
            record["schema_version"],
            record["event_id"],
            record["race_digest"],
            record["driver_code"],
            record["driver_number"],
            record["lap"],
            record["session_key"],
        ) != (
            1,
            event["event_id"],
            event["digest"],
            result["driver_code"],
            int(result["driver_number"]),
            lap,
            session,
        ):
            return None
        duration = t.number(record["duration"], (1, 300))
        if duration is None:
            return None
        prev = -1
        for row in record["samples"]:
            elapsed = t.number(row["t"], (0, duration))
            if (
                elapsed is None
                or elapsed <= prev
                or any(
                    row[k] is not None and t.number(row[k], bounds) is None
                    for k, bounds in t.FIELDS.items()
                )
            ):
                return None
            prev = elapsed
        return (
            record if any(s["speed"] is not None for s in record["samples"]) else None
        )
    except (OSError, EOFError, ValueError, KeyError, TypeError):
        return None


def run_driver(
    event, result, http, archive, browser, archive_limit, browser_limit, hz, report
):
    from pipeline.v2.providers import OPENF1, ProviderUnavailable

    session, driver, rows = t.discover(event, result, http)
    code = result["driver_code"]
    eligible = t.eligible(rows)
    report.update(recorded=sorted(rows), eligible=eligible, ready=[], failed={})
    meta = dict(
        schema_version=1,
        event_id=event["event_id"],
        race_digest=event["digest"],
        driver_code=code,
        driver_number=driver,
        session_key=session,
        lap="availability",
        eligible=eligible,
        recorded=sorted(rows),
        fetched_at=datetime.now(timezone.utc).isoformat(),
    )
    atomic(
        browser / event["event_id"] / f"{code}-availability.json",
        encode(meta),
        browser,
        browser_limit,
    )

    def publish(record):
        lap = record["lap"]
        from pipeline.v2.packed_telemetry import write_packed

        reduced = dict(
            record, samples=compact(record["samples"], hz), display_bin_hz=hz
        )
        write_packed(reduced, browser, browser_limit)
        report["ready"].append(lap)

    needed = []
    for lap in eligible:
        path = archive / event["event_id"] / f"{code}-{lap}.json.gz"
        record = read_archive(path, event, result, lap, session)
        if record is None:
            needed.append(lap)
        else:
            publish(record)
    for group in windows(rows, needed):
        start = group[0][1]
        end = max(x[2] for x in group)
        url = (
            f'{OPENF1}/car_data?date>={quote(start.isoformat(), safe="")}'
            f'&date<={quote(end.isoformat(), safe="")}'
        )
        try:
            raw = http(url, {"session_key": session, "driver_number": driver})
            if not isinstance(raw, list) or len(raw) > 20000:
                raise ValueError("Invalid or oversized window")
            for lap, a, _ in group:
                try:
                    duration = rows[lap]["lap_duration"]
                    record = dict(
                        schema_version=1,
                        event_id=event["event_id"],
                        race_digest=event["digest"],
                        driver_code=code,
                        driver_number=driver,
                        lap=lap,
                        session_key=session,
                        source="OpenF1 car_data",
                        duration=duration,
                        fetched_at=datetime.now(timezone.utc).isoformat(),
                        samples=t.samples(raw, session, driver, a, duration),
                    )
                    atomic(
                        archive / event["event_id"] / f"{code}-{lap}.json.gz",
                        gzip.compress(encode(record), mtime=0),
                        archive,
                        archive_limit,
                    )
                    publish(record)
                except ValueError as exc:
                    report["failed"][str(lap)] = str(exc)
        except (ProviderUnavailable, ValueError) as exc:
            for lap, _, _ in group:
                report["failed"][str(lap)] = str(exc)
    report["ready"].sort()


def main():
    from pipeline.v2.providers import ProviderUnavailable, get_json
    from pipeline.v2.publish import verify

    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--event", action="append", default=[])
    p.add_argument("--season", type=int)
    p.add_argument("--driver", action="append", default=[])
    p.add_argument("--max-races", type=int, default=1)
    p.add_argument("--offset", type=int, default=0)
    p.add_argument("--archive-budget-mb", type=int, default=2000)
    p.add_argument("--browser-budget-mb", type=int, default=65)
    p.add_argument("--hz", type=int, default=2)
    p.add_argument("--apply", action="store_true")
    args = p.parse_args()
    if (
        bool(args.event) == bool(args.season)
        or not 1 <= args.max_races <= 100
        or args.offset < 0
        or not 1 <= args.hz <= 10
        or min(args.archive_budget_mb, args.browser_budget_mb) <= 0
    ):
        p.error("Choose event(s) or season; positive limits required")
    root = t.ROOT
    data = root / "frontend/public/data"
    verify(data)
    paths = sorted((data / "races").glob("*/summary.json"))
    ids = (
        list(dict.fromkeys(args.event))
        if args.event
        else [
            x.parent.name for x in paths if x.parent.name.startswith(f"{args.season}-")
        ]
    )
    if not ids or any(not re.fullmatch(r"\d{4}-\d{2,3}-race", x) for x in ids):
        p.error("No valid events selected")
    ids = ids[args.offset : args.offset + args.max_races]
    print("Selected events:", ids, "drivers:", args.driver or "all classified drivers")
    if not args.apply:
        return
    archive = root / "local-data/full-telemetry"
    browser = root / "frontend/telemetry-packed"
    report = {}
    status = root / "local-data/full-telemetry-report.json"
    failed = False
    try:
        for event_id in ids:
            summary = json.loads(
                (data / "races" / event_id / "summary.json").read_text()
            )
            event = summary["event"]
            if event["event_id"] != event_id:
                raise ValueError("Race identity mismatch")
            results = {r["driver_code"]: r for r in summary["results"]}
            codes = args.driver or sorted(results)
            report[event_id] = {}
            for code in dict.fromkeys(codes):
                if not re.fullmatch(r"[A-Z0-9]{3}", code) or code not in results:
                    raise ValueError(f"Invalid driver {code}")
                item = report[event_id][code] = {}
                try:
                    run_driver(
                        event,
                        results[code],
                        get_json,
                        archive,
                        browser,
                        args.archive_budget_mb * 1000000,
                        args.browser_budget_mb * 1000000,
                        args.hz,
                        item,
                    )
                    failed |= bool(item["failed"])
                    print(
                        event_id,
                        code,
                        len(item["ready"]),
                        "/",
                        len(item["eligible"]),
                        "eligible laps ready",
                        flush=True,
                    )
                except (ProviderUnavailable, ValueError) as exc:
                    item["error"] = str(exc)
                    failed = True
                finally:
                    atomic(
                        status,
                        encode(report),
                        status.parent / "__report_budget__",
                        10_000_000,
                    )
    except RuntimeError as exc:
        print(exc)
        failed = True
    if failed:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
