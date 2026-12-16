"""Reviewed local activation and expiry qualification; never authorize publication."""

import contextlib
import io
import json
import os
import shutil
import stat
import tempfile
from datetime import datetime, timezone
from pathlib import Path

from pipeline.v2 import cold_storage as cs
from pipeline.v2 import retention as r
from pipeline.v2.archive_audit import check_snapshot
from pipeline.v2.capabilities import (
    check_history,
    coverage_counts,
    public_events,
    window,
)
from pipeline.v2.compact_release_audit import audit, load_report
from pipeline.v2.publish import build as build_snapshot
from pipeline.v2.research_model import build as build_model
from pipeline.v2.two_season import encode, sha
from pipeline.v2.two_season_release import reviewed_rows

# Bound to the locally reviewed candidate, not a general exception to release policy.
CORRECTED = "80535a7dae4d27d28677f41aecc1fece92055d59eed0c18a2f682f192ead4612"
PRIOR = "72844fe2d4838f479eaacb0efd51d16cff3662159c260a405ed1f48cfef534d3"
OLDER = "3679bc1c973b40fc8935ba984b252783b7523f5f805d299e29507d6f5a8f0aa6"
PROJECTED = "aede94204f453d7d58c740668a2d515fd6b1bc8beb8b58dcfa23dbbc8d0cb376"
CANDIDATE = "50d10bce634152773aa5703a25f8ba71c9788a890de47b639d27fa6d7643f220"
OMISSION = "2026-06-race"
REVIEW = ".review/two-season-qualified"
CORRECTED_SOURCE = f".review/d4-qualified/snapshots/{CORRECTED}"
CORRECTED_DB = ".review/rotation-reviewed.duckdb"
OLD_REVIEW = ".review/final-20261215T212403161291Z/site"
TRANSACTION = ".review/local-retention-activation"
TARGETS = {
    "warehouse.duckdb": "local-data/warehouse.duckdb",
    "data": "frontend/public/data",
    "research-model.json": "frontend/public/research-model.json",
    "operations.json": "local-data/operations.json",
    # Change the local analytical pointer last. This is not a production pointer.
    "latest.json": "local-data/snapshots/latest.json",
}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def read(path):
    return json.loads(cs.safe(path).read_bytes())


def put(path, value):
    """Atomically replace a small transaction record and sync its directory."""
    path = cs.safe(path)
    fd, temporary = tempfile.mkstemp(prefix=".record-", dir=path.parent)
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(cs.canonical(value) + b"\n")
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
        cs.sync_dir(path.parent)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def verify_file(path):
    path = cs.safe(path)
    info = path.lstat()
    require(
        stat.S_ISREG(info.st_mode) and info.st_nlink == 1,
        f"Unsafe state file: {path}",
    )
    return {
        "sha256": cs.sha(path),
        "bytes": info.st_size,
        "mode": stat.S_IMODE(info.st_mode),
    }


def signature(path):
    path = cs.safe(path)
    if not path.exists():
        return None
    if path.is_dir():
        return {"tree": cs.digest(cs.inventory(path))}
    return verify_file(path)


def state_signatures(root):
    return {key: signature(root / value) for key, value in TARGETS.items()}


def folder_signatures(folder):
    return {key: signature(folder / key) for key in TARGETS}


def copy_state(root, folder):
    folder.mkdir()
    for key, relative in TARGETS.items():
        source = cs.safe(root / relative)
        if source.is_dir():
            cs.inventory(source)
            shutil.copytree(source, folder / key)
        else:
            verify_file(source)
            shutil.copy2(source, folder / key)


def matches_review(root, site, report_path):
    return cs.safe(root / site) == cs.safe(root / REVIEW / "site") and cs.safe(
        root / report_path
    ) == cs.safe(root / REVIEW / "delivery.json")


def projection_manifest(full, events):
    """Reproduce the original two-season projection exactly, not approximately."""
    eligible = set(public_events(events))
    selected = [event for event in events if event["event_id"] in eligible]
    files = {
        name: value
        for name, value in full["files"].items()
        if name != "events.json" and name.split("/")[1] in eligible
    }
    payload = encode(selected)
    files["events.json"] = {"bytes": len(payload), "sha256": sha(payload)}
    manifest = dict(
        full,
        files=files,
        snapshot_id=sha(encode(files)),
        race_count=len(selected),
        public_release_authorized=False,
    )
    return manifest, payload, eligible


def projected_model(full_model, manifest, eligible):
    require(
        full_model.get("snapshot") == CORRECTED
        and full_model.get("version") == 1
        and "training_snapshot" not in full_model,
        "Not the verified full-history model",
    )
    return dict(
        full_model,
        snapshot=manifest["snapshot_id"],
        training_snapshot=CORRECTED,
        reports={
            key: value
            for key, value in full_model["reports"].items()
            if key in eligible
        },
    )


def verify_review(root, full_meta, events, model):
    review = cs.safe(root / REVIEW)
    report = load_report(cs.safe(review / "delivery.json"))
    summary = read(review / "summary.json")
    require(
        summary["candidate_id"] == report["candidate_id"] == CANDIDATE
        and summary["corrected_full_snapshot"] == CORRECTED
        and summary["prior_full_snapshot"] == PRIOR
        and summary["projected_snapshot"] == PROJECTED
        and summary["publication_authorized"] is False
        and summary["seasons"] == report["seasons"] == [2025, 2026]
        and summary["races"] == 47
        and summary["missing_features"] == [OMISSION],
        "Unexpected two-season review identity or policy",
    )
    site = cs.safe(review / "site")
    qualification = audit(site, report, CANDIDATE, allow_replay_omissions=[OMISSION])
    expected, event_bytes, eligible = projection_manifest(full_meta, events)
    manifest = read(site / "data/manifest.json")
    manifest.pop("delivery")
    require(
        expected == manifest
        and expected["snapshot_id"] == PROJECTED
        and report["snapshot_id"] == PROJECTED
        and len(eligible) == 47
        and (site / "data/events.json").read_bytes() == event_bytes,
        "Compact delivery is not the exact corrected analytical projection",
    )
    require(
        read(site / "research-model.json")
        == projected_model(model, expected, eligible),
        "Projected research model differs from full-history training output",
    )
    return qualification["candidate_sha256"], report


def verify_active_measurements(root, events, rosters, report):
    with contextlib.redirect_stdout(io.StringIO()):
        rows, blocked = reviewed_rows(
            events,
            rosters,
            cs.safe(root / "frontend/telemetry-packed"),
            cs.safe(root / "local-data/full-telemetry"),
        )
    require(not blocked, f"Active archive failed qualification: {blocked}")
    require(
        len(rows) == 47 and {row["event"] for row in rows} == set(report["events"]),
        "Active race inventory mismatch",
    )
    for row in rows:
        key = row["event"]
        expected = report["events"][key]
        require(
            row["verified"] == expected["telemetry_laps"]
            and expected["coordinate_partitions"]
            == (0 if key == OMISSION else row["validated_partitions"]),
            f"Compact delivery coverage differs from archive: {key}",
        )
    return cs.digest(rows)


def predecessor_windows(root, meta, events):
    protected = set(window(events))
    expected = {OLDER, PRIOR}
    found = set()
    current_time = datetime.fromisoformat(meta["generated_at"])
    snapshots = cs.safe(root / "local-data/snapshots")
    for key in sorted(expected):
        path = cs.safe(snapshots / key)
        # Cold snapshots are independently materialized and verified by check_snapshot.
        old, old_events, *_ = check_snapshot(path)
        require(
            old["snapshot_id"] == key
            and datetime.fromisoformat(old["generated_at"]) < current_time,
            f"Not a distinct chronological predecessor: {key}",
        )
        check_history(coverage_counts(old_events), coverage_counts(events))
        protected.update(window(old_events))
        found.add(key)
    require(found == expected, "Two verified predecessors required")
    return sorted(protected)


def verify_prior_review(root):
    """Verify independent restoration of the archived prior build, not publication."""
    from pipeline.v2.release_audit import inspect_build

    with cs.materialized_review_path(root, root / OLD_REVIEW) as restored:
        meta, events, *_ = check_snapshot(restored / "data")
        require(meta["snapshot_id"] == PRIOR, "Prior review snapshot mismatch")
        required = {
            "build_inventory",
            "build_budget",
            "entrypoint",
            "relative_entry_assets",
            "snapshot_integrity",
        }
        report = inspect_build(restored)
        require(
            required <= {x["check"] for x in report["checks"] if x["status"] == "pass"},
            "Restored prior build failed its technical checks",
        )
        return {"snapshot": PRIOR, "seasons": window(events)}


def verify_database(path, expected, scratch, *, prior_reference=None):
    """Build from a copied, read-only DuckDB; permit only reviewed prior annotations."""
    path = cs.safe(path)
    verify_file(path)
    require(not Path(str(path) + ".wal").exists(), f"Uncheckpointed database: {path}")
    with contextlib.redirect_stdout(io.StringIO()):
        result = build_snapshot(path, scratch)
    rebuilt = Path(result["path"])
    meta, *_ = check_snapshot(rebuilt)
    actual = meta["snapshot_id"]
    if actual == expected:
        return {"snapshot_id": actual, "relationship": "exact", "annotations": []}
    if expected == PRIOR and prior_reference is not None:
        annotations = reviewed_prior_annotations(prior_reference, meta)
        return {
            "snapshot_id": actual,
            "relationship": "reviewed-session-annotations-only",
            "annotations": annotations,
        }
    raise ValueError(
        f"Warehouse snapshot mismatch: {path.name}; expected {expected}; got {actual}"
    )


def reviewed_prior_annotations(reference, rebuilt_meta):
    """Reproduce only two exact, digest-bound session annotations in the old export."""
    from pipeline.v2.reviewed_sessions import REVIEWED, expected_session

    prior, events, *_ = check_snapshot(reference)
    require(prior["snapshot_id"] == PRIOR, "Unexpected prior analytical reference")
    files = dict(prior["files"])
    annotated = []
    expected_events = []
    for original in events:
        event = dict(original)
        key = event["event_id"]
        rule = REVIEWED.get(event.get("digest"))
        if rule is not None and key in {"2026-04-race", "2026-16-race"}:
            session = expected_session(event)
            require(
                session == rule[6] and key == f"2026-{rule[0]:02d}-race",
                f"Unexpected reviewed session rule: {key}",
            )
            if "entry_session_key" not in event:
                event["entry_session_key"] = session
                name = f"races/{key}/summary.json"
                summary = read(reference / name)
                require(summary["event"] == original, f"Prior summary differs: {key}")
                summary["event"] = event
                payload = encode(summary)
                files[name] = {"bytes": len(payload), "sha256": sha(payload)}
                annotated.append({"event": key, "session_key": session})
            else:
                require(
                    event["entry_session_key"] == session, f"Session differs: {key}"
                )
        expected_events.append(event)
    payload = encode(expected_events)
    files["events.json"] = {"bytes": len(payload), "sha256": sha(payload)}
    changed = sorted(
        name
        for name in set(files) | set(rebuilt_meta["files"])
        if files.get(name) != rebuilt_meta["files"].get(name)
    )
    require(
        bool(annotated)
        and not changed
        and rebuilt_meta["snapshot_id"] == sha(encode(files)),
        f"Prior warehouse has unreviewed differences; actual "
        f"{rebuilt_meta['snapshot_id']}; differing files: {changed[:12]}",
    )
    return annotated


def model_check(state):
    """Verify model independence from measurement directories in isolated storage."""
    with tempfile.TemporaryDirectory(prefix="f1-model-proof-") as tmp:
        copy = Path(tmp).resolve()
        shutil.copytree(cs.safe(state / "data"), copy / "data")
        with contextlib.redirect_stdout(io.StringIO()):
            build_model(copy)
        require(
            read(copy / "research-model.json") == read(state / "research-model.json"),
            "Independent research-model reconstruction differs",
        )


def local_state_checks(state, snapshot):
    meta, *_ = check_snapshot(state / "data")
    require(meta["snapshot_id"] == snapshot, "Staged analytical snapshot differs")
    require(read(state / "latest.json")["snapshot_id"] == snapshot, "Pointer differs")
    require(read(state / "operations.json")["snapshot_id"] == snapshot, "State differs")
    require(
        read(state / "research-model.json")["snapshot"] == snapshot,
        "Model differs",
    )


@contextlib.contextmanager
def prepare(root):
    root = cs.safe(root)
    require(
        not (root / TRANSACTION).exists(),
        "Activation record already exists; inspect it",
    )
    _, unsafe, _ = r.scan(root)
    require(not unsafe, f"Unsafe retained paths: {unsafe[:5]}")
    for relative in (*TARGETS.values(), CORRECTED_DB):
        cs.ignored(root, cs.safe(root / relative))
    require(
        not (root / "local-data/warehouse.duckdb.wal").exists(),
        "Active warehouse WAL exists",
    )
    require(
        not Path(str(root / CORRECTED_DB) + ".wal").exists(),
        "Reviewed warehouse WAL exists",
    )
    before = state_signatures(root)
    require(all(before.values()), "Missing previous local state")
    with tempfile.TemporaryDirectory(
        prefix="f1-activation-", dir=root / ".review"
    ) as work:
        work = Path(work)
        old, new = work / "before", work / "next"
        copy_state(root, old)
        require(folder_signatures(old) == before, "Previous state changed during copy")
        local_state_checks(old, PRIOR)
        require(
            read(old / "operations.json")["outcome"] == "success",
            "Prior refresh was not successful",
        )
        previous_database = verify_database(
            old / "warehouse.duckdb",
            PRIOR,
            work / "verify-old-db",
            prior_reference=old / "data",
        )
        model_check(old)
        new.mkdir()
        corrected = cs.safe(root / CORRECTED_SOURCE)
        with cs.materialized(corrected) as source:
            meta, events, _, rosters, amount = check_snapshot(source)
            require(
                meta["snapshot_id"] == CORRECTED,
                "Corrected snapshot identity differs",
            )
            shutil.copytree(source, new / "data")
        require(check_snapshot(new / "data")[0] == meta, "Copied snapshot differs")
        protected = predecessor_windows(root, meta, events)
        old_review = verify_prior_review(root)
        protected = sorted(set(protected) | set(old_review["seasons"]))
        canonical = cs.safe(root / "local-data/snapshots" / CORRECTED)
        # Refuse to overwrite an existing representation. A matching hot copy is fine.
        if canonical.exists():
            require(
                not cs.cold(canonical),
                "Corrected canonical snapshot is cold; restore it first",
            )
            require(
                check_snapshot(canonical)[0] == meta,
                "Canonical corrected generation differs",
            )
        db = cs.safe(root / CORRECTED_DB)
        db_sig = verify_file(db)
        shutil.copy2(db, new / "warehouse.duckdb")
        require(
            verify_file(new / "warehouse.duckdb") == db_sig,
            "Reviewed database changed during copy",
        )
        verify_database(new / "warehouse.duckdb", CORRECTED, work / "verify-new-db")
        with contextlib.redirect_stdout(io.StringIO()):
            build_model(new)
        model_check(new)
        website, report = verify_review(
            root, meta, events, read(new / "research-model.json")
        )
        measurements = verify_active_measurements(root, events, rosters, report)
        plan = {
            "schema": 1,
            "from_snapshot": PRIOR,
            "to_snapshot": CORRECTED,
            "projected_snapshot": PROJECTED,
            "candidate_id": CANDIDATE,
            "candidate_sha256": website,
            "archive_audit_sha256": measurements,
            "verified_predecessors": [OLDER, PRIOR],
            "protected_seasons": protected,
            "previous_state": before,
            "previous_database_export": previous_database,
            "corrected_database": db_sig,
            "corrected_data": signature(new / "data"),
            "corrected_model": signature(new / "research-model.json"),
            "canonical_already_present": canonical.exists(),
            "full_history_races": len(events),
            "snapshot_bytes": amount,
            "publication_authorized": False,
        }
        require(
            state_signatures(root) == before,
            "Live state changed during preparation",
        )
        require(
            verify_file(db) == db_sig,
            "Reviewed database changed during preparation",
        )
        yield dict(plan, approval_id=cs.digest(plan)), old, new


def activation_plan(root):
    with prepare(root) as (plan, _, _):
        return plan


def record_path(root):
    return cs.safe(root / TRANSACTION / "record.json")


def validate_record(record, approval):
    plan = record["plan"]
    payload = {key: value for key, value in plan.items() if key != "approval_id"}
    require(
        plan["approval_id"] == approval == cs.digest(payload)
        and plan["from_snapshot"] == PRIOR
        and plan["to_snapshot"] == CORRECTED
        and plan["candidate_id"] == CANDIDATE
        and plan["publication_authorized"] is False
        and set(plan["previous_state"]) == set(TARGETS)
        and set(record["next_state"]) == set(TARGETS),
        "Activation record changed or unexpected",
    )
    return plan


@contextlib.contextmanager
def restored_previous(root, record):
    asset = cs.safe(root / TRANSACTION / "previous.zip")
    require(cs.sha(asset) == record["archive_sha256"], "Previous-state archive changed")
    with tempfile.TemporaryDirectory(prefix="f1-activation-restore-") as work:
        dest = Path(work).resolve() / "restore"
        trees = cs.unpack(asset, record["archive_inventory"], dest)
        require(set(trees) == {"state"}, "Unexpected prior-state archive inventory")
        previous = dest / "state"
        require(
            folder_signatures(previous) == record["plan"]["previous_state"],
            "Restored previous state differs",
        )
        local_state_checks(previous, PRIOR)
        yield previous


def verify_swappable(root, record):
    """Only permit recovery of an interrupted/unchanged transaction, not new work."""
    before = record["plan"]["previous_state"]
    after = record["next_state"]
    actual = state_signatures(root)
    for key, value in actual.items():
        require(
            value is None or value in (before[key], after[key]),
            f"New local changes: {key}",
        )


def restore_previous(root, record):
    verify_swappable(root, record)
    journal = cs.safe(root / TRANSACTION)
    # Prepare replacements on the project volume before touching state.
    with (
        restored_previous(root, record) as previous,
        tempfile.TemporaryDirectory(prefix=".restore-", dir=journal) as work,
    ):
        work = Path(work)
        replacement = work / "previous"
        shutil.copytree(previous, replacement)
        require(
            folder_signatures(replacement) == record["plan"]["previous_state"],
            "Restore copy differs",
        )
        # Preserve any currently installed state until all swaps succeed.
        hold = journal / ("restore-displaced-" + os.urandom(8).hex())
        hold.mkdir()
        verify_swappable(root, record)
        for key, relative in TARGETS.items():
            target = cs.safe(root / relative)
            if target.exists():
                target.rename(hold / key)
            (replacement / key).rename(target)
            cs.sync_dir(target.parent)
        require(
            state_signatures(root) == record["plan"]["previous_state"],
            "Restore failed",
        )
        # The original current state is exactly backed up; the displaced
        # corrected files can be reconstructed from the retained review.
        # Keep displaced data on disk rather than delete it during recovery.
        put(record_path(root), dict(record, status="restored"))
    return {
        "restored": PRIOR,
        "retained_displaced_state": str(hold),
        "publication_authorized": False,
    }


def activate(root, approval, *, offline=False):
    from pipeline.v2.expired_retention import locked

    with locked(root, offline), prepare(root) as (plan, old, new):
        require(
            approval == plan["approval_id"],
            "Changed activation plan; preview again",
        )
        journal = cs.safe(root / TRANSACTION)
        journal.mkdir(mode=0o700)
        # All previous bytes are stored independently of the live directories.
        trees = {"state": cs.inventory(old)}
        asset = journal / "previous.zip"
        cs.pack({"state": old}, asset, trees)
        prior_state = read(old / "operations.json")
        # This is a verified LOCAL correction, not a successful provider refresh.
        state = dict(
            prior_state,
            snapshot_id=CORRECTED,
            snapshot_changed=True,
            snapshot_bytes=plan["snapshot_bytes"],
            races=plan["full_history_races"],
            outcome="local-qualified",
            local_activation_id=approval,
            previous_success_snapshot_id=PRIOR,
            local_activated_at=datetime.now(timezone.utc).isoformat(),
        )
        put(new / "operations.json", state)
        put(new / "latest.json", {"snapshot_id": CORRECTED})
        record = {
            "schema": 1,
            "status": "prepared",
            "plan": plan,
            "archive_inventory": cs.digest(trees),
            "archive_sha256": cs.sha(asset),
            "next_state": folder_signatures(new),
        }
        with restored_previous(root, record) as restored:
            model_check(restored)
            restored_export = verify_database(
                restored / "warehouse.duckdb",
                PRIOR,
                new.parent / "verify-transport",
                prior_reference=restored / "data",
            )
            require(
                restored_export == plan["previous_database_export"],
                "Restored warehouse export differs from approved prior export",
            )
        put(record_path(root), record)
        cs.sync_dir(journal)
        require(
            state_signatures(root) == plan["previous_state"],
            "Live state changed before activation",
        )
        canonical = cs.safe(root / "local-data/snapshots" / CORRECTED)
        require(
            canonical.exists() == plan["canonical_already_present"],
            "Canonical destination changed",
        )
        if not canonical.exists():
            target = new.parent / "canonical"
            shutil.copytree(new / "data", target)
            require(
                signature(target) == plan["corrected_data"],
                "Canonical copy differs",
            )
            target.rename(canonical)
            cs.sync_dir(canonical.parent)
        displaced = journal / "originals"
        displaced.mkdir()
        try:
            for key, relative in TARGETS.items():
                target = cs.safe(root / relative)
                require(
                    signature(target) == plan["previous_state"][key],
                    f"Changed state: {key}",
                )
                target.rename(displaced / key)
                (new / key).rename(target)
                cs.sync_dir(target.parent)
            require(
                state_signatures(root) == record["next_state"],
                "Installed state differs",
            )
            files, unsafe, _ = r.scan(root)
            history = r.history(root, files, unsafe)
            require(
                not unsafe
                and not history["blocked"]
                and history["current"] == CORRECTED,
                f"Activation history not qualified: {history['blocked']}",
            )
            require(
                {OLDER, PRIOR} <= set(history["predecessors"]),
                "Prior generations not recognized",
            )
            with restored_previous(root, record):
                require(
                    folder_signatures(displaced) == plan["previous_state"],
                    "Original state changed",
                )
            put(record_path(root), dict(record, status="committed"))
        except BaseException:
            # Best effort exact restoration. On any interruption retain the journal.
            restore_previous(root, record)
            raise
        # Only redundant copies of the independently verified archive may be removed.
        require(
            shutil.rmtree.avoids_symlink_attacks,
            "Safe removal unavailable; originals retained",
        )
        require(
            folder_signatures(displaced) == plan["previous_state"],
            "Original state changed after commit",
        )
        shutil.rmtree(displaced)
        cs.sync_dir(journal)
        return {
            "activated": CORRECTED,
            "previous": PRIOR,
            "verified_predecessors": history["predecessors"],
            "activation_id": approval,
            "rollback_archive_bytes": asset.stat().st_size,
            "outcome": state["outcome"],
            "publication_authorized": False,
            "permanent_deletion_performed": False,
        }


def rollback(root, approval, *, offline=False):
    from pipeline.v2.expired_retention import locked

    with locked(root, offline):
        record = read(record_path(root))
        validate_record(record, approval)
        require(
            record["status"] in {"prepared", "committed"},
            "Activation already restored",
        )
        return restore_previous(root, record)


def qualified_gate(root, site, report_path):
    """Local expiry only: verify the exact activated full history and projection."""
    require(matches_review(root, site, report_path), "Unexpected local review paths")
    files, unsafe, _ = r.scan(root)
    history = r.history(root, files, unsafe)
    require(
        not unsafe and not history["blocked"],
        f"Retention blocked: {history['blocked']} / {unsafe[:5]}",
    )
    require(
        history["current"] == CORRECTED,
        "Activate the corrected local generation first",
    )
    require(
        {OLDER, PRIOR} <= set(history["predecessors"]),
        "Missing verified predecessors",
    )
    record = read(record_path(root))
    approval = record["plan"]["approval_id"]
    plan = validate_record(record, approval)
    require(record["status"] == "committed", "Activation is not committed")
    state = read(root / "local-data/operations.json")
    require(
        state["snapshot_id"] == CORRECTED
        and state["outcome"] == "local-qualified"
        and state["local_activation_id"] == approval,
        "No matching locally qualified activation; do not expire data",
    )
    require(
        state_signatures(root) == record["next_state"],
        "Activated local state changed; requalify before expiry",
    )
    with restored_previous(root, record) as previous:
        require(previous.is_dir(), "Previous-state restoration missing")
    meta, events, _, rosters, _ = check_snapshot(root / "frontend/public/data")
    protected = set(window(events))
    # Protect EVERY verified predecessor, including any not in this review.
    for key in history["predecessors"]:
        _, previous_events, *_ = check_snapshot(root / "local-data/snapshots" / key)
        protected.update(window(previous_events))
    protected.update(verify_prior_review(root)["seasons"])
    require(
        set(plan["protected_seasons"]) <= protected,
        "Previously protected seasons changed",
    )
    model = read(root / "frontend/public/research-model.json")
    website, report = verify_review(root, meta, events, model)
    require(website == plan["candidate_sha256"], "Reviewed website changed")
    require(
        verify_active_measurements(root, events, rosters, report)
        == plan["archive_audit_sha256"],
        "Active measurements changed; requalify",
    )
    # Reconstruct ML inputs without measurement archives on every expiry gate.
    model_check(root / "frontend/public")
    return history, sorted(protected), CANDIDATE
