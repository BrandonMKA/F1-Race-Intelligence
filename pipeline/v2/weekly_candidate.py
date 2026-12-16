"""Qualify a sealed weekly state against local detail. Never deploy or prune."""

import argparse
import hashlib
import json
import re
import shutil
import tempfile
from datetime import datetime
from pathlib import Path

from pipeline.v2.archive_audit import check_snapshot
from pipeline.v2.capabilities import coverage_counts, window
from pipeline.v2.deployment_plan import fingerprint as detail_fingerprint
from pipeline.v2.operations import EASTERN, run, write_state
from pipeline.v2.publish import build
from pipeline.v2.research_model import build as build_model
from pipeline.v2.rollback_drill import fingerprint, restore_copy
from pipeline.v2.static_delivery import stage
from pipeline.v2.weekly_gate import restore, seal

ROOT = Path(__file__).resolve().parents[2]
MAX_RETAINED = 500_000_000


def digest(record):
    return hashlib.sha256(json.dumps(record, sort_keys=True).encode()).hexdigest()


def prepare_runner(state, packed, expected, public):
    """Check approved inputs and prepare Vite preloads on a clean runner."""
    digest, files = detail_fingerprint(packed)
    if (
        digest != expected
        or sum((packed / f).stat().st_size for f in files) > 2_000_000_000
    ):
        raise ValueError("Unexpected approved detail input")
    if public.is_symlink() or state.is_symlink() or (state / "snapshots").is_symlink():
        raise ValueError("Unsafe build input")
    fingerprint(state)
    restore(state)
    key = json.loads((state / "checkpoint.json").read_bytes())["snapshot"]
    if not re.fullmatch("[a-f0-9]{64}", key):
        raise ValueError("Invalid snapshot identity")
    source = state / "snapshots" / key
    names = ("events.json", "manifest.json")
    if source.is_symlink() or any((source / name).is_symlink() for name in names):
        raise ValueError("Unsafe preload input")
    target = public / "data"
    target.mkdir(exist_ok=False)
    for name in names:
        shutil.copyfile(source / name, target / name)


def compact_review(shell, packed, previous, output, *, full_history=None, omissions=()):
    """Stage exact preview bytes privately and independently verify the tree."""
    from pipeline.v2.compact_release_audit import audit

    if output.exists() or output.is_symlink() or not output.parent.is_dir():
        raise ValueError("Choose a new compact review directory")
    kwargs = dict(
        profile="public",
        previous=previous,
        full_history=full_history,
        omit_replay=omissions,
    )
    args = (shell, packed, output / "site", [], 500_000_000)
    plan = stage(*args, **kwargs)
    key = plan["candidate_id"]
    output.mkdir()
    write_state(output / "delivery.json", plan)
    if set(plan["missing_features"]) != set(omissions):
        raise ValueError(f"Incomplete compact window: {plan['missing_features']}")
    actual = stage(*args, apply=True, approved=key, **kwargs)
    if actual != plan:
        raise ValueError("Delivery changed between preview and staging")
    verification = audit(output / "site", plan, key, allow_replay_omissions=omissions)
    if verification["candidate_sha256"] != detail_fingerprint(output / "site")[0]:
        raise ValueError("Compact fingerprint changed after verification")
    write_state(output / "audit.json", verification)
    return plan


def qualify(state, app, packed, *, previous=None, output=None):
    if state.is_symlink() or (state / "snapshots").is_symlink():
        raise ValueError("Unsafe candidate directory")
    files = fingerprint(state)
    restore(state)
    checkpoint = json.loads((state / "checkpoint.json").read_bytes())
    key = checkpoint["snapshot"]
    if not re.fullmatch("[a-f0-9]{64}", key):
        raise ValueError("Invalid snapshot identity")
    source = state / "snapshots" / key
    if source.is_symlink() or any(p.is_symlink() for p in source.rglob("*")):
        raise ValueError("Unsafe candidate snapshot")
    manifest, events, counts, *_ = check_snapshot(source)
    if (
        manifest["snapshot_id"] != key
        or counts != checkpoint["inventory"]
        or coverage_counts(events) != checkpoint["analytics"]
        or window(events) != checkpoint["candidate_seasons"]
    ):
        raise ValueError("Weekly coverage mismatch")
    with tempfile.TemporaryDirectory() as tmp:
        temp = Path(tmp).resolve(strict=True)
        # Recreate the snapshot from only the files that survive artifact expiry.
        recovered = temp / "restore"
        restore_copy(state, recovered)
        rebuilt = build(recovered / "warehouse.duckdb", temp / "reconstructed")
        if Path(rebuilt["path"]).name != key:
            raise ValueError("Warehouse recovery does not reproduce the snapshot")
        shell = temp / "app"
        shell.mkdir()
        if app.is_symlink() or any(p.is_symlink() for p in app.rglob("*")):
            raise ValueError("Unsafe base build")
        for path in app.iterdir():
            if path.name in {
                "data",
                "research-model.json",
                "telemetry-packed",
                "track-index.json",
                "telemetry-index.json",
            }:
                continue
            if path.is_dir():
                shutil.copytree(path, shell / path.name)
            else:
                shutil.copyfile(path, shell / path.name)
        shutil.copytree(source, shell / "data")
        build_model(shell)
        if output is not None:
            if previous is None:
                raise ValueError("Compact qualification needs a verified baseline")
            from pipeline.v2.two_season import stage as project
            from pipeline.v2.weekly_projection import reviewed_omissions

            projected = temp / "projected"
            projection = project(shell, projected)
            project(shell, projected, projection["candidate_id"])
            omissions = reviewed_omissions(events)
            plan = compact_review(
                projected,
                packed,
                previous,
                output,
                full_history=source,
                omissions=omissions,
            )
        else:
            plan = stage(
                shell, packed, temp / "preview", [], 500_000_000, profile="public"
            )
    if fingerprint(state) != files:
        raise ValueError("Weekly state changed")
    plan.pop("files")
    record = dict(state=files, delivery=plan)
    return dict(record, approval_id=digest(record), publication_authorized=False)


def retain(state, store, report, approved):
    plan = report["delivery"]
    record = {"state": report["state"], "delivery": plan}
    from pipeline.v2.weekly_projection import validate_delivery

    checkpoint = json.loads((state / "checkpoint.json").read_bytes())
    validate_delivery(plan, checkpoint)
    if (
        approved != digest(record)
        or plan["bytes"] >= 500_000_000
        or fingerprint(state) != report["state"]
    ):
        raise ValueError("Unapproved, incomplete or changed candidate")
    if store.is_symlink() or store.parent.is_symlink():
        raise ValueError("Unsafe retention root")
    store.mkdir(exist_ok=True)
    used = 0
    for item in store.rglob("*"):
        if item.is_symlink():
            raise ValueError("Unsafe retained state")
        if item.is_file():
            used += item.stat().st_size
    with tempfile.TemporaryDirectory(dir=store) as tmp:
        staged = Path(tmp) / "retained"
        restore_copy(state, staged)
        if fingerprint(staged) != report["state"]:
            raise ValueError("Weekly state changed during retention")
        write_state(staged / "qualification.json", report)
        if used + sum(p.stat().st_size for p in staged.iterdir()) > MAX_RETAINED:
            raise ValueError("Retention budget reached. Review generations first.")
        destination = store / approved
        if destination.exists() or destination.is_symlink():
            raise ValueError("Retained generation already exists")
        staged.rename(destination)
    return destination


def recover(store, key, destination):
    if not re.fullmatch("[a-f0-9]{64}", key) or store.is_symlink():
        raise ValueError("Invalid generation")
    source = store / key
    proof = source / "qualification.json"
    if source.is_symlink() or proof.is_symlink():
        raise ValueError("Unsafe recovery record")
    report = json.loads(proof.read_bytes())
    from pipeline.v2.recovery_objects import checkpoint_source

    with checkpoint_source(store, key) as state_source:
        if (
            digest({"state": report["state"], "delivery": report["delivery"]}) != key
            or fingerprint(state_source) != report["state"]
        ):
            raise ValueError("Generation does not match approval")
        restore_copy(state_source, destination)
    return destination


def refresh_from(store, key, destination, trigger, now, **kwargs):
    """Refresh a disposable copy. Never run ingestion on a retained warehouse."""
    if (
        destination.exists()
        or destination.is_symlink()
        or destination.parent.is_symlink()
    ):
        raise ValueError("Incoming directory must be new")
    with tempfile.TemporaryDirectory(dir=destination.parent) as tmp:
        work = recover(store, key, Path(tmp) / "state")
        outcome = run(work, trigger, now, provider="combined", **kwargs)
        if outcome == "skipped":
            return False
        if outcome != "success":
            raise ValueError("Incomplete refresh. Retained state preserved.")
        seal(work)
        work.rename(destination)
    return True


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--approve")
    mode.add_argument("--restore")
    mode.add_argument("--refresh-from")
    parser.add_argument("--trigger", default="manual")
    args = parser.parse_args()
    base = ROOT / "weekly-state"
    if base.is_symlink():
        parser.error("Unsafe weekly-state")
    state = base / "incoming"
    store = base / "retained"
    if args.restore:
        print(recover(store, args.restore, state))
        return
    if args.refresh_from and not refresh_from(
        store, args.refresh_from, state, args.trigger, datetime.now(EASTERN)
    ):
        print("Skipped outside refresh window or already current")
        return
    report = qualify(state, ROOT / "frontend/dist", ROOT / "frontend/telemetry-packed")
    print(json.dumps(report, indent=2))
    if report["delivery"]["missing_features"]:
        raise SystemExit("Incomplete public window. Previous approval remains intact.")
    if args.approve:
        print(retain(state, store, report, args.approve))


if __name__ == "__main__":
    main()
