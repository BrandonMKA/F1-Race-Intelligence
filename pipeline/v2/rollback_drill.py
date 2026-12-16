"""Rehearse weekly recovery with synthetic data in a new isolated directory."""

import argparse
import hashlib
import json
import shutil
import tempfile
from datetime import datetime
from pathlib import Path

FILES = ("warehouse.duckdb", "operations.json", "checkpoint.json")
LIMIT = 100_000_000


def fingerprint(root):
    root = Path(root)
    if root.is_symlink() or not root.is_dir():
        raise ValueError("Unsafe state directory")
    paths = [root / name for name in FILES]
    if any(p.is_symlink() or not p.is_file() for p in paths):
        raise ValueError("Missing or unsafe state file")
    if sum(p.stat().st_size for p in paths) > LIMIT:
        raise ValueError("Retained state exceeds 100 MB")
    return {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in paths}


def restore_copy(source, destination, *, verify=None):
    """Copy only retained files; validate before exposing a new directory."""
    if verify is None:
        from pipeline.v2.weekly_gate import restore

        verify = restore
    source, destination = Path(source), Path(destination)
    if destination.exists() or destination.is_symlink():
        raise ValueError("Recovery destination must not exist")
    if not destination.parent.is_dir() or destination.parent.is_symlink():
        raise ValueError("Unsafe recovery parent")
    before = fingerprint(source)
    verify(source)
    with tempfile.TemporaryDirectory(dir=destination.parent) as work:
        candidate = Path(work) / "state"
        candidate.mkdir()
        for name in FILES:
            shutil.copyfile(source / name, candidate / name)
        if fingerprint(candidate) != before or fingerprint(source) != before:
            raise ValueError("State changed during recovery")
        verify(candidate)
        if destination.exists() or destination.is_symlink():
            raise ValueError("Recovery destination appeared during copy")
        candidate.rename(destination)
    return before


def seed(root):
    import duckdb

    from pipeline.v2.operations import EASTERN, run
    from pipeline.v2.weekly_gate import seal

    root.mkdir()
    now = datetime(2025, 2, 3, 6, tzinfo=EASTERN)
    schema = Path(__file__).resolve().parents[2] / "database/warehouse.sql"
    with duckdb.connect(str(root / FILES[0])) as db:
        db.execute(schema.read_text())
        db.execute(
            "INSERT INTO race_session VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            [
                2025,
                1,
                "Race",
                "Synthetic GP",
                now,
                "fixture",
                now,
                "a" * 64,
                1,
                1,
                None,
            ],
        )
        db.execute(
            "INSERT INTO race_result (season, round_number, session_name, "
            "driver_code, constructor_name, grid_position, finish_position, points) "
            "VALUES (2025,1,'Race','ABC','Fixture Team',2,1,25)"
        )
        db.execute(
            "INSERT INTO race_lap (season,round_number,session_name,driver_code,"
            "lap_number,lap_time_ms) VALUES (2025,1,'Race','ABC',1,90000)"
        )
    if run(root, "manual", now, refresh=lambda *_: 0) != "success":
        raise RuntimeError("Synthetic refresh failed")
    seal(root)


def rehearse(retained, scratch):
    import duckdb

    from pipeline.v2.operations import EASTERN, run
    from pipeline.v2.weekly_gate import restore, seal

    retained, scratch = Path(retained), Path(scratch)
    if scratch.exists() or scratch.is_symlink():
        raise ValueError("Drill directory must be new")
    scratch.mkdir()
    original = fingerprint(retained)
    failed = scratch / "failed"
    restore_copy(retained, failed)
    monday = datetime(2025, 2, 10, 6, tzinfo=EASTERN)
    tuesday = datetime(2025, 2, 11, 6, tzinfo=EASTERN)
    if run(failed, "manual", monday, refresh=lambda *_: 2) != "incomplete":
        raise RuntimeError("Failed refresh was not rejected")
    try:
        restore(failed)
    except ValueError:
        pass
    else:
        raise RuntimeError("Incomplete state incorrectly accepted")
    regression = scratch / "regression"
    restore_copy(retained, regression)
    with duckdb.connect(str(regression / FILES[0])) as db:
        db.execute("DELETE FROM race_lap")
        db.execute("UPDATE race_session SET lap_count=0")
    run(regression, "manual", monday, refresh=lambda *_: 0)
    try:
        seal(regression)
    except ValueError as exc:
        if "Coverage regression" not in str(exc):
            raise
    else:
        raise RuntimeError("Coverage regression incorrectly accepted")
    recovered = scratch / "recovered"
    restore_copy(retained, recovered)
    if run(recovered, "0 11 * * 1,2", tuesday, refresh=lambda *_: 0) != "success":
        raise RuntimeError("Tuesday recovery did not run")
    seal(recovered)
    restore(recovered)
    if run(recovered, "0 11 * * 1,2", tuesday) != "skipped":
        raise RuntimeError("Duplicate weekly refresh was not skipped")
    if fingerprint(retained) != original:
        raise RuntimeError("Retained state changed during rehearsal")
    return {
        "synthetic_only": True,
        "retained_unchanged": True,
        "incomplete_rejected": True,
        "regression_rejected": True,
        "tuesday_recovered": True,
        "duplicate_skipped": True,
        "publication_authorized": False,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    # Always generate the seed; never accept a real archive as CLI input.
    root = args.output
    if root.exists() or root.is_symlink():
        parser.error("Output directory must not exist")
    root.mkdir(parents=True)
    seed(root / "seed")
    restore_copy(root / "seed", root / "retained")
    print(json.dumps(rehearse(root / "retained", root / "drill"), indent=2))


if __name__ == "__main__":
    main()
