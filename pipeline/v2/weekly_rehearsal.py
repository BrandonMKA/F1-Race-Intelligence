"""Offline weekly recovery rehearsal and read-only duplicate inventory."""

import argparse
import hashlib
import json
import os
import stat
import sys
import tempfile
from contextlib import redirect_stdout
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

from pipeline.v2 import generation_pointer, operations, release_transport, weekly_cycle
from pipeline.v2.capabilities import historical_events, public_events, window
from pipeline.v2.weekly_detail import safe, select
from pipeline.v2.weekly_projection import reviewed_omissions

ROOT = Path(__file__).resolve().parents[2]
SEED_SHA = "11676735fe2a3d869372c732dfc8879a5586e60be9fc4799fcdbcc0bae545a3f"
BUNDLE = "3b6a98881bc9cfd5cfa9271e47d617e1b8173d5719a73d32335f636b0924be78"
SNAPSHOT = "80535a7dae4d27d28677f41aecc1fece92055d59eed0c18a2f682f192ead4612"
EXPIRY_APPROVAL = "b0437a8c2bfff991ae0bddf512a784b54313b7c80066bf0e821fb721461fd034"
SEED = ".review/weekly-seed"
APP = ".review/two-season-qualified/site"
SCAN = (
    "frontend/telemetry-packed",
    "local-data/full-telemetry",
    "local-data/snapshots",
    ".review/two-season-qualified",
    ".review/d4-qualified",
    ".review/d9-rollback",
    ".review/cold-storage",
    ".review/weekly-seed",
    ".review/local-retention-activation",
    ".review/d7-recovery",
    ".review/recovery-001",
    ".review/d5-cleanup-paths.jsonl",
    "local-data/warehouse.duckdb",
    "local-data/warehouse-backup-20261214-115509.duckdb",
    "local-data/warehouse-before-v2-20261214-103040.duckdb",
    "local-data/legacy.duckdb",
    ".review/rotation-reviewed.duckdb",
)


def require(condition, message):
    if not condition:
        raise ValueError(message)


def seed_inputs(root):
    asset = safe(root / SEED / "recovery.zip")
    record = json.loads(safe(root / SEED / "seed.json").read_bytes())
    transport = record["transport"]
    require(
        record["snapshot"] == SNAPSHOT
        and record["protected"] == [2025, 2026]
        and record["events"] == 47
        and record["publication_authorized"] is False
        and transport["asset_sha256"] == SEED_SHA
        and transport["bundle_id"] == BUNDLE
        and asset.stat().st_size == transport["bytes"]
        and release_transport.sha(asset) == SEED_SHA,
        "Seed does not match the independently pinned qualified input",
    )
    app = safe(root / APP)
    require(app.is_dir(), "Missing qualified application")
    return asset, app


def rotation_fixture():
    """Check policy using synthetic event metadata; not fabricated provider data."""
    from pipeline.v2.capabilities import coverage_counts
    from pipeline.v2.weekly_projection import OMISSION_DIGEST

    def event(year, round_number, results=22, digest="a" * 64):
        return dict(
            season=year,
            round_number=round_number,
            session_name="Race",
            event_id=f"{year}-{round_number:02d}-race",
            result_count=results,
            lap_count=1000 if results else 0,
            coverage={"lap_time_ms": 1000 if results else 0},
            digest=digest,
        )

    old = [event(2025, 1), event(2026, 6, digest=OMISSION_DIGEST)]
    counts = coverage_counts(old)
    checkpoint = dict(analytics=counts, inventory=counts, candidate_seasons=window(old))
    scheduled = old + [event(2027, 1, results=0)]
    complete = old + [event(2027, 1)]
    require(window(scheduled) == [2025, 2026], "Premature season rotation")
    require(select(checkpoint, scheduled) == [], "Incomplete race selected")
    require(window(complete) == [2026, 2027], "Season rotation did not advance")
    require(select(checkpoint, complete) == ["2027-01-race"], "Wrong acquisition set")
    require(historical_events(complete) == ["2025-01-race"], "Wrong expiry set")
    require(
        public_events(complete) == ["2026-06-race", "2027-01-race"],
        "Wrong public window",
    )
    require(reviewed_omissions(complete) == ["2026-06-race"], "Exception lost early")
    require(
        reviewed_omissions(complete + [event(2028, 1)]) == [],
        "Exception retained too long",
    )
    return {
        "scheduled": window(scheduled),
        "completed": window(complete),
        "eligible_expiry": historical_events(complete),
        "fixture_only": True,
    }


def schedule_fixture():
    winter = datetime(2026, 12, 21, 6, tzinfo=operations.EASTERN)
    summer = datetime(2027, 7, 5, 6, tzinfo=operations.EASTERN)
    require(operations.should_run("0 11 * * 1,2", winter, {}), "Wrong winter slot")
    require(
        not operations.should_run("0 10 * * 1,2", winter, {}),
        "Duplicate winter slot",
    )
    require(operations.should_run("0 10 * * 1,2", summer, {}), "Wrong summer slot")
    require(
        not operations.should_run("0 11 * * 1,2", summer, {}),
        "Duplicate summer slot",
    )
    return {"winter_utc_hour": 11, "summer_utc_hour": 10}


def rehearsal(root):
    root = safe(root)
    asset, app = seed_inputs(root)
    monday = datetime(2026, 12, 21, 6, tzinfo=operations.EASTERN)
    tuesday = datetime(2026, 12, 22, 6, tzinfo=operations.EASTERN)
    trigger = "0 11 * * 1,2"
    seed = (asset, SEED_SHA, BUNDLE)
    review = safe(root / ".review")
    from pipeline.v2.recovery_objects import ingest, open_retained, status

    attempts = []
    phases = []

    def refresh(db, season, provider):
        require(Path(db).is_relative_to(work), "Refresh outside rehearsal")
        require(season == 2026 and provider == "combined", "Unexpected refresh input")
        require(len(attempts) < 2, "Duplicate scheduled refresh attempted")
        attempts.append({"season": season, "provider": provider})
        return 2 if len(attempts) == 1 else 0

    def local_run(state, selected_trigger, now, **kwargs):
        return operations.run(state, selected_trigger, now, refresh=refresh, **kwargs)

    def forbid_download(*args, **kwargs):
        raise ValueError("Offline rehearsal attempted provider detail acquisition")

    # Only the provider refresh result and waiting period are simulated.
    # The real database export, seal, candidate qualification, archive transport,
    # and generation pointer are exercised in a disposable store.
    with tempfile.TemporaryDirectory(prefix="weekly-rehearsal-", dir=review) as tmp:
        work = Path(tmp).resolve(strict=True)
        store = work / "store"
        store.mkdir()
        (work / ".review").mkdir()
        initial = generation_pointer.read_pointer(store)
        with (
            patch.object(weekly_cycle.weekly_detail, "ROOT", work),
            patch.object(weekly_cycle, "run", local_run),
            patch.object(weekly_cycle.time, "sleep", lambda _: None),
            patch.object(weekly_cycle.weekly_detail, "download", forbid_download),
        ):
            try:
                weekly_cycle.persistent_cycle(store, app, trigger, monday, seed)
            except ValueError as exc:
                require(
                    str(exc) == "Refresh incomplete; prior asset retained",
                    f"Unexpected Monday failure: {exc}",
                )
            else:
                raise ValueError("Failed Monday refresh unexpectedly succeeded")
            require(
                generation_pointer.read_pointer(store) == initial,
                "Failed refresh moved pointer",
            )
            require(not (store / "assets").exists(), "Failed refresh retained an asset")
            require(
                release_transport.sha(asset) == SEED_SHA,
                "Failed refresh changed seed",
            )
            phases.append("monday_failed_without_promotion")
            print(
                "Monday simulated failure preserved seed and pointer",
                flush=True,
                file=sys.stderr,
            )
            objects = store / "recovery-objects.sqlite"
            ingest(objects, asset, SEED_SHA)
            result = weekly_cycle.persistent_cycle(store, app, trigger, tuesday, seed)
            require(
                result["status"] == "qualified-local-candidate",
                "Tuesday qualification failed",
            )
            require(
                result["publication_authorized"] is False,
                "Publication unexpectedly authorized",
            )
            pointer = generation_pointer.read_pointer(store)
            require(
                pointer["revision"] == 1 and pointer["active"],
                "Missing Tuesday promotion",
            )
            key = pointer["active"]
            generation = generation_pointer.load_generation(store / "retained", key)
            require(
                generation["checkpoint"]["snapshot"] == SNAPSHOT,
                "No-op refresh changed analytical history",
            )
            require(
                generation["plan"]["seasons"] == [2025, 2026],
                "No-op refresh rotated window",
            )
            require(
                generation["plan"]["missing_features"] == ["2026-06-race"],
                "Unexpected replay omissions",
            )
            phases.append("tuesday_qualified_and_promoted")
            print(
                "Tuesday qualification and promotion passed",
                file=sys.stderr,
                flush=True,
            )
            transport = result["transport"]
            restored = work / "restored-next"
            with open_retained(store, key, transport, work) as next_asset:
                report = release_transport.restore(
                    next_asset,
                    transport["asset_sha256"],
                    transport["bundle_id"],
                    restored,
                )
            require(
                not (store / "assets" / key / "recovery.zip").exists(),
                "Unexpected full retained ZIP",
            )
            object_report = status(objects)
            require(
                object_report["assets"] == 2, "Expected two distinct transport assets"
            )
            require(
                result["recovery_retention"]["blocked"],
                "Pruning not blocked for insufficient distinct snapshots",
            )
            require(
                not result["recovery_retention"]["eligible"],
                "Early retirement proposed",
            )
            object_report["net_bytes_vs_two_zips"] = (
                object_report["logical_zip_bytes"] - object_report["database_bytes"]
            )
            require(
                report["bundle_id"] == transport["bundle_id"],
                "Next archive differs",
            )
            phases.append("next_bundle_independently_restored")
            print(
                "Independent recovery restoration passed",
                file=sys.stderr,
                flush=True,
            )
            duplicate = weekly_cycle.persistent_cycle(store, app, trigger, tuesday)
            require(
                duplicate["status"] == "skipped",
                "Duplicate Tuesday run was not skipped",
            )
            require(
                generation_pointer.read_pointer(store) == pointer,
                "Skipped run changed pointer",
            )
            require(len(attempts) == 2, "Unexpected refresh calls")
            require(
                len(list((store / "assets").iterdir())) == 1,
                "Duplicate recovery generation retained",
            )
            phases.append("duplicate_tuesday_skipped")
        require(
            release_transport.sha(asset) == SEED_SHA,
            "Rehearsal changed original seed",
        )
        receipt = dict(
            status="offline-rehearsal-passed",
            phases=phases,
            snapshot=SNAPSHOT,
            projection=generation["plan"]["snapshot_id"],
            website_bytes=generation["plan"]["bytes"],
            recovery_bytes=transport["bytes"],
            simulated_provider_calls=attempts,
            object_store=object_report,
            schedule=schedule_fixture(),
            rotation=rotation_fixture(),
            publication_authorized=False,
            permanent_deletion_performed=False,
            live_provider_qualification=False,
        )
    require(not work.exists(), "Disposable rehearsal workspace remains")
    receipt["workspace_removed"] = True
    return receipt


def stable_file(path):
    """Hash regular files only; fail closed on mutation or unsafe paths."""
    before = path.lstat()
    require(stat.S_ISREG(before.st_mode), f"Not a regular file: {path}")
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW)
    with os.fdopen(fd, "rb") as stream:
        opened = os.fstat(stream.fileno())
        require(
            (opened.st_dev, opened.st_ino) == (before.st_dev, before.st_ino),
            "File changed before hashing",
        )
        digest = hashlib.file_digest(stream, "sha256").hexdigest()
        end = os.fstat(stream.fileno())
    after = path.lstat()

    def key(info):
        return (
            info.st_dev,
            info.st_ino,
            info.st_size,
            info.st_mtime_ns,
            info.st_ctime_ns,
        )

    require(key(before) == key(end) == key(after), f"File changed: {path}")
    return digest, after


def storage_inventory(root, targets=SCAN):
    """Estimate exact byte-identical copies; never interpret as deletion approval."""
    groups = {}
    roots = {}
    skipped = []
    seen = set()
    root = safe(root)
    for relative in targets:
        folder = safe(root / relative)
        require(folder.is_relative_to(root), "Inventory outside repository")
        if not folder.exists():
            skipped.append(relative)
            continue
        total = 0
        paths = folder.rglob("*") if folder.is_dir() else (folder,)
        for path in paths:
            safe(path)
            if path.is_dir():
                continue
            require(path not in seen, "Overlapping inventory roots")
            seen.add(path)
            sha, info = stable_file(path)
            total += info.st_size
            if info.st_size and info.st_nlink == 1:
                groups.setdefault((info.st_size, sha), []).append(
                    path.relative_to(root).as_posix()
                )
        roots[relative] = total
    duplicates = [
        (size, sha, sorted(paths))
        for (size, sha), paths in groups.items()
        if len(paths) > 1
    ]
    duplicates.sort(key=lambda group: (-group[0] * (len(group[2]) - 1), group[1]))
    return dict(
        scanned_bytes=sum(roots.values()),
        roots=roots,
        missing=skipped,
        exact_duplicate_groups=len(duplicates),
        theoretical_duplicate_bytes=sum(
            size * (len(paths) - 1) for size, _, paths in duplicates
        ),
        largest_groups=[
            dict(bytes=size, sha256=sha, paths=paths)
            for size, sha, paths in duplicates[:20]
        ],
        deletion_authorized=False,
        physical_savings_verified=False,
        archive_member_deduplication_measured=False,
    )


def expiry_receipt(root):
    """Verify the exact prior manifest and absence of its listed payloads."""
    from pipeline.v2.expired_retention import read_quarantine

    root = safe(root)
    target, value = read_quarantine(root, EXPIRY_APPROVAL)
    require(
        value["snapshot"] == SNAPSHOT
        and value["protected_seasons"] == [2025, 2026]
        and len(value["entries"]) == 90
        and value["bytes"] == 419420057,
        "Unexpected historical expiry manifest",
    )
    originals = []
    quarantined = []
    for i, entry in enumerate(value["entries"]):
        original = safe(root / entry["directory"])
        require(original.is_relative_to(root), "Expiry entry outside repository")
        if original.exists():
            originals.append(entry["directory"])
        if safe(target / str(i)).exists():
            quarantined.append(i)
    extras = sorted(p.name for p in target.iterdir() if p.name != "plan.json")
    return dict(
        manifest_verified=True,
        approval=EXPIRY_APPROVAL,
        planned_bytes=value["bytes"],
        original_directories_present=originals,
        quarantine_directories_present=quarantined,
        extra_quarantine_entries=extras,
        manifest_payloads_absent=not (originals or quarantined or extras),
        deletion_performed_by_this_command=False,
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--offline-confirmed", action="store_true")
    parser.add_argument("--inventory", action="store_true")
    args = parser.parse_args()
    if (args.apply or args.inventory) and not args.offline_confirmed:
        parser.error("Stop all acquisition and refresh processes first")
    result = dict(
        schedule=schedule_fixture(),
        rotation=rotation_fixture(),
        publication_authorized=False,
    )
    if args.apply:
        with redirect_stdout(sys.stderr):
            result["rehearsal"] = rehearsal(ROOT)
    else:
        seed_inputs(ROOT)
        result["status"] = "preview-no-rehearsal"
    if args.inventory:
        result["expiry_receipt"] = expiry_receipt(ROOT)
        result["storage_inventory"] = storage_inventory(ROOT)
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
