"""Preview a rolling candidate or stage private static files. Never publish."""

import argparse
import gzip
import hashlib
import io
import json
import math
import re
import shutil
import tempfile
from datetime import datetime
from pathlib import Path

from pipeline.v2.archive_audit import check_snapshot
from pipeline.v2.capabilities import (
    check_history,
    coverage_counts,
    delivery_bytes,
    public_events,
    verify_model,
)
from pipeline.v2.capabilities import (
    window as season_window,
)
from pipeline.v2.delivery_codec import compact as compact_record
from pipeline.v2.release_audit import inspect_build
from pipeline.v2.reviewed_sessions import expected_session

ROOT = Path(__file__).resolve().parents[2]
EVENT = re.compile(r"\d{4}-\d{2,3}-race")
CODE = re.compile(r"[A-Z0-9]{3}")
TRACE = re.compile(r"([A-Z0-9]{3})-([1-9]\d{0,2})\.pack")
LIMITS = {"speed": 500, "throttle": 100, "brake": 100, "n_gear": 8, "rpm": 25000}


def number(value, low, high):
    return type(value) in (float, int) and math.isfinite(value) and low <= value <= high


def positive(value):
    return type(value) is int and value > 0


def safe_read(path, root):
    if not path.resolve().is_relative_to(root.resolve()) or any(
        p.is_symlink() for p in (path, *path.parents) if p.is_relative_to(root)
    ):
        raise ValueError(f"Unsafe source path: {path}")
    if not path.is_file() or path.stat().st_size > 8_000_000:
        raise ValueError(f"Missing or oversized file: {path}")
    with path.open("rb") as stream:
        data = stream.read(8_000_001)
    if len(data) > 8_000_000:
        raise ValueError("Oversized input")
    return data


def decode(data):
    with gzip.GzipFile(fileobj=io.BytesIO(data)) as stream:
        raw = stream.read(16_000_001)
    if len(raw) > 16_000_000:
        raise ValueError("Oversized decoded record")
    value = json.loads(raw)
    if not isinstance(value, dict):
        raise ValueError("Expected record object")
    return value


def identity(value, event):
    if (
        value.get("schema_version") != 1
        or value.get("event_id") != event["event_id"]
        or not event.get("digest")
        or value.get("race_digest") != event["digest"]
        or not positive(value.get("session_key"))
        or expected_session(event) not in (None, value["session_key"])
    ):
        raise ValueError("Stale or invalid event identity")


def columns(value, keys, duration):
    cols = value["columns"]
    if set(cols) != set(keys) or any(not isinstance(v, list) for v in cols.values()):
        raise ValueError("Invalid columns")
    n = len(cols["t"])
    if not 0 < n <= 20000 or any(len(v) != n for v in cols.values()):
        raise ValueError("Invalid column lengths")
    clock = cols["t"]
    if any(not number(t, 0, duration) for t in clock) or any(
        b <= a for a, b in zip(clock, clock[1:], strict=False)
    ):
        raise ValueError("Invalid observation clock")
    return cols


def driver_identity(value, roster, code):
    driver = roster[code]
    observed = value.get("driver_number")
    if not positive(observed) or driver.get("driver_number") != observed:
        raise ValueError("Driver number mismatch")


def trace(value, event, roster, code, lap):
    identity(value, event)
    driver_identity(value, roster, code)
    duration = value.get("duration")
    if (
        value.get("driver_code") != code
        or value.get("lap") != lap
        or not 1 <= lap <= 300
        or not number(duration, 1, 300)
        or value.get("source") != "OpenF1 car_data"
        or value.get("encoding") != "columns-v1"
    ):
        raise ValueError("Invalid telemetry metadata")
    cols = columns(value, ("t", *LIMITS), duration)
    for key, maximum in LIMITS.items():
        if any(
            x is not None
            and (not number(x, 0, maximum) or (key == "n_gear" and type(x) is not int))
            for x in cols[key]
        ):
            raise ValueError("Invalid telemetry channel")
    if all(x is None for x in cols["speed"]):
        raise ValueError("No speed observations")


def circuit(value, event, roster, folder, root, compact=False):
    identity(value, event)
    duration = value["duration"]
    bounds = value["bounds"]
    drivers = value["drivers"]
    windows = value["windows"]
    start = datetime.fromisoformat(value["start"])
    if (
        start.tzinfo is None
        or not number(duration, 0.001, 21600)
        or value["window"] != 300
        or len(bounds) != 4
        or not all(number(x, -1e7, 1e7) for x in bounds)
        or bounds[0] >= bounds[2]
        or bounds[1] >= bounds[3]
        or not drivers
        or len(set(drivers)) != len(drivers)
        or any(c not in roster for c in drivers)
        or len(windows) != math.ceil(duration / 300)
    ):
        raise ValueError("Incomplete or invalid circuit manifest")
    for i, window in enumerate(windows):
        length = min(300, duration - i * 300)
        ready = window["ready"]
        empty = window["empty"]
        failed = window["failed"]
        states = [*ready, *empty, *failed]
        if (
            window["index"] != i
            or window["offset"] != i * 300
            or window["duration"] != length
            or len(set(states)) != len(states)
            or set(states) != set(drivers)
        ):
            raise ValueError("Invalid circuit window inventory")
        for code in ready:
            name = f"circuit-{i}-{code}.pack"
            payload = safe_read(folder / name, root)
            part = decode(payload)
            identity(part, event)
            driver_identity(part, roster, code)
            expected = dict(
                index=i,
                offset=i * 300,
                duration=length,
                code=code,
                start=value["start"],
                session_key=value["session_key"],
            )
            if any(part.get(k) != v for k, v in expected.items()):
                raise ValueError("Circuit partition identity mismatch")
            cols = columns(part, ("t", "x", "y"), length)
            if any(
                not number(x, bounds[0], bounds[2])
                or not number(y, bounds[1], bounds[3])
                or (x == y == 0)
                for x, y in zip(cols["x"], cols["y"], strict=True)
            ):
                raise ValueError("Invalid coordinates")
            yield name, compact_record(part, payload) if compact else payload


def verify_tree(root, hashes, total):
    """Close the inventory after copying. No extra file can join a candidate."""
    actual = {}
    size = 0
    for path in root.rglob("*"):
        name = path.relative_to(root).as_posix()
        if path.is_symlink():
            raise ValueError("Link in staged inventory")
        if path.is_dir():
            continue
        if name not in hashes or not path.is_file():
            raise ValueError("Unexpected staged file")
        with path.open("rb") as stream:
            actual[name] = hashlib.file_digest(stream, "sha256").hexdigest()
        size += path.stat().st_size
    if actual != hashes or size != total or size >= 500_000_000:
        raise ValueError("Staged checksum or budget mismatch")


def stage(
    build,
    packed,
    output,
    events,
    budget,
    apply=False,
    *,
    profile="review",
    compact=False,
    approved=None,
    previous=None,
    production=False,
    omit_replay=(),
    full_history=None,
):
    if profile not in {"public", "review"}:
        raise ValueError("Invalid static delivery profile")
    omissions = set(omit_replay)
    if omissions and profile != "public":
        raise ValueError("Replay omissions require public-profile review")
    if production:
        from pipeline.v2.release_policy import production_omissions

        production_omissions(omit_replay)
    if full_history is not None and (
        production or profile != "public" or previous is None
    ):
        raise ValueError("Full-history projection is private and needs a baseline")
    compact = compact or profile == "public"
    budget = min(budget, 500_000_000)
    report = inspect_build(build)
    required = {
        "build_inventory",
        "build_budget",
        "entrypoint",
        "relative_entry_assets",
        "snapshot_integrity",
    }
    passed = {c["check"] for c in report["checks"] if c["status"] == "pass"}
    if not required <= passed:
        raise ValueError("Base build failed technical release audit")
    if apply and (output.exists() or output.is_symlink()):
        raise ValueError("Review output already exists; use a new review name")
    source_manifest = (build / "data/manifest.json").read_bytes()
    manifest = json.loads(source_manifest)
    if "delivery" in manifest:
        raise ValueError("Use a clean base build")
    if production and (
        profile != "public"
        or manifest.get("public_release_authorized") is not True
        or not previous
        or not (build / "research-model.json").is_file()
    ):
        raise ValueError("Production requires a cleared base, model and baseline")
    snapshot = manifest["snapshot_id"]
    races = json.loads((build / "data/events.json").read_bytes())
    if production:
        production_omissions(omit_replay, races)
    seasons = []
    baseline = None
    if profile == "public":
        if events:
            raise ValueError("Public candidates require the entire eligible window")
        verified, races, *_ = check_snapshot(build / "data")
        if verified != manifest:
            raise ValueError("Snapshot changed")
        verify_model(build / "research-model.json", snapshot)
        seasons = season_window(races)
        events = public_events(races)
        if previous is not None:
            old, history, *_ = check_snapshot(previous)
            baseline = old["snapshot_id"]
            if full_history is None:
                check_history(coverage_counts(history), coverage_counts(races))
            else:
                full, all_races, *_ = check_snapshot(full_history)
                check_history(coverage_counts(history), coverage_counts(all_races))
                selected = set(public_events(all_races))
                if races != [e for e in all_races if e["event_id"] in selected]:
                    raise ValueError(
                        "Projected event inventory differs from full history"
                    )
                expected_files = {
                    name: value
                    for name, value in full["files"].items()
                    if name != "events.json" and name.split("/")[1] in selected
                }
                if expected_files != {
                    name: value
                    for name, value in manifest["files"].items()
                    if name != "events.json"
                }:
                    raise ValueError("Projected partitions differ from full history")
                model = json.loads((build / "research-model.json").read_bytes())
                if model.get("training_snapshot") != full["snapshot_id"]:
                    raise ValueError("Projected model lacks full-history binding")
        if apply and (not baseline or not approved):
            raise ValueError("Previous snapshot and exact candidate approval required")
    if not omissions <= set(events):
        raise ValueError("Replay omission is outside the eligible window")
    if not events or len(set(events)) != len(events):
        raise ValueError("Select unique events")
    by_id = {e["event_id"]: e for e in races}
    if any(key not in by_id for key in events):
        raise ValueError("Invalid event ID")
    total = report["build_bytes"]
    inventory = {}
    coverage = {}
    partial = {}
    track_ids = []
    telemetry_ids = []
    stage_dir = None
    if apply:
        output.parent.mkdir(parents=True, exist_ok=True)
        stage_dir = Path(tempfile.mkdtemp(prefix=".delivery-", dir=output.parent))
    try:
        if stage_dir:
            shutil.copytree(build, stage_dir, dirs_exist_ok=True)
            copied = inspect_build(stage_dir)
            if (
                not required
                <= {c["check"] for c in copied["checks"] if c["status"] == "pass"}
                or copied["build_bytes"] != total
            ):
                raise ValueError("Base build changed during staging")

        def add(name, payload):
            nonlocal total
            total += len(payload)
            if total >= budget:
                raise ValueError("Review storage budget reached; nothing published")
            inventory[name] = {
                "bytes": len(payload),
                "sha256": hashlib.sha256(payload).hexdigest(),
            }
            if stage_dir:
                path = stage_dir / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(payload)

        if compact:
            for race in races:
                name = f"races/{race['event_id']}/laps.json"
                source = (stage_dir or build) / "data" / name
                raw = source.read_bytes()
                if hashlib.sha256(raw).hexdigest() != manifest["files"][name]["sha256"]:
                    raise ValueError("Changed lap partition")
                payload = gzip.compress(raw, compresslevel=6, mtime=0)
                total -= len(raw)
                if stage_dir:
                    source.rename(source.with_suffix(".bin"))
                add("data/" + name.removesuffix(".json") + ".bin", payload)

        for event_id in events:
            if not EVENT.fullmatch(event_id):
                raise ValueError("Invalid event ID")
            summary_root = stage_dir or build
            summary_path = summary_root / "data/races" / event_id / "summary.json"
            summary = json.loads(summary_path.read_text())
            event = summary["event"]
            if event["event_id"] != event_id or (
                profile == "public" and event != by_id[event_id]
            ):
                raise ValueError("Summary identity mismatch")
            roster = {r["driver_code"]: r for r in summary["results"]}
            if any(not CODE.fullmatch(code) for code in roster):
                raise ValueError("Invalid driver code")
            folder = packed / event_id
            if folder.is_symlink() or packed.is_symlink():
                raise ValueError("Unsafe packed directory")
            prefix = f"telemetry-packed/{event_id}/"
            availability = {}
            sessions = set()
            n = 0
            for path in sorted(folder.glob("*.pack")):
                match = TRACE.fullmatch(path.name)
                if not match:
                    continue
                code, lap = match[1], int(match[2])
                payload = safe_read(path, packed)
                value = decode(payload)
                trace(value, event, roster, code, lap)
                sessions.add(value["session_key"])
                meta = availability.setdefault(
                    code,
                    {
                        k: value[k]
                        for k in (
                            "schema_version",
                            "event_id",
                            "race_digest",
                            "driver_code",
                            "driver_number",
                            "session_key",
                        )
                    }
                    | {"lap": "availability", "eligible": []},
                )
                if meta["driver_number"] != value["driver_number"]:
                    raise ValueError("Conflicting driver identity")
                meta["eligible"].append(lap)
                add(
                    prefix + path.name,
                    compact_record(value, payload) if compact else payload,
                )
                n += 1
            manifest_path = folder / "circuit-manifest.pack"
            windows = 0
            recorded = set()
            failed_windows = 0
            if manifest_path.exists() and event_id not in omissions:
                payload = safe_read(manifest_path, packed)
                value = decode(payload)
                sessions.add(value["session_key"])
                for name, data in circuit(
                    value, event, roster, folder, packed, compact
                ):
                    recorded.add(name.split("-")[-1].removesuffix(".pack"))
                    add(prefix + name, data)
                    windows += 1
                failed_windows = sum(bool(w["failed"]) for w in value["windows"])
                if windows:
                    value["errors"] = {
                        k: "Unavailable" for k in value.get("errors", {})
                    }
                    for window in value["windows"]:
                        window["failed"] = {k: "Unavailable" for k in window["failed"]}
                    add(
                        prefix + manifest_path.name,
                        gzip.compress(
                            json.dumps(value, allow_nan=False).encode(), mtime=0
                        ),
                    )
                    track_ids.append(event_id)
            if len(sessions) > 1:
                raise ValueError("Conflicting session identities")
            for code, meta in availability.items():
                meta["eligible"].sort()
                add(prefix + f"{code}-availability.json", json.dumps(meta).encode())
            if n:
                telemetry_ids.append(event_id)
            coverage[event_id] = {"telemetry_laps": n, "coordinate_partitions": windows}
            if (
                set(roster) != set(availability)
                or set(roster) != recorded
                or failed_windows
            ):
                partial[event_id] = dict(
                    without_traces=sorted(set(roster) - set(availability)),
                    without_coordinates=sorted(set(roster) - recorded),
                    failed_windows=failed_windows,
                )
            if not n and not windows and profile == "review":
                raise ValueError(f"No detailed data: {event_id}")
        add("track-index.json", json.dumps(track_ids).encode())
        add("telemetry-index.json", json.dumps(telemetry_ids).encode())
        extra = delivery_bytes(
            snapshot, profile, seasons, track_ids, telemetry_ids, compact
        )
        total += len(extra)
        if total >= budget:
            raise ValueError("Delivery metadata exceeds storage budget")
        served = (
            source_manifest.rstrip()[:-1]
            + extra
            + b"}"
            + source_manifest[len(source_manifest.rstrip()) :]
        )
        if json.loads(served)["delivery"]["snapshot_id"] != snapshot:
            raise ValueError("Invalid delivery metadata")
        gaps = [key for key, counts in coverage.items() if not all(counts.values())]
        if omissions and (
            set(gaps) != omissions
            or any(not coverage[key]["telemetry_laps"] for key in omissions)
        ):
            raise ValueError("Replay omission cannot hide other feature gaps")
        if profile == "public" and set(gaps) - omissions and apply:
            raise ValueError(f"Incomplete detailed coverage: {gaps}")
        base = stage_dir or build
        base_hashes = {
            path.relative_to(base)
            .as_posix(): hashlib.sha256(path.read_bytes())
            .hexdigest()
            for path in base.rglob("*")
            if path.is_file()
            and path.relative_to(base).as_posix() not in inventory
            and not (compact and path.name == "laps.json")
        }
        result = {
            "base_sha256": hashlib.sha256(
                json.dumps(base_hashes, sort_keys=True).encode()
            ).hexdigest(),
            "compact": compact,
            "lap_delivery_bytes": (
                sum(f["bytes"] for k, f in inventory.items() if k.endswith("/laps.bin"))
                if compact
                else sum(
                    f["bytes"]
                    for k, f in manifest["files"].items()
                    if k.endswith("/laps.json")
                )
            ),
            "missing_features": gaps,
            "roster_gaps": partial,
            "budget_band": (
                "warning"
                if total >= 350_000_000
                else "above target" if total > 250_000_000 else "within target"
            ),
            "profile": profile,
            "snapshot_id": snapshot,
            "previous_snapshot": baseline,
            "seasons": seasons,
            "metadata_bytes": len(extra),
            "publication_authorized": False,
            "private_review_only": not production,
            "bytes": total,
            "events": coverage,
            "files": inventory,
        }
        if full_history is not None:
            result["full_snapshot"] = full["snapshot_id"]
        if omissions:
            result["omitted_replay"] = sorted(omissions)
        candidate_id = hashlib.sha256(
            json.dumps(result, sort_keys=True).encode()
        ).hexdigest()
        result["candidate_id"] = candidate_id
        if stage_dir:
            if (stage_dir / "data/manifest.json").read_bytes() != source_manifest:
                raise ValueError("Snapshot changed during copy")
            (stage_dir / "data/manifest.json").write_bytes(served)
            expected = base_hashes | {k: v["sha256"] for k, v in inventory.items()}
            expected["data/manifest.json"] = hashlib.sha256(served).hexdigest()
            verify_tree(stage_dir, expected, total)
            if profile == "public" and approved != candidate_id:
                raise ValueError("Candidate approval mismatch")
            stage_dir.rename(output)
            stage_dir = None
        return result
    finally:
        if stage_dir:
            shutil.rmtree(stage_dir)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--event", action="append", default=[])
    parser.add_argument("--compact", action="store_true")
    parser.add_argument("--production-candidate", action="store_true")
    parser.add_argument(
        "--omit-replay", action="append", default=[], choices=["2026-06-race"]
    )
    parser.add_argument("--build", type=Path, default=ROOT / "frontend/dist")
    parser.add_argument(
        "--packed", type=Path, default=ROOT / "frontend/telemetry-packed"
    )
    parser.add_argument("--baseline-dir", type=Path)
    parser.add_argument("--profile", choices=("public", "review"), default="review")
    parser.add_argument("--approved-candidate")
    parser.add_argument("--previous-snapshot")
    parser.add_argument("--name", default="static-delivery")
    parser.add_argument("--budget-mb", type=int, default=250)
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--inventory", action="store_true")
    args = parser.parse_args()
    if (
        not re.fullmatch(r"[a-zA-Z0-9_-]{1,60}", args.name)
        or not 1 <= args.budget_mb <= 500
    ):
        parser.error("Invalid review name or budget")
    previous = args.baseline_dir
    if previous and args.previous_snapshot:
        parser.error("Choose one baseline")
    if args.previous_snapshot:
        if not re.fullmatch("[0-9a-f]{64}", args.previous_snapshot):
            parser.error("Invalid previous snapshot")
        previous = ROOT / "local-data/snapshots" / args.previous_snapshot
        if (
            previous.is_symlink()
            or check_snapshot(previous)[0]["snapshot_id"] != previous.name
        ):
            parser.error("Previous snapshot identity mismatch")
    review = ROOT / ".review"
    if review.is_symlink():
        parser.error("Unsafe review directory")
    result = stage(
        args.build,
        args.packed,
        review / args.name,
        sorted(set(args.event)),
        args.budget_mb * 1_000_000,
        args.apply,
        profile=args.profile,
        compact=args.compact,
        approved=args.approved_candidate,
        production=args.production_candidate,
        previous=previous,
        omit_replay=args.omit_replay,
    )
    if not args.inventory:
        result.pop("files")
    print(json.dumps(result, indent=2))
    if not args.production_candidate:
        print("Private review only. No publication authorization.")


if __name__ == "__main__":
    main()
