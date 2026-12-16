"""Read-only audit of staged partitions and local acquisition outputs."""

import gzip
import hashlib
import json
import math
import os
import re
import tempfile
import zlib
from collections import defaultdict
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path

from pipeline.v2.cold_storage import materialized
from pipeline.v2.full_circuit import valid_partition
from pipeline.v2.full_telemetry import compact
from pipeline.v2.packed_telemetry import unpack
from pipeline.v2.publish import analytics, coverage, verify
from pipeline.v2.reviewed_sessions import expected_session

ROOT = Path(__file__).resolve().parents[2]
LIMITS = {"archive": 5_000_000_000, "packed": 2_000_000_000, "build": 500_000_000}
DATA_ERRORS = (
    zlib.error,
    OSError,
    EOFError,
    ValueError,
    TypeError,
    KeyError,
    AttributeError,
    IndexError,
)


def check_snapshot(path):
    with materialized(path) as source:
        return _check_snapshot_hot(source)


def _check_snapshot_hot(path):
    size = verify(path)
    manifest = json.loads((path / "manifest.json").read_bytes())
    events = json.loads((path / "events.json").read_bytes())
    if (
        not events
        or manifest["schema_version"] != 1
        or len(events) != manifest["race_count"]
    ):
        raise ValueError("Invalid race inventory")
    inventory = {}
    files = {"events.json"}
    rosters = {}
    for event in events:
        key = event["event_id"]
        if (
            key in inventory
            or key != f"{event['season']:04d}-{event['round_number']:02d}-race"
            or not re.fullmatch(r"\d{4}-\d{2,3}-race", key)
        ):
            raise ValueError("Duplicate or invalid race ID")
        prefix = f"races/{key}/"
        files.update([prefix + "summary.json", prefix + "laps.json"])
        if not all(
            prefix + name in manifest["files"] for name in ["summary.json", "laps.json"]
        ):
            raise ValueError(f"Missing partition for {key}")
        race = json.loads(
            (path / prefix / "summary.json").read_bytes(), parse_float=Decimal
        )
        laps = json.loads(
            (path / prefix / "laps.json").read_bytes(), parse_float=Decimal
        )
        codes = {row["driver_code"] for row in race["results"]}
        if (
            race["event"] != event
            or not codes
            or len(codes) != len(race["results"])
            or len(codes) != event["result_count"]
            or len(laps) != event["lap_count"]
            or coverage(laps) != event["coverage"]
            or race.get("analytics") != analytics(race["results"], laps)
        ):
            raise ValueError(f"Inconsistent coverage for {key}")
        seen = set()
        for row in laps:
            label = row["driver_code"], row["lap_number"]
            if (
                label in seen
                or label[0] not in codes
                or not isinstance(label[1], int)
                or label[1] < 1
                or any(
                    row[k] != event[k]
                    for k in ("season", "round_number", "session_name")
                )
            ):
                raise ValueError(f"Invalid lap identity for {key}")
            seen.add(label)
        inventory[key] = [len(codes), len(laps), event["coverage"]["lap_time_ms"]]
        rosters[key] = {r["driver_code"]: r["driver_number"] for r in race["results"]}
    if files != set(manifest["files"]):
        raise ValueError("Unexpected snapshot partition")
    return manifest, events, inventory, rosters, size


def measure(root):
    if not root.is_dir():
        return None
    return sum(
        p.stat().st_size for p in root.rglob("*") if p.is_file() and not p.is_symlink()
    )


def duplicates(roots):
    by_size = defaultdict(list)
    for root in roots:
        for path in root.rglob("*"):
            if path.is_file() and not path.is_symlink():
                st = path.stat()
                by_size[st.st_size].append((path, st.st_dev, st.st_ino))
    matches = []
    for size, items in by_size.items():
        if len(items) < 2 or not size:
            continue
        groups = defaultdict(dict)
        for path, dev, ino in items:
            digest = hashlib.sha256(path.read_bytes()).hexdigest()
            groups[digest][dev, ino] = str(path)
        for digest, paths in groups.items():
            if len(paths) > 1:
                matches.append(
                    dict(sha256=digest, bytes=size, paths=list(paths.values()))
                )
    return matches


def read_record(path, event, packed=True):
    if path.is_symlink() or path.parent.is_symlink():
        raise ValueError("Unexpected symlink")
    raw = path.read_bytes()
    item = json.loads(gzip.decompress(raw) if packed else raw)
    if (
        item["schema_version"] != 1
        or item["event_id"] != event["event_id"]
        or item["race_digest"] != event["digest"]
        or expected_session(event) not in (None, item.get("session_key"))
    ):
        raise ValueError("Stale race identity")
    return item


def inspect_event(event, roster, packed, archive):
    key = event["event_id"]
    folder = packed / key
    result = dict(
        event=key,
        drivers=len(roster),
        reported=0,
        eligible=0,
        verified=0,
        unlisted=0,
        peak_loss=0,
        raw_samples=0,
        shown_samples=0,
        windows=0,
        validated_partitions=0,
        expected=0,
        empty=0,
        issues=0,
        examples=[],
    )

    def problem(name):
        result["issues"] += 1
        if len(result["examples"]) < 4:
            result["examples"].append(name)

    numbers = roster if isinstance(roster, dict) else {}
    roster = set(roster)

    def check_number(record, code):
        if code in numbers and (
            numbers[code] is None or record.get("driver_number") != numbers[code]
        ):
            raise ValueError("Driver number mismatch")

    listed = set()
    if folder.is_symlink() or (archive / key).is_symlink():
        problem("Unexpected symlink")
        return result | {"status": "partial"}
    if not folder.is_dir() and not (archive / key).is_dir():
        return result | {"status": "absent"}
    for code in sorted(roster):
        if not re.fullmatch("[A-Z0-9]{3}", code):
            problem("driver identity")
            continue
        name = f"{code}-availability.json"
        try:
            info = read_record(folder / name, event, False)
            check_number(info, code)
            eligible = set(info["eligible"])
            if (
                info["driver_code"] != code
                or len(eligible) != len(info["eligible"])
                or not eligible.issubset(info["recorded"])
                or any(type(n) is not int or n < 1 for n in eligible)
            ):
                raise ValueError("Bad availability")
        except DATA_ERRORS:
            problem(name)
            continue
        result["reported"] += 1
        result["eligible"] += len(eligible)
        for lap in eligible:
            stem = f"{code}-{lap}"
            listed.add(stem)
            try:
                raw = read_record(archive / key / (stem + ".json.gz"), event)
                check_number(raw, code)
                path = folder / (stem + ".pack")
                if (
                    path.is_symlink()
                    or raw["driver_code"] != code
                    or raw["lap"] != lap
                    or raw["session_key"] != info["session_key"]
                ):
                    raise ValueError("Invalid trace identity")
                shown = unpack(path.read_bytes())
                hz = shown["display_bin_hz"]
                if hz not in (1, 2, 4) or shown != dict(
                    raw, samples=compact(raw["samples"], hz), display_bin_hz=hz
                ):
                    raise ValueError("Pack round trip differs")
                loss = max(s["speed"] for s in raw["samples"]) - max(
                    s["speed"] for s in shown["samples"]
                )
                result["peak_loss"] = max(loss, result["peak_loss"])
                result["raw_samples"] += len(raw["samples"])
                result["shown_samples"] += len(shown["samples"])
                result["verified"] += 1
            except DATA_ERRORS:
                problem(stem)
    packed_ids = {p.stem for p in folder.glob("???-*.pack")}
    raw_ids = {
        p.name.removesuffix(".json.gz") for p in (archive / key).glob("???-*.json.gz")
    }
    extra = (packed_ids | raw_ids) - listed
    result["unlisted"] = len(extra)
    if extra:
        problem("Telemetry without matching eligibility")
    try:
        manifest = read_record(folder / "circuit-manifest.pack", event)
        result["expected"] = math.ceil(manifest["duration"] / manifest["window"]) * len(
            roster
        )
        windows = manifest["windows"]
        if (
            set(manifest["drivers"]) != roster
            or result["expected"] <= 0
            or len(windows) * len(roster) != result["expected"]
            or manifest.get("errors")
        ):
            problem("circuit inventory")
        for i, w in enumerate(windows):
            ready, empty = set(w["ready"]), set(w["empty"])
            if (
                w["index"] != i
                or w.get("offset") != i * manifest["window"]
                or not (ready | empty | set(w["failed"])) <= roster
                or ready & empty
                or (ready | empty) & set(w["failed"])
                or len(w["ready"]) != len(ready)
                or len(w["empty"]) != len(empty)
            ):
                problem(f"window {i}")
                continue
            complete = ready | empty == roster and not w["failed"]
            if not complete:
                problem(f"partial window {i}")
            result["empty"] += len(empty)
            for code in ready:
                name = f"circuit-{i}-{code}.pack"
                try:
                    part = read_record(folder / name, event)
                    check_number(part, code)
                    cols = part["columns"]
                    if (
                        part["code"] != code
                        or part["index"] != i
                        or part["session_key"] != manifest["session_key"]
                        or part["offset"] != w["offset"]
                        or part["duration"] != w["duration"]
                        or not valid_partition(part, {"duration": w["duration"]})
                        or not cols["t"]
                        or len({len(cols[k]) for k in ("t", "x", "y")}) != 1
                    ):
                        raise ValueError("Invalid coordinate partition")
                    result["validated_partitions"] += 1
                    if complete:
                        result["windows"] += 1
                except DATA_ERRORS:
                    problem(name)
    except (*DATA_ERRORS, ZeroDivisionError):
        problem("circuit manifest")
    ok = not result["issues"] and result["verified"] and result["windows"]
    return result | {"status": "checked" if ok else "partial"}


def main():
    front = ROOT / "frontend"
    local = ROOT / "local-data"
    staged = front / "public/data"
    packed = front / "telemetry-packed"
    archive = local / "full-telemetry"
    manifest, events, inventory, rosters, size = check_snapshot(staged)
    from pipeline.v2.capabilities import public_events

    public = set(public_events(events))
    rows = [
        inspect_event(e, rosters[e["event_id"]], packed, archive)
        for e in events
        if e["event_id"] in public
        or (packed / e["event_id"]).exists()
        or (archive / e["event_id"]).exists()
    ]
    sizes = dict(
        archive=measure(archive),
        packed=measure(packed),
        legacy=measure(front / "telemetry-local"),
        build=measure(front / "dist"),
        snapshot=size,
    )
    zipped = sum(
        len(gzip.compress(p.read_bytes(), compresslevel=6, mtime=0))
        for p in staged.rglob("*.json")
    )
    retained = {}
    for path in (local / "snapshots").iterdir():
        if not re.fullmatch("[a-f0-9]{64}", path.name):
            continue
        try:
            verify(path)
            retained[path.name] = (
                json.loads((path / "manifest.json").read_bytes())["snapshot_id"]
                == path.name
            )
        except DATA_ERRORS:
            retained[path.name] = False
    latest = json.loads((local / "snapshots/latest.json").read_bytes())["snapshot_id"]
    copies = duplicates([local / "snapshots", staged])
    report = dict(
        snapshot=manifest["snapshot_id"],
        checked=datetime.now(timezone.utc).isoformat(),
        races=len(events),
        laps=sum(v[1] for v in inventory.values()),
        events=rows,
        sizes=sizes,
        retained=retained,
        current=latest == manifest["snapshot_id"] and retained.get(latest, False),
        limits=LIMITS,
        gzip_bytes=zipped,
        duplicate_groups=len(copies),
        repeated_bytes=sum(g["bytes"] * (len(g["paths"]) - 1) for g in copies),
    )
    output = ROOT / ".review"
    output.mkdir(exist_ok=True)
    for name, value in [("copies", copies), ("audit", report)]:
        with tempfile.NamedTemporaryFile("w", dir=output, delete=False) as handle:
            json.dump(value, handle, indent=2)
        os.replace(handle.name, output / (name + ".json"))
    print(json.dumps({k: v for k, v in report.items() if k != "events"}, indent=2))
    for status in ["checked", "partial", "absent"]:
        print(status, sum(r["status"] == status for r in rows))
    if not report["current"] or not all(retained.values()):
        raise SystemExit("Check snapshot rollback inventory")
    if any(sizes[k] is not None and sizes[k] >= limit for k, limit in LIMITS.items()):
        raise SystemExit("Budget reached")


if __name__ == "__main__":
    main()
