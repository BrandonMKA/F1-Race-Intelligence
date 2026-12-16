"""Bounded, opt-in local telemetry and circuit acquisition from a verified snapshot."""

import argparse
import json
import os
import re
import tempfile
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


class RequestBudgetExceeded(RuntimeError):
    """Stop before making another logical provider request."""


class BoundedHTTP:
    def __init__(self, http, limit):
        self.http = http
        self.limit = limit
        self.calls = 0
        self.cache = {}

    def __call__(self, url, params):
        key = (url, json.dumps(params, sort_keys=True))
        if key not in self.cache:
            if self.calls >= self.limit:
                raise RequestBudgetExceeded("Logical request budget reached")
            self.calls += 1
            self.cache[key] = self.http(url, params)
        return self.cache[key]


def select_events(events, season, limit):
    if not 1 <= limit <= 3:
        raise ValueError("Select between one and three races")
    candidates = [
        e
        for e in events
        if e["season"] >= 2023
        and e["lap_count"] > 0
        and (season is None or e["season"] == season)
    ]
    return sorted(
        candidates, key=lambda e: (e["season"], e["round_number"]), reverse=True
    )[:limit]


def select_pair(available):
    """Pick first pair in classification order with a common complete lap."""
    for i, (first, laps) in enumerate(available):
        for second, other in available[i + 1 :]:
            common = sorted(set(laps) & set(other))
            if common:
                return first, second, min(common, key=lambda n: (abs(n - 5), n))
    return None


def atomic_report(path, report):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as temp:
        temp.write(json.dumps(report, indent=2, allow_nan=False).encode())
        name = temp.name
    try:
        os.replace(name, path)
    finally:
        Path(name).unlink(missing_ok=True)


def run(events, data, root, http, *, with_circuit=False):
    from pipeline.v2 import circuit, telemetry
    from pipeline.v2.providers import ProviderUnavailable

    report = []
    for event in events:
        event_id = event["event_id"]
        if not re.fullmatch(r"\d{4}-\d{2,3}-race", event_id):
            raise ValueError("Invalid event identifier")
        entry = {"event_id": event_id, "status": "incomplete", "traces": []}
        report.append(entry)
        try:
            summary = json.loads(
                (data / "races" / event_id / "summary.json").read_text()
            )
            if summary["event"] != event:
                # Only fields that define race identity are required to match.
                for key in ("event_id", "digest", "season", "round_number"):
                    if summary["event"][key] != event[key]:
                        raise ValueError("Race identity mismatch")
            event = summary["event"]
            results = sorted(
                summary["results"], key=lambda r: r["finish_position"] or 999
            )
            found = []
            discoveries = {}
            for result in results[:4]:
                code = result["driver_code"]
                if not re.fullmatch(r"[A-Z0-9]{3}", code):
                    raise ValueError("Invalid driver code")
                try:
                    discovery = telemetry.discover(event, result, http)
                except (ProviderUnavailable, ValueError) as exc:
                    entry.setdefault("discovery_errors", []).append(f"{code}: {exc}")
                    continue
                discoveries[code] = (result, discovery)
                found.append((code, telemetry.eligible(discovery[2])))
                if select_pair(found):
                    break
            pair = select_pair(found)
            if pair is None:
                raise ValueError(
                    "No comparable complete lap among first four finishers"
                )
            first, second, lap = pair
            entry.update(drivers=[first, second], lap=lap)
            for code in (first, second):
                result, discovery = discoveries[code]
                path = root / event_id / f"{code}-{lap}.json"
                if telemetry.cached(path, event, result, lap):
                    status = "reused"
                else:
                    telemetry.save(
                        telemetry.acquire(event, result, lap, http, discovery), root
                    )
                    status = "saved"
                entry["traces"].append({"driver": code, "status": status})
            if with_circuit:
                existing = root / event_id / f"{first}-circuit-{lap}.json"
                if existing.exists():
                    saved = json.loads(existing.read_text())
                    if (
                        saved.get("race_digest") == event["digest"]
                        and saved.get("event_id") == event_id
                        and saved.get("driver_code") == first
                        and saved.get("reference_lap") == lap
                        and {
                            t["code"]
                            for t in saved.get("traces", [])
                            if len(t.get("points", [])) >= 2
                        }
                        >= {first, second}
                    ):
                        entry["circuit"] = "existing-window"
                        entry["status"] = "complete"
                        continue
                    raise ValueError(
                        "Existing circuit window preserved; review it manually"
                    )
                record = circuit.acquire(
                    event, discoveries[first][0], [discoveries[second][0]], lap, http
                )
                if any(len(t["points"]) < 2 for t in record["traces"]):
                    raise ValueError(
                        "Incomplete circuit comparison; prior file preserved"
                    )
                telemetry.save(record, root)
                entry["circuit"] = "saved"
            entry["status"] = "complete"
        except RequestBudgetExceeded as exc:
            entry["error"] = str(exc)
            break
        except (ProviderUnavailable, ValueError, OSError, KeyError) as exc:
            entry["error"] = str(exc)
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--season", type=int)
    parser.add_argument("--max-races", type=int, choices=range(1, 4), default=1)
    parser.add_argument("--max-requests", type=int, choices=range(1, 61), default=30)
    parser.add_argument("--circuit", action="store_true")
    parser.add_argument(
        "--apply", action="store_true", help="Allow network and local writes"
    )
    args = parser.parse_args()
    from pipeline.v2.publish import verify

    data = ROOT / "frontend/public/data"
    root = ROOT / "frontend/telemetry-local"
    verify(data)
    manifest = json.loads((data / "manifest.json").read_text())
    events = select_events(
        json.loads((data / "events.json").read_text()), args.season, args.max_races
    )
    print("Selected races:", [e["event_id"] for e in events])
    if not events:
        parser.exit(1, "No eligible archived races\n")
    if not args.apply:
        print("Preview only; no network requests or writes. Use --apply.")
        return
    from pipeline.v2.providers import get_json

    http = BoundedHTTP(get_json, args.max_requests)
    report = run(events, data, root, http, with_circuit=args.circuit)
    complete = len(report) == len(events) and all(
        e["status"] == "complete" for e in report
    )
    result = {
        "schema_version": 1,
        "snapshot_id": manifest["snapshot_id"],
        "finished_at": datetime.now(timezone.utc).isoformat(),
        "status": "complete" if complete else "incomplete",
        "logical_requests": http.calls,
        "selected_races": len(events),
        "local_json_bytes": sum(p.stat().st_size for p in root.rglob("*.json")),
        "events": report,
    }
    atomic_report(ROOT / "local-data/enrichment.json", result)
    print(json.dumps(result, indent=2))
    if not complete:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
