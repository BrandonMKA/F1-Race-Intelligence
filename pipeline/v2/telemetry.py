"""Acquire bounded, observed OpenF1 lap telemetry for local development only."""

import argparse
import json
import math
import os
import re
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import quote

FIELDS = {
    "speed": (0, 500),
    "throttle": (0, 100),
    "brake": (0, 100),
    "n_gear": (0, 8),
    "rpm": (0, 25000),
}
ROOT = Path(__file__).resolve().parents[2]
LIMIT = 65_000_000


def timestamp(value):
    value = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if value.tzinfo is None:
        raise ValueError("Timestamp must include timezone")
    return value


def number(value, bounds):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return value if math.isfinite(value) and bounds[0] <= value <= bounds[1] else None


def samples(rows, session, driver, start, duration):
    if not isinstance(rows, list) or len(rows) > 20000:
        raise ValueError("Invalid or oversized telemetry response")
    out = {}
    for row in rows:
        if row.get("session_key") != session or row.get("driver_number") != driver:
            raise ValueError("Telemetry identity mismatch")
        elapsed = (timestamp(row["date"]) - start).total_seconds()
        if not 0 <= elapsed <= duration:
            continue
        record = {"t": round(elapsed, 3)}
        record.update(
            {key: number(row.get(key), bounds) for key, bounds in FIELDS.items()}
        )
        if record["t"] in out and out[record["t"]] != record:
            raise ValueError("Conflicting duplicate sample")
        out[record["t"]] = record
    if not out or not any(r["speed"] is not None for r in out.values()):
        raise ValueError("No observed speed samples")
    return [out[t] for t in sorted(out)]


def resolve_driver(drivers, session, result):
    """Resolve exactly one session-specific roster identity; never guess a number."""
    if not isinstance(drivers, list) or not all(isinstance(d, dict) for d in drivers):
        raise ValueError("Invalid OpenF1 driver roster")
    driver = int(result["driver_number"])
    code = str(result["driver_code"]).strip().upper()
    by_number = [d for d in drivers if str(d.get("driver_number")) == str(driver)]
    by_code = [
        d for d in drivers if str(d.get("name_acronym", "")).strip().upper() == code
    ]
    if (
        len(by_number) != 1
        or len(by_code) != 1
        or by_number[0] != by_code[0]
        or str(by_number[0].get("session_key")) != str(session)
    ):
        candidates = [
            (d.get("driver_number"), d.get("name_acronym"), d.get("session_key"))
            for d in drivers
            if d in by_number or d in by_code
        ]
        raise ValueError(
            f"OpenF1 driver identity mismatch: expected session={session}, "
            f"number={driver}, code={code}; matching candidates={candidates}; "
            f"roster rows={len(drivers)}"
        )
    return driver


def zero_lap_entry(race, result):
    """Corroborate a zero-completed-lap entry with the live classification.

    A zero-lap classification says nothing about observed location samples.
    """
    rows = race.get("Results", [])
    if not isinstance(rows, list):
        return False
    code = result.get("driver_code")
    number = result.get("driver_number")
    matches = [r for r in rows if r.get("Driver", {}).get("code") == code]
    if len(matches) != 1 or type(number) is not int:
        return False
    row = matches[0]
    if sum(str(r.get("number")) == str(number) for r in rows) != 1:
        return False
    status = str(row.get("status") or "").strip().casefold()
    return (
        str(row.get("number")) == str(number)
        and str(row.get("position")) == str(result.get("finish_position"))
        and str(row.get("laps")) == "0"
        and bool(status)
        and status != "finished"
        and not status.startswith("+")
        and status == str(result.get("status") or "").strip().casefold()
    )


def discover(event, result, http):
    from pipeline.v2.providers import (
        JOLPICA,
        OPENF1,
        ProviderUnavailable,
        match_session,
    )

    season, rnd = event["season"], event["round_number"]
    response = http(f"{JOLPICA}/{season}/{rnd}/results/", {"limit": 100})
    races = response["MRData"]["RaceTable"]["Races"]
    if len(races) != 1:
        raise ValueError("No unique Jolpica race")
    race = races[0]
    if (int(race["season"]), int(race["round"])) != (season, rnd):
        raise ValueError("Race identity mismatch")
    date = timestamp(f'{race["date"]}T{race["time"]}')
    country = race["Circuit"]["Location"]["country"]
    from pipeline.v2.reviewed_sessions import (
        REVIEWED,
        expected_session,
        reviewed_session,
    )

    if event.get("digest") in REVIEWED:
        sessions = http(f"{OPENF1}/sessions", {"year": season, "session_name": "Race"})
        session = reviewed_session(
            event,
            race,
            sessions,
            lambda key: http(f"{OPENF1}/drivers", {"session_key": key}),
        )
        (entry,) = [
            r for r in race["Results"] if r["Driver"]["code"] == result["driver_code"]
        ]
        if (
            int(entry["number"]) != result["driver_number"]
            or int(entry["position"]) != result["finish_position"]
        ):
            raise ValueError("Reviewed result changed")
    else:
        session = match_session(
            {
                "season": season,
                "session_date": date,
                "source_detail": {"country": country},
            },
            http,
        )
    if expected_session(event) not in (None, session):
        raise ValueError("Session differs from reviewed roster")
    drivers = http(f"{OPENF1}/drivers", {"session_key": session})
    driver = resolve_driver(drivers, session, result)
    filters = {"session_key": session, "driver_number": driver}
    try:
        laps = http(f"{OPENF1}/laps", filters)
    except ProviderUnavailable as exc:
        # Only a lap-endpoint 404 for a corroborated zero-lap entry is allowed.
        # Roster/session failures and location failures remain hard failures.
        if str(exc) != "HTTP 404" or not zero_lap_entry(race, result):
            raise
        laps = []
    available = {}
    if not isinstance(laps, list):
        raise ValueError("Invalid lap roster")
    for row in laps:
        if any(row.get(k) != v for k, v in filters.items()):
            raise ValueError("Lap identity mismatch")
        lap = row.get("lap_number")
        if type(lap) is not int or not 1 <= lap <= 300 or lap in available:
            raise ValueError("Invalid or duplicate lap number")
        available[lap] = row
    return session, driver, available


def eligible(rows):
    return sorted(
        lap
        for lap, row in rows.items()
        if number(row.get("lap_duration"), (1, 300)) is not None
        and row.get("date_start")
    )


def acquire(event, result, lap, http, discovery=None):
    from pipeline.v2.providers import OPENF1

    session, driver, available = discovery or discover(event, result, http)
    if lap not in eligible(available):
        raise ValueError(
            f"Lap {lap} unavailable for {result['driver_code']}; "
            f"eligible laps: {eligible(available)}"
        )
    filters = {"session_key": session, "driver_number": driver}
    row = available[lap]
    start = timestamp(row["date_start"])
    duration = number(row.get("lap_duration"), (1, 300))
    if duration is None:
        raise ValueError("Lap duration missing or outside bounded acquisition window")
    end = start + timedelta(seconds=duration)
    # OpenF1 documents comparison operators in the raw query string.
    url = (
        f"{OPENF1}/car_data?date>={quote(start.isoformat(), safe='')}"
        f"&date<={quote(end.isoformat(), safe='')}"
    )
    rows = http(url, filters)
    return {
        "schema_version": 1,
        "event_id": event["event_id"],
        "race_digest": event["digest"],
        "driver_code": result["driver_code"],
        "driver_number": driver,
        "lap": lap,
        "session_key": session,
        "source": "OpenF1 car_data",
        "duration": duration,
        "fetched_at": datetime.now(timezone.utc).isoformat(),
        "samples": samples(rows, session, driver, start, duration),
    }


def save(record, root):
    path = root / record["event_id"] / f'{record["driver_code"]}-{record["lap"]}.json'
    data = json.dumps(record, separators=(",", ":"), allow_nan=False).encode()
    total = sum(p.stat().st_size for p in root.rglob("*.json"))
    if total - (path.stat().st_size if path.exists() else 0) + len(data) > LIMIT:
        raise ValueError("Local telemetry budget exceeded")
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as tmp:
        tmp.write(data)
        name = tmp.name
    try:
        os.replace(name, path)
    finally:
        Path(name).unlink(missing_ok=True)
    return path


def cached(path, event, result, lap):
    try:
        r = json.loads(path.read_text())
        if (
            r["schema_version"] != 1
            or r["event_id"] != event["event_id"]
            or r["race_digest"] != event["digest"]
            or r["driver_code"] != result["driver_code"]
            or r["driver_number"] != int(result["driver_number"])
            or r["lap"] != lap
            or number(r["duration"], (1, 300)) is None
        ):
            return False
        previous = -1
        for sample in r["samples"]:
            t = number(sample["t"], (0, r["duration"]))
            if t is None or t <= previous:
                return False
            previous = t
            if any(
                sample[k] is not None and number(sample[k], bounds) is None
                for k, bounds in FIELDS.items()
            ):
                return False
        return any(p["speed"] is not None for p in r["samples"])
    except (OSError, ValueError, KeyError, TypeError):
        return False


def main():
    from pipeline.v2.providers import ProviderUnavailable, get_json
    from pipeline.v2.publish import verify

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--event", required=True)
    parser.add_argument("--driver", required=True, action="append")
    parser.add_argument("--lap", type=int, action="append", default=[])
    parser.add_argument("--discover", action="store_true")
    parser.add_argument("--force", action="store_true")
    args = parser.parse_args()
    codes = list(dict.fromkeys(args.driver))
    laps = sorted(set(args.lap))
    if (
        not re.fullmatch(r"\d{4}-\d{2,3}-race", args.event)
        or not all(re.fullmatch(r"[A-Z0-9]{3}", c) for c in codes)
        or not all(1 <= lap <= 300 for lap in laps)
        or len(codes) > 4
        or len(codes) * len(laps) > 16
        or not (args.discover or laps)
    ):
        parser.error("Invalid selection; maximum four drivers and 16 traces")
    data = ROOT / "frontend/public/data"
    root = ROOT / "frontend/telemetry-local"
    try:
        verify(data)
        summary = json.loads((data / "races" / args.event / "summary.json").read_text())
        event = summary["event"]
        if event["event_id"] != args.event:
            raise ValueError("Snapshot race mismatch")
        results = {r["driver_code"]: r for r in summary["results"]}
        if any(code not in results for code in codes):
            raise ValueError("Driver not in archived classification")
    except (OSError, ValueError, KeyError) as exc:
        parser.exit(1, f"Snapshot unavailable: {exc}\n")
    failed = False
    common = None
    for code in codes:
        result = results[code]
        try:
            needed = []
            for lap in laps:
                path = root / args.event / f"{code}-{lap}.json"
                if not args.force and cached(path, event, result, lap):
                    print(f"Reused {path}")
                else:
                    needed.append(lap)
            if not needed and not args.discover:
                continue
            discovery = discover(event, result, get_json)
            session, driver, rows = discovery
            available = eligible(rows)
            common = set(available) if common is None else common & set(available)
            print(f"{code}: recorded={sorted(rows)}; eligible={available}")
            # Separate metadata from trace files; still local and budget checked.
            meta = {
                "schema_version": 1,
                "event_id": args.event,
                "race_digest": event["digest"],
                "driver_code": code,
                "driver_number": driver,
                "session_key": session,
                "lap": "availability",
                "eligible": available,
                "recorded": sorted(rows),
                "fetched_at": datetime.now(timezone.utc).isoformat(),
            }
            save(meta, root)
            for lap in needed:
                try:
                    record = acquire(event, result, lap, get_json, discovery)
                    path = save(record, root)
                    print(f"Saved {len(record['samples'])} observed samples: {path}")
                except (ProviderUnavailable, ValueError) as exc:
                    failed = True
                    print(f"{code} lap {lap}: {exc}")
        except (ProviderUnavailable, ValueError) as exc:
            failed = True
            print(f"{code}: discovery failed: {exc}")
    if common is not None and args.discover and not failed:
        print(f"Common eligible laps: {sorted(common)}")
    if failed:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
