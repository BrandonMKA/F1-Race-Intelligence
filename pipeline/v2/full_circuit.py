"""Acquire observed race location windows into compressed local partitions."""

import argparse
import gzip
import json
import re
from datetime import timedelta
from urllib.parse import quote

from pipeline.v2 import telemetry as t
from pipeline.v2.circuit import locations
from pipeline.v2.full_telemetry import atomic, encode

WINDOW = 300


def packed(value):
    return gzip.compress(encode(value), mtime=0)


def bounds(discoveries):
    starts, ends = [], []
    for _, _, rows in discoveries:
        for row in rows.values():
            if not row.get("date_start"):
                continue
            start = t.timestamp(row["date_start"])
            starts.append(start)
            duration = t.number(row.get("lap_duration"), (1, 300))
            ends.append(start + timedelta(seconds=duration or 0))
    if not starts or not 0 < (max(ends) - min(starts)).total_seconds() <= 21600:
        raise ValueError("No bounded recorded race timeline")
    return min(starts), max(ends)


def partition(identity, points):
    return dict(identity, columns={k: [p[k] for p in points] for k in ("t", "x", "y")})


def valid_partition(value, identity):
    if any(value.get(k) != v for k, v in identity.items()):
        return False
    columns = value.get("columns", {})
    if set(columns) != {"t", "x", "y"}:
        return False
    if any(not isinstance(v, list) for v in columns.values()):
        return False
    if len({len(v) for v in columns.values()}) != 1 or len(columns["t"]) > 20000:
        return False
    previous = -1
    for elapsed, x, y in zip(columns["t"], columns["x"], columns["y"], strict=True):
        if (
            t.number(elapsed, (0, identity["duration"])) is None
            or elapsed <= previous
            or t.number(x, (-1e7, 1e7)) is None
            or t.number(y, (-1e7, 1e7)) is None
            or (x == y == 0)
        ):
            return False
        previous = elapsed
    return True


def read_partition(path, identity):
    try:
        value = json.loads(gzip.decompress(path.read_bytes()))
        return value if valid_partition(value, identity) else None
    except (OSError, EOFError, ValueError, TypeError, KeyError):
        return None


def reference_timeline(event, folder, session):
    """Use the existing archive clock, including its last partial window."""
    path = folder / "circuit-manifest.pack"
    if not path.exists():
        if any(folder.glob("circuit-*.pack")):
            raise ValueError("Existing circuit partitions lack a reference manifest")
        return None
    if path.is_symlink() or folder.is_symlink():
        raise ValueError("Unsafe reference manifest")
    value = json.loads(gzip.decompress(path.read_bytes()))
    if (
        value["schema_version"] != 1
        or value["event_id"] != event["event_id"]
        or value["race_digest"] != event["digest"]
        or value["session_key"] != session
        or value["window"] != WINDOW
        or t.number(value["duration"], (0.001, 21600)) is None
    ):
        raise ValueError("Reference circuit identity or timeline mismatch")
    start = t.timestamp(value["start"])
    if start.isoformat() != value["start"]:
        raise ValueError("Noncanonical reference clock")
    duration = value["duration"]
    for index, window in enumerate(value["windows"]):
        offset = index * WINDOW
        if (
            offset >= duration
            or window["index"] != index
            or window["offset"] != offset
            or window["duration"] != min(WINDOW, duration - offset)
        ):
            raise ValueError("Invalid reference window")
    return start, duration


def preserve_partition(reference, target, identity, root, limit):
    """Restore original bytes into the private candidate, not the active archive."""
    if reference.is_symlink() or target.is_symlink():
        raise ValueError("Unsafe circuit partition path")
    if not reference.exists():
        return None
    value = read_partition(reference, identity)
    if value is None:
        raise ValueError(f"Existing reference partition is invalid: {reference.name}")
    payload = reference.read_bytes()
    if not target.exists() or target.read_bytes() != payload:
        atomic(target, payload, root, limit)
    return value


def fetch_locations(http, session, driver, start, duration):
    """Use bounded smaller queries only when a broad location query fails."""
    from pipeline.v2.providers import OPENF1, ProviderUnavailable

    def fetch(a, length):
        b = a + timedelta(seconds=length)
        url = (
            f"{OPENF1}/location?date>={quote(a.isoformat(), safe='')}"
            f"&date<={quote(b.isoformat(), safe='')}"
        )
        return locations(
            http(url, {"session_key": session, "driver_number": driver}),
            session,
            driver,
            a,
            length,
        )

    try:
        return fetch(start, duration)
    except ProviderUnavailable as exc:
        # Never retry rate limits, authorization, outages or network failures.
        if str(exc) != "HTTP 404" or duration <= 60:
            raise
    merged = {}
    for offset in range(0, int(duration) + 1, 60):
        length = min(60, duration - offset)
        if length <= 0:
            break
        for point in fetch(start + timedelta(seconds=offset), length):
            elapsed = round(point["t"] + offset, 3)
            row = dict(point, t=elapsed)
            if elapsed in merged and merged[elapsed] != row:
                raise ValueError("Conflicting location sample across subwindows")
            merged[elapsed] = row
    return [merged[key] for key in sorted(merged)]


def acquire(event, results, http, root, limit, reference=None):
    from pipeline.v2.providers import ProviderUnavailable

    found, errors = {}, {}
    for result in results:
        code = result["driver_code"]
        if not re.fullmatch(r"[A-Z0-9]{3}", code):
            raise ValueError("Invalid driver code")
        try:
            found[code] = t.discover(event, result, http)
        except (ProviderUnavailable, ValueError, KeyError) as exc:
            errors[code] = str(exc)
    if not found or len({v[0] for v in found.values()}) != 1:
        raise ValueError("No unique location session")
    clock = (
        reference_timeline(event, reference, next(iter(found.values()))[0])
        if reference is not None
        else None
    )
    if clock is None:
        start, end = bounds(found.values())
        duration = (end - start).total_seconds()
    else:
        start, duration = clock
    folder = root / event["event_id"]
    base = dict(
        schema_version=1,
        event_id=event["event_id"],
        race_digest=event["digest"],
        session_key=next(iter(found.values()))[0],
        start=start.isoformat(),
    )
    manifest = dict(
        base,
        duration=duration,
        window=WINDOW,
        drivers=sorted(found),
        errors=errors,
        windows=[],
        bounds=None,
    )
    extrema = [float("inf"), float("inf"), -float("inf"), -float("inf")]
    for index, offset in enumerate(range(0, int(duration) + 1, WINDOW)):
        length = min(WINDOW, duration - offset)
        if length <= 0:
            break
        a = start + timedelta(seconds=offset)
        entry = dict(
            index=index, offset=offset, duration=length, ready=[], empty=[], failed={}
        )
        for code, (session, driver, _) in found.items():
            identity = dict(
                base,
                code=code,
                driver_number=driver,
                index=index,
                offset=offset,
                duration=length,
            )
            path = folder / f"circuit-{index}-{code}.pack"
            try:
                value = (
                    preserve_partition(
                        reference / path.name, path, identity, root, limit
                    )
                    if reference is not None
                    else None
                )
                if value is None:
                    value = read_partition(path, identity)
                if value is None:
                    value = partition(
                        identity, fetch_locations(http, session, driver, a, length)
                    )
                    if not valid_partition(value, identity):
                        raise ValueError("Invalid location partition")
                    atomic(path, packed(value), root, limit)
                c = value["columns"]
                if c["t"]:
                    entry["ready"].append(code)
                    extrema = [
                        min(extrema[0], min(c["x"])),
                        min(extrema[1], min(c["y"])),
                        max(extrema[2], max(c["x"])),
                        max(extrema[3], max(c["y"])),
                    ]
                else:
                    entry["empty"].append(code)
            except (ProviderUnavailable, ValueError, KeyError) as exc:
                entry["failed"][code] = str(exc)
        manifest["windows"].append(entry)
        if extrema[0] != float("inf"):
            manifest["bounds"] = extrema
        atomic(folder / "circuit-manifest.pack", packed(manifest), root, limit)
        print(
            event["event_id"], index, len(entry["ready"]), "driver traces", flush=True
        )
    return not errors and all(not w["failed"] for w in manifest["windows"])


def main():
    from pipeline.v2.providers import ProviderUnavailable, get_json
    from pipeline.v2.publish import verify

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--event", required=True)
    parser.add_argument("--budget-mb", type=int, default=500)
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    if not re.fullmatch(r"\d{4}-\d{2,3}-race", args.event) or args.budget_mb <= 0:
        parser.error("Invalid event or budget")
    data = t.ROOT / "frontend/public/data"
    verify(data)
    summary = json.loads((data / "races" / args.event / "summary.json").read_text())
    if summary["event"]["event_id"] != args.event:
        parser.error("Event identity mismatch")
    print(args.event, len(summary["results"]), "classified drivers; local only")
    if not args.apply:
        return
    try:
        complete = acquire(
            summary["event"],
            summary["results"],
            get_json,
            t.ROOT / "frontend/telemetry-packed",
            args.budget_mb * 1000000,
        )
    except (ValueError, RuntimeError, OSError, ProviderUnavailable) as exc:
        parser.exit(1, f"Acquisition stopped: {exc}\n")
    if not complete:
        parser.exit(1, "Some requests failed; rerun to resume.\n")


if __name__ == "__main__":
    main()
