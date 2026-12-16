"""Check retained weekly state and reject regressions before artifact upload."""

import argparse
import hashlib
import json
from pathlib import Path

from pipeline.v2.archive_audit import check_snapshot
from pipeline.v2.capabilities import check_history, coverage_counts, window
from pipeline.v2.operations import read_state, write_state

FILES = ("operations.json", "warehouse.duckdb")
MAX_STATE = 100_000_000


def identity(root):
    paths = [root / name for name in FILES]
    if any(p.is_symlink() or not p.is_file() or not p.stat().st_size for p in paths):
        raise ValueError("Missing or invalid weekly state")
    if sum(p.stat().st_size for p in paths) > MAX_STATE:
        raise ValueError("State exceeds 100 MB")
    return {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in paths}


def restore(root, bootstrap=False):
    checkpoint = root / "checkpoint.json"
    if bootstrap and not any((root / f).exists() for f in (*FILES, checkpoint.name)):
        return
    record = json.loads(checkpoint.read_text())
    if set(record.get("analytics", {})) != set(record["inventory"]):
        raise ValueError("Requalify missing or incomplete historical baseline")
    if record["files"] != identity(root):
        raise ValueError("Retained state checksum mismatch")
    state = read_state(root / "operations.json")
    if (
        not valid_outcome(state, record)
        or state["snapshot_id"] != record["snapshot"]
        or not record["inventory"]
        or state["races"] != len(record["inventory"])
    ):
        raise ValueError("Inconsistent checkpoint")


def compare(previous, current):
    for key, before in previous.items():
        after = current.get(key)
        if not after or any(a < b for a, b in zip(after, before, strict=True)):
            raise ValueError(f"Coverage regression in {key}")


def valid_outcome(state, record):
    if state.get("outcome") == "success":
        return True
    key = state.get("local_activation_id", "")
    return (
        state.get("outcome") == "local-qualified"
        and isinstance(key, str)
        and len(key) == 64
        and not (set(key) - set("0123456789abcdef"))
        and record.get("local_activation_id") == key
    )


def seal(root, *, local_seed=False):
    files = identity(root)
    state = read_state(root / "operations.json")
    snapshot = state["snapshot_id"]
    if (
        not valid_outcome(
            state,
            (
                {"local_activation_id": state.get("local_activation_id")}
                if local_seed
                else {}
            ),
        )
        or len(snapshot) != 64
        or set(snapshot) - set("0123456789abcdef")
    ):
        raise ValueError("Invalid candidate state")
    manifest, events, inventory, _, size = check_snapshot(root / "snapshots" / snapshot)
    if (
        manifest["snapshot_id"] != snapshot
        or len(inventory) != state["races"]
        or size != state["snapshot_bytes"]
    ):
        raise ValueError("Candidate state mismatch")
    checkpoint = root / "checkpoint.json"
    counts = coverage_counts(events)
    if checkpoint.exists():
        previous = json.loads(checkpoint.read_text())
        compare(previous["inventory"], inventory)
        if set(previous.get("analytics", {})) != set(previous["inventory"]):
            raise ValueError("Requalify legacy checkpoint before rotation")
        check_history(previous["analytics"], counts)
    record = dict(
        snapshot=snapshot,
        files=files,
        inventory=inventory,
        analytics=counts,
        candidate_seasons=window(events),
    )
    if local_seed and state.get("outcome") == "local-qualified":
        record["local_activation_id"] = state["local_activation_id"]
    payload = json.dumps(record, sort_keys=True, indent=2) + "\n"
    if (
        sum((root / name).stat().st_size for name in FILES) + len(payload.encode())
        > MAX_STATE
    ):
        raise ValueError("State exceeds 100 MB including checkpoint")
    write_state(checkpoint, record)
    print(f"Verified candidate {snapshot}, {len(inventory)} races, {size} bytes")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["restore", "seal"])
    parser.add_argument("--bootstrap", action="store_true")
    parser.add_argument("--root", type=Path, required=True)
    args = parser.parse_args()
    if args.action == "restore":
        restore(args.root, args.bootstrap)
    else:
        seal(args.root)
