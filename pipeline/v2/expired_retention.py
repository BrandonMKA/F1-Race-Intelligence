"""Explicit, offline expiry of verified historical measurement directories."""

import argparse
import contextlib
import fcntl
import io
import json
import os
import re
import shutil
import stat
import subprocess
import tempfile
from contextlib import contextmanager
from pathlib import Path

from pipeline.v2 import retention as r
from pipeline.v2.archive_audit import check_snapshot
from pipeline.v2.capabilities import window
from pipeline.v2.compact_release_audit import audit, load_report

BASES = ("frontend/telemetry-packed", "local-data/full-telemetry")
KEY = re.compile(r"[0-9a-f]{64}")
EVENT = re.compile(r"\d{4}-\d{2,3}-race")


def safe(root, path):
    path = Path(os.path.abspath(root / path))
    if not path.is_relative_to(root) or any(
        p.is_symlink() for p in (path, *path.parents)
    ):
        raise ValueError("Unsafe path")
    return path


def tree(root, folder):
    """Fingerprint every regular file; refuse links, special files and hardlinks."""
    base = safe(root, folder)
    if not base.is_dir():
        raise ValueError(f"Missing directory: {folder}")
    rows = []
    for path in sorted(base.rglob("*")):
        info = path.lstat()
        if stat.S_ISDIR(info.st_mode):
            continue
        if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
            raise ValueError(f"Unsafe measurement: {path}")
        relative = path.relative_to(base).as_posix()
        if not re.fullmatch(
            r"(?:[A-Z0-9]{3}-[1-9]\d{0,2}\.(?:pack|json\.gz)|"
            r"[A-Z0-9]{3}-availability\.json|circuit-\d+-[A-Z0-9]{3}\.pack|"
            r"circuit-manifest\.pack)",
            relative,
        ):
            raise ValueError(f"Unrecognized measurement: {path}")
        rows.append(
            {
                "path": path.relative_to(base).as_posix(),
                "bytes": info.st_size,
                "sha256": r.checksum(root, path.relative_to(root).as_posix(), info),
            }
        )
    return rows


def untracked(root, path):
    tracked = subprocess.run(
        ["git", "ls-files", "--", path], cwd=root, capture_output=True, check=True
    )
    ignored = subprocess.run(
        ["git", "check-ignore", "-q", "--", path], cwd=root, check=False
    )
    if tracked.stdout or ignored.returncode != 0:
        raise ValueError(f"Not an ignored, untracked directory: {path}")


def gate(root, site, report_path):
    from pipeline.v2.retention_activation import matches_review, qualified_gate

    if matches_review(root, site, report_path):
        return qualified_gate(root, site, report_path)
    files, unsafe, _ = r.scan(root)
    history = r.history(root, files, unsafe)
    if unsafe or history["blocked"]:
        raise ValueError(f"Retention blocked: {history['blocked']} / {unsafe[:5]}")
    current = history["current"]
    state = json.loads(safe(root, "local-data/operations.json").read_bytes())
    if state.get("outcome") != "success" or state.get("snapshot_id") != current:
        raise ValueError("Current generation has no matching successful refresh")
    model = safe(root, "frontend/public/research-model.json")
    if not model.is_file():
        raise ValueError("Missing matching research model")
    r.verify_model(model, current)
    # Demonstrate model reconstruction without access to any measurement tree.
    from pipeline.v2.research_model import build

    with tempfile.TemporaryDirectory() as scratch:
        isolated = Path(scratch)
        shutil.copytree(root / "frontend/public/data", isolated / "data")
        with contextlib.redirect_stdout(io.StringIO()):
            build(isolated)
        if json.loads((isolated / "research-model.json").read_bytes()) != json.loads(
            model.read_bytes()
        ):
            raise ValueError("Isolated research model differs from staged model")
    report = load_report(safe(root, report_path))
    if report["snapshot_id"] != current or report["seasons"] != history["seasons"]:
        raise ValueError("Compact review does not match current window")
    audit(safe(root, site), report, report["candidate_id"])
    protected = set(history["seasons"])
    # Conservatively protect every verified predecessor's advanced window.
    for key in history["predecessors"]:
        _, events, *_ = check_snapshot(safe(root, f"local-data/snapshots/{key}"))
        protected.update(window(events))
    return history, sorted(protected), report["candidate_id"]


def plan(root, site, report_path):
    history, protected, release = gate(root, site, report_path)
    entries = []
    for event in sorted(history["historical_events"]):
        if not EVENT.fullmatch(event) or int(event[:4]) in protected:
            continue
        for base in BASES:
            name = f"{base}/{event}"
            path = safe(root, name)
            if not path.exists():
                continue
            untracked(root, name)
            rows = tree(root, name)
            if rows:
                entries.append({"directory": name, "files": rows})
    value = {
        "snapshot": history["current"],
        "protected_seasons": protected,
        "compact_candidate": release,
        "site": site,
        "report": report_path,
        "entries": entries,
        "bytes": sum(f["bytes"] for e in entries for f in e["files"]),
    }
    return value | {"approval_id": r.digest(value)}


@contextmanager
def locked(root, offline):
    if not offline:
        raise ValueError("Stop all writers and confirm offline operation")
    with r.directory(root, "local-data") as fd:
        flags = os.O_RDONLY | os.O_NOFOLLOW
        with os.fdopen(
            os.open(".performance-acquisition.lock", flags, dir_fd=fd), "rb"
        ) as lock:
            if not stat.S_ISREG(os.fstat(lock.fileno()).st_mode):
                raise ValueError("Unsafe lock")
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            yield


def quarantine(root, approved, site, report_path, *, offline=False):
    with locked(root, offline):
        value = plan(root, site, report_path)
        if not value["entries"] or approved != value["approval_id"]:
            raise ValueError("Empty or changed plan")
        target = safe(root, f".review/expired-{approved}")
        target.mkdir(mode=0o700)
        # Write the complete recovery manifest before moving anything.
        with (target / "plan.json").open("x") as stream:
            json.dump(value, stream, indent=2)
            stream.flush()
            os.fsync(stream.fileno())
        for i, entry in enumerate(value["entries"]):
            path = entry["directory"]
            if tree(root, path) != entry["files"]:
                raise ValueError("Source changed; retain quarantine for restoration")
            untracked(root, path)
            with r.directory(root, Path(path).parent) as src, r.directory(
                root, target.relative_to(root)
            ) as dst:
                os.rename(Path(path).name, str(i), src_dir_fd=src, dst_dir_fd=dst)
        return {
            "location": str(target.relative_to(root)),
            "quarantined_bytes": value["bytes"],
            "recovered_bytes": 0,
        }


def read_quarantine(root, approved):
    if not KEY.fullmatch(approved):
        raise ValueError("Invalid approval ID")
    target = safe(root, f".review/expired-{approved}")
    value = json.loads(safe(root, target / "plan.json").read_bytes())
    payload = {k: v for k, v in value.items() if k != "approval_id"}
    if value["approval_id"] != approved or r.digest(payload) != approved:
        raise ValueError("Changed quarantine manifest")
    names = set()
    for entry in value["entries"]:
        name = entry["directory"]
        base, _, event = name.rpartition("/")
        if base not in BASES or not EVENT.fullmatch(event) or name in names:
            raise ValueError("Invalid quarantine directory")
        names.add(name)
    return target, value


def restore(root, approved, *, offline=False):
    with locked(root, offline):
        target, value = read_quarantine(root, approved)
        moves = []
        for i, entry in enumerate(value["entries"]):
            src = safe(root, target / str(i))
            dst = safe(root, entry["directory"])
            if src.exists():
                if dst.exists() or tree(root, src) != entry["files"]:
                    raise ValueError("Restore conflict or changed quarantine")
                moves.append((src, dst))
            elif not dst.exists() or tree(root, dst) != entry["files"]:
                raise ValueError("Missing or changed original")
        for src, dst in moves:
            src.rename(dst)
        return {"restored_directories": len(moves), "recovered_bytes": 0}


def purge(root, approved, *, offline=False):
    with locked(root, offline):
        target, value = read_quarantine(root, approved)
        history, protected, release = gate(root, value["site"], value["report"])
        if (
            history["current"] != value["snapshot"]
            or release != value["compact_candidate"]
        ):
            raise ValueError("Generation changed; restore and replan")
        for i, entry in enumerate(value["entries"]):
            name = entry["directory"]
            event = Path(name).name
            if event not in history["historical_events"] or int(event[:4]) in protected:
                raise ValueError("Recording is now protected")
            if (
                safe(root, name).exists()
                or tree(root, target / str(i)) != entry["files"]
            ):
                raise ValueError("Quarantine incomplete or changed")
        if not shutil.rmtree.avoids_symlink_attacks:
            raise ValueError("Safe directory removal unavailable")
        for i in range(len(value["entries"])):
            shutil.rmtree(target / str(i))
        # Keep the manifest as an audit receipt; no other paths are removed.
        return {"recovered_bytes": value["bytes"], "approval_id": approved}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "action",
        choices=(
            "activate-plan",
            "activate",
            "restore-activation",
            "plan",
            "quarantine",
            "restore",
            "purge",
        ),
    )
    parser.add_argument("--site")
    parser.add_argument("--report")
    parser.add_argument("--approval")
    parser.add_argument("--offline-confirmed", action="store_true")
    args = parser.parse_args()
    root = r.ROOT
    if args.action in {"plan", "quarantine"} and not (args.site and args.report):
        parser.error("Provide --site and --report for a qualified compact review")
    if args.action not in {"plan", "activate-plan"} and not (
        args.approval and KEY.fullmatch(args.approval)
    ):
        parser.error("Provide exact --approval ID")
    if args.action in {"activate-plan", "activate", "restore-activation"}:
        from pipeline.v2 import retention_activation as activation

        if args.action == "activate-plan":
            result = activation.activation_plan(root)
        else:
            operation = (
                activation.activate
                if args.action == "activate"
                else activation.rollback
            )
            result = operation(root, args.approval, offline=args.offline_confirmed)
    elif args.action == "plan":
        result = plan(root, args.site, args.report)
    elif args.action == "quarantine":
        result = quarantine(
            root, args.approval, args.site, args.report, offline=args.offline_confirmed
        )
    else:
        operation = restore if args.action == "restore" else purge
        result = operation(root, args.approval, offline=args.offline_confirmed)
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
