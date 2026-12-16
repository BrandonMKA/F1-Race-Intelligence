"""Snapshot-bound delivery policy. Only classified races can move the window."""

import json


def window(events):
    seasons = set()
    for event in events:
        year = event["season"]
        count = event["result_count"]
        if (
            type(year) is not int
            or not 1950 <= year <= 2200
            or event["session_name"] != "Race"
            or event["event_id"] != f"{year}-{event['round_number']:02d}-race"
            or type(count) is not int
            or count < 0
        ):
            raise ValueError("Invalid race metadata")
        if count:
            seasons.add(year)
    if not seasons:
        raise ValueError("No completed races")
    latest = max(seasons)
    return [latest - 1, latest]


def public_events(events):
    seasons = window(events)
    return sorted(
        e["event_id"] for e in events if e["result_count"] and e["season"] in seasons
    )


def historical_events(events):
    """Completed races older than the advanced window, still public as analytics."""
    oldest = window(events)[0]
    return sorted(
        e["event_id"] for e in events if e["result_count"] and e["season"] < oldest
    )


def coverage_counts(events):
    return {
        e["event_id"]: {
            "results": e["result_count"],
            "laps": e["lap_count"],
            **e["coverage"],
        }
        for e in events
    }


def check_history(before, after):
    for key, fields in before.items():
        if any(after.get(key, {}).get(k, -1) < n for k, n in fields.items()):
            raise ValueError(f"Historical analytics regression in {key}")


def delivery_bytes(snapshot, profile, seasons, tracks, telemetry, compact=False):
    # Extend only the served manifest. Source files and snapshot identity stay intact.
    payload = dict(
        version=1,
        snapshot_id=snapshot,
        profile=profile,
        seasons=seasons,
        replay=tracks,
        telemetry=telemetry,
    )
    if compact:
        payload["laps"] = "gzip-v1"
    return b',"delivery":' + json.dumps(payload, separators=(",", ":")).encode()


def verify_model(path, snapshot):
    if path.is_symlink():
        raise ValueError("Unsafe research model path")
    if path.exists() and json.loads(path.read_bytes()).get("snapshot") != snapshot:
        raise ValueError("Research model snapshot mismatch")
