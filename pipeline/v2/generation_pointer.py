"""Promote retained local recovery generations; never publish or prune."""

import argparse
import fcntl
import hashlib
import json
import os
import re
import tempfile
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path

from pipeline.v2.capabilities import check_history
from pipeline.v2.rollback_drill import fingerprint

KEY = re.compile(r"[a-f0-9]{64}")


def safe(path):
    path = Path(os.path.abspath(path))
    if any(p.is_symlink() for p in (path, *path.parents)):
        raise ValueError("Unsafe generation path")
    return path


def key_valid(key):
    return isinstance(key, str) and KEY.fullmatch(key) is not None


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True).encode()).hexdigest()


def load_generation(store, key):
    if not key_valid(key):
        raise ValueError("Invalid generation identity")
    source = safe(store / key)
    proof = safe(source / "qualification.json")
    report = json.loads(proof.read_bytes())
    plan = report["delivery"]
    from pipeline.v2.recovery_objects import checkpoint_source

    with checkpoint_source(store, key) as state_source:
        if (
            digest({"state": report["state"], "delivery": plan}) != key
            or report["approval_id"] != key
            or fingerprint(state_source) != report["state"]
            or plan["profile"] != "public"
            or not 0 < plan["bytes"] < 500_000_000
        ):
            raise ValueError("Changed or unqualified retained generation")
        # Reuse the existing checkpoint validator; no warehouse is modified.
        from pipeline.v2.weekly_gate import restore

        restore(state_source)
        checkpoint = json.loads((state_source / "checkpoint.json").read_bytes())
        state = json.loads((state_source / "operations.json").read_bytes())
        from pipeline.v2.weekly_projection import validate_delivery

        validate_delivery(plan, checkpoint)
        if state["snapshot_id"] != checkpoint["snapshot"]:
            raise ValueError("Delivery and checkpoint disagree")
        timestamp = datetime.fromisoformat(state["last_success"])
        if timestamp.tzinfo is None or timestamp.utcoffset() is None:
            raise ValueError("Missing refresh timezone")
        return {
            "checkpoint": checkpoint,
            "plan": plan,
            "time": timestamp,
            "state": report["state"],
        }


def read_pointer(root):
    path = safe(root / "generation-pointer.json")
    if not path.exists():
        return {"revision": 0, "active": None, "history": []}
    value = json.loads(path.read_bytes())
    history = value["history"]
    if (
        type(value["revision"]) is not int
        or value["revision"] != len(history)
        or not history
        or any(not key_valid(entry["key"]) for entry in history)
        or any(entry["action"] not in {"promote", "rollback"} for entry in history)
        or value["active"] != history[-1]["key"]
    ):
        raise ValueError("Invalid generation pointer")
    return value


def advance(root, key, expected_revision, *, rollback=False, loader=load_generation):
    root = safe(root)
    current = read_pointer(root)
    if current["revision"] != expected_revision:
        raise ValueError("Stale expected revision")
    if key == current["active"]:
        raise ValueError("Generation already active")
    previous = {item["key"] for item in current["history"]}
    candidate = loader(safe(root / "retained"), key)
    if rollback:
        if key not in previous:
            raise ValueError("Rollback target was never active")
        if (
            loader is load_generation
            and safe(root / "retained" / key / "object-storage.json").is_file()
        ):
            from pipeline.v2.recovery_objects import verify_retained

            verify_retained(root, key, candidate["state"])
    elif current["active"]:
        if key in previous:
            raise ValueError("Use explicit rollback for a previous generation")
        old = loader(safe(root / "retained"), current["active"])
        if candidate["time"] <= old["time"]:
            raise ValueError("Candidate is not a newer successful refresh")
        check_history(
            old["checkpoint"]["analytics"], candidate["checkpoint"]["analytics"]
        )
        if candidate["plan"]["seasons"][-1] < old["plan"]["seasons"][-1]:
            raise ValueError("Season window regression")
        # Compare detail counts only for events still eligible in both windows.
        before, after = old["plan"]["events"], candidate["plan"]["events"]
        for event in before:
            if int(event[:4]) not in candidate["plan"]["seasons"]:
                continue
            if event not in after:
                raise ValueError(f"Missing eligible detail event: {event}")
            if any(after[event].get(k, -1) < n for k, n in before[event].items()):
                raise ValueError(f"Detailed coverage regression: {event}")
    return {
        "revision": expected_revision + 1,
        "active": key,
        "history": current["history"]
        + [{"key": key, "action": "rollback" if rollback else "promote"}],
    }


@contextmanager
def locked(root):
    lock = safe(root / ".generation.lock")
    fd = os.open(lock, os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        yield
    finally:
        os.close(fd)


def apply(root, key, expected_revision, *, rollback=False, loader=load_generation):
    root = safe(root)
    with locked(root):
        value = advance(root, key, expected_revision, rollback=rollback, loader=loader)
        fd, name = tempfile.mkstemp(prefix=".generation-", dir=root)
        try:
            with os.fdopen(fd, "w") as stream:
                json.dump(value, stream, indent=2, sort_keys=True)
                stream.write("\n")
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(name, root / "generation-pointer.json")
        finally:
            if os.path.exists(name):
                os.unlink(name)
    return value


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("status", "promote", "rollback", "restore"))
    parser.add_argument("--root", type=Path, default=Path("weekly-state"))
    parser.add_argument("--key")
    parser.add_argument("--expected-revision", type=int)
    parser.add_argument("--destination", type=Path)
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    root = safe(args.root)
    if args.action == "status":
        result = read_pointer(root)
    elif args.action == "restore":
        if not args.destination or not args.apply:
            parser.error("Restore requires --destination and --apply")
        from pipeline.v2.weekly_candidate import recover

        with locked(root):
            key = read_pointer(root)["active"]
            load_generation(root / "retained", key)
            recover(root / "retained", key, safe(args.destination))
        result = {"restored": key}
    else:
        if not key_valid(args.key) or args.expected_revision is None:
            parser.error("Provide --key and --expected-revision")
        operation = apply if args.apply else advance
        result = operation(
            root, args.key, args.expected_revision, rollback=args.action == "rollback"
        )
    print(
        json.dumps(
            {
                "local_only": True,
                "publication_authorized": False,
                "applied": args.apply,
                **result,
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
