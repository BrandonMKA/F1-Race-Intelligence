"""Run a weekly candidate from a pinned asset. Never upload or deploy."""

import argparse
import fcntl
import json
import sqlite3
import tempfile
import time
from datetime import datetime
from pathlib import Path

from pipeline.v2 import durable_bundle, release_transport, weekly_detail
from pipeline.v2.operations import EASTERN, run, write_state
from pipeline.v2.rollback_drill import restore_copy


def seal(state):
    from pipeline.v2.weekly_gate import seal as seal_state

    return seal_state(state)


def baseline_snapshot(restored, output):
    from pipeline.v2.archive_audit import check_snapshot
    from pipeline.v2.publish import build

    state = restored / "state"
    checkpoint = json.loads((state / "checkpoint.json").read_bytes())
    snapshot = Path(build(state / "warehouse.duckdb", output)["path"])
    manifest, _, inventory, *_ = check_snapshot(snapshot)
    if (
        manifest["snapshot_id"] != checkpoint["snapshot"]
        or inventory != checkpoint["inventory"]
    ):
        raise ValueError("Recovery archive does not reproduce the approved baseline")
    return snapshot


def _cycle(asset, asset_sha, bundle_id, app, output, trigger, now):
    """Produce a new local asset only after complete candidate qualification."""
    asset, app, output = map(weekly_detail.safe, (asset, app, output))
    if not output.is_relative_to(weekly_detail.ROOT / ".review"):
        raise ValueError("Output must be under repository .review")
    durable_bundle.vacant(output, asset, app)
    if not app.is_dir():
        raise ValueError("Missing current application build")
    output.mkdir()
    report = dict(
        status="blocked",
        publication_authorized=False,
        deployment_enabled=False,
        previous_bundle=bundle_id,
    )
    try:
        restored = output / "previous"
        previous = release_transport.restore(asset, asset_sha, bundle_id, restored)
        state = output / "incoming"
        restore_copy(restored / "state", state)
        outcome = run(state, trigger, now, provider="combined")
        if outcome == "skipped":
            report["status"] = "skipped"
            return report
        if outcome != "success":
            raise ValueError("Refresh incomplete; prior asset retained")
        seal(state)
        baseline = baseline_snapshot(restored, output / "baseline")
        # Separate the ingestion and measurement request admission windows.
        time.sleep(60)
        detail_output = output / "detail-candidate"
        result = weekly_detail.execute(
            restored / "state",
            state,
            restored / "detail",
            previous["detail_sha256"],
            detail_output,
            app,
            apply=True,
            baseline=baseline,
        )
        if result["status"] != "qualified-local-candidate" or result["qualification"][
            "delivery"
        ]["missing_features"] not in ([], ["2026-06-race"]):
            raise ValueError("Detail candidate not qualified")
        proof = json.loads((detail_output / "compact/audit.json").read_bytes())
        delivery = result["qualification"]["delivery"]
        if (
            proof["compact_integrity"] != "pass"
            or proof["candidate_id"] != delivery["candidate_id"]
            or delivery["previous_snapshot"] != baseline.name
        ):
            raise ValueError("Compact verification does not match weekly input")
        packed = detail_output / "frontend/telemetry-packed"
        bundle = output / "next-bundle"
        next_report = durable_bundle.export_bundle(
            state,
            packed,
            result["packed_sha256"],
            bundle,
        )
        transport = release_transport.pack(
            bundle,
            next_report["bundle_id"],
            output / "next.zip",
        )
        if release_transport.sha(asset) != asset_sha:
            raise ValueError("Original asset changed during cycle")
        report.update(
            status="qualified-local-candidate",
            transport=transport,
            compact_sha256=proof["candidate_sha256"],
            omitted_detail_bytes=result["omitted_detail_bytes"],
            qualification=result["qualification"],
        )
        return report
    except Exception as exc:
        report["error"] = str(exc)
        raise
    finally:
        write_state(output / "cycle-report.json", report)


def cycle(asset, asset_sha, bundle_id, app, output, trigger, now):
    lock = weekly_detail.safe(weekly_detail.ROOT / ".review/.weekly-cycle.lock")
    with lock.open("a") as handle:
        fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        return _cycle(asset, asset_sha, bundle_id, app, output, trigger, now)


def retain_cycle(root, output, report, revision):
    """Keep exact recovery objects and validated state before moving the pointer."""
    from pipeline.v2.generation_pointer import apply
    from pipeline.v2.recovery_objects import copy_checkpoint, ingest
    from pipeline.v2.rollback_drill import fingerprint
    from pipeline.v2.weekly_candidate import retain

    if report["status"] != "qualified-local-candidate":
        raise ValueError("Cannot retain an incomplete cycle")
    proof = report["qualification"]
    transport = report["transport"]
    asset = output / "next.zip"
    if release_transport.sha(asset) != transport["asset_sha256"]:
        raise ValueError("Changed weekly asset")
    # Keep data archives out of the small checkpoint retention budget.
    assets = root / "assets"
    assets.mkdir(exist_ok=True)
    weekly_detail.safe(assets)
    key = proof["approval_id"]
    target = assets / key
    durable_bundle.vacant(target, output)
    retained = weekly_detail.safe(root / "retained")
    retained.mkdir(exist_ok=True)
    destination = durable_bundle.vacant(retained / key, output)
    with tempfile.TemporaryDirectory(dir=assets) as tmp:
        work = Path(tmp)
        staged = work / "asset"
        staged.mkdir()
        database = root / "recovery-objects.sqlite"
        ingest(database, asset, transport["asset_sha256"], pin=False)
        write_state(staged / "transport.json", transport)
        # Existing retention qualification is reused on a disposable copy.
        verified = retain(output / "incoming", work / "verified", proof, key)
        state = work / "checkpoint"
        copy_checkpoint(database, transport["asset_sha256"], state)
        if fingerprint(state) != fingerprint(verified):
            raise ValueError("Reconstructed checkpoint differs from approved state")
        compact = work / "compact"
        compact.mkdir()
        (compact / "qualification.json").write_bytes(
            (verified / "qualification.json").read_bytes()
        )
        write_state(compact / "object-storage.json", transport)
        durable_bundle.vacant(target, output)
        durable_bundle.vacant(destination, output)
        staged.rename(target)
        compact.rename(destination)
    return apply(root, key, revision)


def persistent_cycle(root, app, trigger, now, seed=None):
    from pipeline.v2.recovery_objects import store_lock

    root = weekly_detail.safe(root)
    if not root.is_dir():
        raise ValueError("Missing persistent recovery directory")
    with store_lock(root):
        result = _persistent_cycle(root, app, trigger, now, seed)
        if result["status"] == "qualified-local-candidate":
            # Measure persistent data after the candidate workspace is removed.
            try:
                from pipeline.v2.retention import scan

                project = weekly_detail.ROOT
                files, unsafe, _ = scan(project)
                size = sum(info.st_size for info in files.values())
                db = root / "recovery-objects.sqlite"
                counted = (
                    db.is_relative_to(project)
                    and db.relative_to(project).as_posix() in files
                )
                result["local_storage_budget"] = dict(
                    logical_bytes=size,
                    preferred_bytes=950_000_000,
                    status="over target" if size > 950_000_000 else "within target",
                    scope="existing retention scan",
                    store_counted=counted,
                    unsafe_paths=unsafe,
                    hard_stop=False,
                )
            except (OSError, ValueError, KeyError) as exc:
                result["local_storage_budget"] = {
                    "status": "unverified",
                    "error": str(exc),
                }
            write_state(root / "last-cycle.json", result)
        return result


def _persistent_cycle(root, app, trigger, now, seed=None):
    """On private persistent storage, resume the active generation or explicit seed."""
    from contextlib import nullcontext

    from pipeline.v2.generation_pointer import load_generation, read_pointer
    from pipeline.v2.recovery_objects import open_retained, status
    from pipeline.v2.rollback_drill import fingerprint

    root = weekly_detail.safe(root)
    if not root.is_dir():
        raise ValueError("Missing persistent recovery directory")
    pointer = read_pointer(root)
    key = pointer["active"]
    if key:
        if seed:
            raise ValueError("Cannot replace an active generation with a seed")
        old_generation = load_generation(root / "retained", key)
        folder = weekly_detail.safe(root / "assets" / key)
        transport = json.loads(
            weekly_detail.safe(folder / "transport.json").read_bytes()
        )
        checksum, bundle_id = transport["asset_sha256"], transport["bundle_id"]
    elif seed and all(seed):
        asset, checksum, bundle_id = seed
    else:
        raise ValueError("First cycle requires an independently pinned recovery ZIP")

    # Disposable workspace contains only copies. Never clean a previous generation.
    review = weekly_detail.safe(weekly_detail.ROOT / ".review")
    with tempfile.TemporaryDirectory(dir=review) as tmp:
        output = Path(tmp) / "cycle"
        try:
            source = (
                open_retained(root, key, transport, Path(tmp))
                if key
                else nullcontext(asset)
            )
            with source as pinned_asset:
                report = cycle(
                    pinned_asset, checksum, bundle_id, app, output, trigger, now
                )
            if report["status"] == "skipped":
                return report
            if (
                key
                and fingerprint(output / "previous/state") != old_generation["state"]
            ):
                raise ValueError("Active archive differs from the approved checkpoint")
            report["pointer"] = retain_cycle(root, output, report, pointer["revision"])
            from pipeline.v2.generation_retention import plan as retention_plan

            try:
                report["recovery_storage"] = status(root / "recovery-objects.sqlite")
                report["recovery_retention"] = retention_plan(root)
            except (OSError, ValueError, KeyError, sqlite3.Error) as exc:
                report["recovery_retention"] = {
                    "blocked": [str(exc)],
                    "deletion_performed": False,
                }
            write_state(root / "last-cycle.json", report)
            return report
        except Exception as exc:
            write_state(
                root / "last-failure.json",
                dict(
                    timestamp=now.isoformat(),
                    previous=key,
                    status="blocked",
                    error=str(exc),
                ),
            )
            raise


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--store", type=Path)
    parser.add_argument("--app", type=Path, required=True)
    for name in ("asset", "output"):
        parser.add_argument(f"--{name}", type=Path)
    parser.add_argument("--asset-sha256")
    parser.add_argument("--bundle-id")
    parser.add_argument("--trigger", default="manual")
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--acquisition-idle", action="store_true")
    args = parser.parse_args()
    if not args.apply:
        print("Preview only. No provider calls or files written.")
        return
    if not args.acquisition_idle:
        parser.error("Confirm all acquisition and refresh processes are idle")
    seed = args.asset, args.asset_sha256, args.bundle_id
    now = datetime.now(EASTERN)
    if args.store:
        if args.output or (any(seed) and not all(seed)):
            parser.error("Use a store with either a complete initial seed or no seed")
        result = persistent_cycle(
            args.store, args.app, args.trigger, now, seed if all(seed) else None
        )
    else:
        if not args.output or not all(seed):
            parser.error("A single cycle needs output and a complete pinned asset")
        result = cycle(*seed, args.app, args.output, args.trigger, now)
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
