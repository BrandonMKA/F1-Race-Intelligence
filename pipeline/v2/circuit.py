"""Acquire a synchronized, selected-lap location window for local review."""

import argparse
import json
import re
from datetime import datetime, timedelta, timezone
from urllib.parse import quote

from pipeline.v2.telemetry import (
    ROOT,
    discover,
    eligible,
    number,
    resolve_driver,
    save,
    timestamp,
)


def locations(rows, session, driver, start, duration):
    if not isinstance(rows, list) or len(rows) > 20000:
        raise ValueError("Invalid location response")
    output = {}
    for row in rows:
        if row.get("session_key") != session or row.get("driver_number") != driver:
            raise ValueError("Location identity mismatch")
        t = round((timestamp(row["date"]) - start).total_seconds(), 3)
        if not 0 <= t <= duration:
            continue
        x, y = (number(row.get(k), (-1e7, 1e7)) for k in ("x", "y"))
        if x is None or y is None or (x == 0 and y == 0):
            continue
        point = {"t": t, "x": x, "y": y}
        if t in output and output[t] != point:
            raise ValueError("Conflicting location sample")
        output[t] = point
    return [output[t] for t in sorted(output)]


def acquire(event, reference, others, lap, http):
    from pipeline.v2.providers import OPENF1, ProviderUnavailable

    session, driver, rows = discover(event, reference, http)
    if lap not in eligible(rows):
        raise ValueError(f"Reference lap unavailable; eligible: {eligible(rows)}")
    start = timestamp(rows[lap]["date_start"])
    duration = rows[lap]["lap_duration"]
    end = start + timedelta(seconds=duration)
    roster = http(f"{OPENF1}/drivers", {"session_key": session})
    url = (
        f"{OPENF1}/location?date>={quote(start.isoformat(), safe='')}"
        f"&date<={quote(end.isoformat(), safe='')}"
    )
    traces = []
    for result in [reference, *others]:
        code = result["driver_code"]
        identity = resolve_driver(roster, session, result)
        try:
            points = locations(
                http(url, {"session_key": session, "driver_number": identity}),
                session,
                identity,
                start,
                duration,
            )
        except ProviderUnavailable as exc:
            if result is reference:
                raise
            print(f"{code}: location unavailable: {exc}")
            points = []
        traces.append({"code": code, "driver_number": identity, "points": points})
    if driver != traces[0]["driver_number"] or len(traces[0]["points"]) < 2:
        raise ValueError("Insufficient reference location coverage")
    return {
        "schema_version": 1,
        "event_id": event["event_id"],
        "race_digest": event["digest"],
        "driver_code": reference["driver_code"],
        "lap": f"circuit-{lap}",
        "reference_lap": lap,
        "session_key": session,
        "start": start.isoformat(),
        "duration": duration,
        "traces": traces,
        "source": "OpenF1 location",
        "fetched_at": datetime.now(timezone.utc).isoformat(),
    }


def main():
    from pipeline.v2.providers import ProviderUnavailable, get_json
    from pipeline.v2.publish import verify

    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--event", required=True)
    p.add_argument("--reference", required=True)
    p.add_argument("--driver", action="append", default=[])
    p.add_argument("--lap", type=int, required=True)
    args = p.parse_args()
    codes = list(dict.fromkeys([args.reference, *args.driver]))
    if (
        not re.fullmatch(r"\d{4}-\d{2,3}-race", args.event)
        or not all(re.fullmatch(r"[A-Z0-9]{3}", c) for c in codes)
        or len(codes) > 4
        or not 1 <= args.lap <= 300
    ):
        p.error("Invalid selection; maximum four drivers")
    data = ROOT / "frontend/public/data"
    try:
        verify(data)
        summary = json.loads((data / "races" / args.event / "summary.json").read_text())
        event = summary["event"]
        if event["event_id"] != args.event:
            raise ValueError("Race identity mismatch")
        results = {r["driver_code"]: r for r in summary["results"]}
        record = acquire(
            event,
            results[codes[0]],
            [results[c] for c in codes[1:]],
            args.lap,
            get_json,
        )
        path = save(record, ROOT / "frontend/telemetry-local")
        print(
            f"Saved {path}; samples: "
            f"{[(t['code'], len(t['points'])) for t in record['traces']]}"
        )
    except (OSError, KeyError, ValueError, ProviderUnavailable) as exc:
        p.exit(1, f"Circuit acquisition failed: {exc}\n")


if __name__ == "__main__":
    main()
