"""Read-only, bounded provider evidence for targeted historical recovery."""

import argparse
import hashlib
import json
import re
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import requests

from pipeline.v2.providers import (
    JOLPICA,
    OPENF1,
    integer,
    normalize_country,
    race_date,
)
from pipeline.v2.recovery_plan import reconcile
from pipeline.v2.telemetry import timestamp

ROOT = Path(__file__).resolve().parents[2]


def fingerprint(value):
    encoded = json.dumps(value, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(encoded.encode()).hexdigest()


def classify(summary, race, sessions, roster_for):
    """Propose numbers only when date, country, classification and roster agree."""
    event = summary["event"]
    if (int(race["season"]), int(race["round"])) != (
        event["season"],
        event["round_number"],
    ):
        raise ValueError("Classification belongs to another race")
    start = race_date(race)
    country = normalize_country(race["Circuit"]["Location"]["country"])
    if start is None or not country:
        raise ValueError("Missing classification date or country")
    if not isinstance(sessions, list):
        raise ValueError("Invalid provider session listing")
    expected_start = event.get("session_date")
    candidates = []
    for row in sessions:
        if (
            row.get("session_name") != "Race"
            or row.get("is_cancelled")
            or int(row["year"]) != event["season"]
        ):
            continue
        observed = timestamp(row["date_start"])
        delta = abs(observed - start)
        if delta > timedelta(hours=36):
            continue
        key = row["session_key"]
        if type(key) is not int or key <= 0:
            raise ValueError("Invalid session key")
        candidates.append(
            dict(
                session_key=key,
                date_start=row["date_start"],
                country=row.get("country_name"),
                location=row.get("location"),
                meeting_key=row.get("meeting_key"),
                delta_seconds=delta.total_seconds(),
                strict_match=delta <= timedelta(hours=2)
                and normalize_country(row.get("country_name")) == country,
            )
        )
    report = dict(
        event=event["event_id"],
        race_digest=event["digest"],
        snapshot_start=expected_start,
        classification_start=start.isoformat(),
        classification_country=country,
        classification_sha256=fingerprint(race),
        classification_source="Jolpica race results",
        session_source="OpenF1 sessions",
        candidates=candidates,
        acquisition_authorized=False,
    )
    if not expected_start or timestamp(expected_start) != start:
        return report | {"status": "snapshot-date-conflict"}
    matches = [row for row in candidates if row["strict_match"]]
    if len(matches) != 1:
        return report | {"status": "session-conflict"}
    key = matches[0]["session_key"]
    # Check classification independently before requesting a provider roster.
    try:
        for row in race["Results"]:
            entry_number = integer(row["number"])
            if entry_number is None or entry_number < 1:
                raise ValueError("Invalid race entry number")
            integer(row["position"])
        reconcile(summary, race)
        roster = roster_for(key)
        if not isinstance(roster, list) or len(roster) != len(summary["results"]):
            raise ValueError("Provider roster size differs from classification")
        corrections = reconcile(summary, race, key, roster)
    except (RuntimeError, requests.RequestException) as exc:
        return report | dict(status="provider-unavailable", reason=str(exc))
    except (ValueError, KeyError, TypeError) as exc:
        return report | dict(status="identity-conflict", reason=str(exc))
    numbers = {row["driver_code"]: row["driver_number"] for row in summary["results"]}
    for code, correction in corrections.items():
        numbers[code] = correction["race"]
    return report | dict(
        status="corroborated",
        session_key=key,
        corrections=corrections,
        roster_sha256=fingerprint(roster),
        session_numbers=numbers,
        classification_entries=[
            dict(
                code=row["Driver"]["code"],
                number=int(row["number"]),
                position=int(row["position"]),
            )
            for row in race["Results"]
        ],
        roster_entries=[
            {k: row[k] for k in ("session_key", "driver_number", "name_acronym")}
            for row in roster
        ],
    )


class BoundedHTTP:
    """Sequential metadata requests, no retries, no credentials, no redirects."""

    def __init__(self, client, budget=12):
        self.client = client
        self.budget = budget
        self.attempts = 0
        self.last = None
        self.stopped = False

    def __call__(self, url, params):
        if self.stopped or self.attempts >= self.budget:
            raise RuntimeError("Metadata request budget exhausted or stopped")
        if self.last is not None:
            time.sleep(max(0, 2.1 - (time.monotonic() - self.last)))
        self.last = time.monotonic()
        self.attempts += 1
        try:
            with self.client.get(
                url, params=params, timeout=(5, 25), allow_redirects=False, stream=True
            ) as response:
                if response.status_code != 200:
                    raise RuntimeError(f"Provider HTTP {response.status_code}")
                data = bytearray()
                for chunk in response.iter_content(65536):
                    data.extend(chunk)
                    if len(data) > 2_000_000:
                        raise ValueError("Oversized metadata response")
                return json.loads(data)
        except (requests.RequestException, ValueError, RuntimeError):
            self.stopped = True
            raise


def gather(summary, http, session_cache):
    event = summary["event"]
    season, rnd = event["season"], event["round_number"]
    response = http(f"{JOLPICA}/{season}/{rnd}/results/", {"limit": 100})
    table = response["MRData"]
    races = table["RaceTable"]["Races"]
    if len(races) != 1 or int(table["total"]) != len(races[0]["Results"]):
        raise ValueError("Classification missing or paginated")
    if season not in session_cache:
        session_cache[season] = http(
            f"{OPENF1}/sessions", {"year": season, "session_name": "Race"}
        )
    return classify(
        summary,
        races[0],
        session_cache[season],
        lambda key: http(f"{OPENF1}/drivers", {"session_key": key}),
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--event", action="append", required=True)
    parser.add_argument("--live", action="store_true")
    parser.add_argument("--acquisition-idle", action="store_true")
    args = parser.parse_args()
    if not 1 <= len(args.event) <= 4 or len(set(args.event)) != len(args.event):
        parser.error("Select one to four distinct events")
    if not all(re.fullmatch(r"\d{4}-\d{2,3}-race", e) for e in args.event):
        parser.error("Invalid event identifier")
    if args.live and not args.acquisition_idle:
        parser.error("Confirm all acquisition processes are stopped before live reads")
    from pipeline.v2.archive_audit import check_snapshot
    from pipeline.v2.capabilities import public_events
    from pipeline.v2.static_delivery import safe_read

    root = ROOT / "frontend/public/data"
    manifest, events, *_ = check_snapshot(root)
    if not set(args.event) <= set(public_events(events)):
        parser.error("Select only races in the current advanced season window")
    summaries = []
    for event_id in args.event:
        name = f"races/{event_id}/summary.json"
        payload = safe_read(root / name, root)
        if hashlib.sha256(payload).hexdigest() != manifest["files"][name]["sha256"]:
            raise ValueError("Snapshot changed during inspection")
        summaries.append(json.loads(payload))
    output = dict(
        snapshot=manifest["snapshot_id"],
        inspected_at=datetime.now(timezone.utc).isoformat(),
        live=args.live,
        acquisition_authorized=False,
        events=[],
    )
    if not args.live:
        output["events"] = [
            dict(event=s["event"]["event_id"], status="preview") for s in summaries
        ]
    else:
        with requests.Session() as client:
            client.trust_env = False
            http = BoundedHTTP(client)
            cache = {}
            for summary in summaries:
                if http.stopped:
                    output["events"].append(
                        dict(
                            event=summary["event"]["event_id"],
                            status="not-attempted",
                            reason="Previous provider request failed",
                        )
                    )
                    continue
                try:
                    output["events"].append(gather(summary, http, cache))
                except (
                    ValueError,
                    KeyError,
                    TypeError,
                    RuntimeError,
                    requests.RequestException,
                ) as exc:
                    output["events"].append(
                        dict(
                            event=summary["event"]["event_id"],
                            status="blocked",
                            reason=str(exc),
                        )
                    )
            output["http_attempts"] = http.attempts
    print(json.dumps(output, indent=2))
    return int(
        args.live
        and (
            len(output["events"]) != len(summaries)
            or any(row["status"] != "corroborated" for row in output["events"])
        )
    )


if __name__ == "__main__":
    raise SystemExit(main())
