"""Lossless cold retention of explicitly allowlisted inactive local artifacts."""

import argparse
import json
import shutil
import stat
import tempfile
from pathlib import Path

from pipeline.v2 import cold_storage as cs
from pipeline.v2 import retention

# Keep active data, canonical snapshots, qualified site, and portable seed hot.
# Historical D7/D9 tools and migration drills require restoration before reuse.
ITEMS = {
    "d9": ".review/d9-rollback",
    "d7": ".review/d7-recovery",
    "drill": ".review/recovery-001",
    "inventory": ".review/d5-cleanup-paths.jsonl",
    "reviewed-db": ".review/rotation-reviewed.duckdb",
    "old-db": "local-data/warehouse-backup-20261214-115509.duckdb",
    "migration-db": "local-data/warehouse-before-v2-20261214-103040.duckdb",
}
BASE = ".review/closeout-storage"


def require(condition, message):
    if not condition:
        raise ValueError(message)


def tree(path):
    path = cs.safe(path)
    if path.is_dir():
        return "directory", cs.inventory(path)
    info = path.lstat()
    require(stat.S_ISREG(info.st_mode) and info.st_nlink == 1, "Unsafe archive input")
    return "file", {
        "files": {
            path.name: {
                "sha256": cs.sha(path),
                "bytes": info.st_size,
                "mode": stat.S_IMODE(info.st_mode),
            }
        },
        "dirs": {},
        "mode": 0o700,
    }


def pins(root):
    from pipeline.v2.retention_activation import qualified_gate
    from pipeline.v2.weekly_rehearsal import expiry_receipt, seed_inputs

    history, seasons, candidate = qualified_gate(
        root,
        ".review/two-season-qualified/site",
        ".review/two-season-qualified/delivery.json",
    )
    asset, _ = seed_inputs(root)
    receipt = expiry_receipt(root)
    require(receipt["manifest_payloads_absent"], "Historical expiry not verified")
    return {
        "snapshot": history["current"],
        "predecessors": sorted(history["predecessors"]),
        "seasons": seasons,
        "candidate": candidate,
        "seed": cs.sha(asset),
        "expiry": receipt["approval"],
    }


def plan(root, *, verify=pins):
    root = cs.safe(root)
    base = cs.safe(root / BASE)
    require(not base.exists() or base.is_dir(), "Invalid archive base")
    require(
        not list(base.glob(".transaction-*")) and not list(base.glob("*/held")),
        "Interrupted archive staging; inspect or restore first",
    )
    rows = {}
    blocked = []
    for label, relative in ITEMS.items():
        path = cs.safe(root / relative)
        if not path.exists():
            continue
        try:
            cs.ignored(root, path)
            require(not Path(str(path) + ".wal").exists(), "Database WAL present")
            kind, inventory = tree(path)
            rows[label] = {"path": relative, "kind": kind, "inventory": inventory}
        except (OSError, ValueError) as exc:
            blocked.append({"path": relative, "reason": str(exc)})
    value = {
        "schema": 1,
        "pins": verify(root),
        "rows": rows,
        "blocked": blocked,
        "source_bytes": sum(cs.size(r["inventory"]) for r in rows.values()),
        "publication_authorized": False,
        "measurement_expiry_authorized": False,
    }
    value["approval_id"] = cs.digest(value)
    return value


def read_archive(root, approval):
    require(cs.KEY.fullmatch(approval), "Invalid archive ID")
    folder = cs.safe(root / BASE / approval)
    record = json.loads(cs.safe(folder / "receipt.json").read_bytes())
    value = dict(record["plan"])
    require(
        value.pop("approval_id") == approval and cs.digest(value) == approval,
        "Archive plan mismatch",
    )
    require(
        all(
            label in ITEMS
            and row["path"] == ITEMS[label]
            and row["kind"] in ("file", "directory")
            for label, row in value["rows"].items()
        ),
        "Unexpected restore path",
    )
    trees = {label: row["inventory"] for label, row in value["rows"].items()}
    asset = cs.safe(folder / "archive.zip")
    require(cs.sha(asset) == record["archive_sha256"], "Archive checksum mismatch")
    require(
        cs.digest(trees) == record["inventory_sha256"], "Archive inventory mismatch"
    )
    return folder, record, asset, trees


def archive(root, approval, *, verify=pins):
    root = cs.safe(root)
    value = plan(root, verify=verify)
    require(
        value["approval_id"] == approval and value["rows"] and not value["blocked"],
        "Changed, empty or blocked archive plan",
    )
    base = cs.safe(root / BASE)
    cs.ignored(root, base)
    base.mkdir(exist_ok=True)
    target = cs.safe(base / approval)
    require(not target.exists(), "Archive already exists; restore or inspect it")
    require(shutil.rmtree.avoids_symlink_attacks, "Safe directory removal unavailable")
    with tempfile.TemporaryDirectory(prefix=".transaction-", dir=base) as temp:
        work = Path(temp)
        staged = work / "archive"
        staged.mkdir()
        trees = {label: row["inventory"] for label, row in value["rows"].items()}
        sources = {}
        for label, row in value["rows"].items():
            source = root / row["path"]
            if row["kind"] == "file":
                wrapper = work / label
                wrapper.mkdir(mode=0o700)
                wrapper.chmod(0o700)
                shutil.copy2(source, wrapper / source.name)
                source = wrapper
            sources[label] = source
        asset = staged / "archive.zip"
        cs.pack(sources, asset, trees)
        cs.unpack(asset, cs.digest(trees), work / "verified")
        checksum = cs.sha(asset)
        record = {
            "plan": value,
            "archive_sha256": checksum,
            "inventory_sha256": cs.digest(trees),
        }
        cs.write_json(staged / "receipt.json", record)
        saved = value["source_bytes"] - sum(p.stat().st_size for p in staged.iterdir())
        if saved <= 0:
            return {"status": "no_savings", "saved_bytes": 0}
        # Recheck all inputs before publishing or moving anything. Staging itself
        # is excluded from this check because it is our own transaction.
        for label, row in value["rows"].items():
            path = root / row["path"]
            cs.ignored(root, path)
            require(tree(path) == (row["kind"], trees[label]), "Archive source changed")
        require(verify(root) == value["pins"], "Protected generation changed")
        staged.rename(target)
        cs.sync_dir(base)
        _, _, published, _ = read_archive(root, approval)
        require(cs.sha(published) == checksum, "Published archive changed")
        held = target / "held"
        held.mkdir()
        moved = []
        try:
            for label, row in value["rows"].items():
                path = cs.safe(root / row["path"])
                require(
                    tree(path) == (row["kind"], trees[label]),
                    "Source changed before move",
                )
                path.rename(held / label)
                moved.append((path, held / label))
                cs.sync_dir(path.parent)
                cs.sync_dir(held)
            require(
                verify(root) == value["pins"],
                "Protected state changed after relocation",
            )
            for label, row in value["rows"].items():
                moved_path = held / label
                if row["kind"] == "file":
                    info = moved_path.lstat()
                    original = trees[label]["files"][Path(row["path"]).name]
                    require(
                        stat.S_ISREG(info.st_mode)
                        and info.st_nlink == 1
                        and info.st_size == original["bytes"]
                        and stat.S_IMODE(info.st_mode) == original["mode"]
                        and cs.sha(moved_path) == original["sha256"],
                        "Held file changed",
                    )
                else:
                    require(
                        cs.inventory(moved_path) == trees[label], "Held tree changed"
                    )
        except BaseException:
            for path, old in reversed(moved):
                if not path.exists():
                    old.rename(path)
            raise
        # The complete verified independent archive remains available even if
        # removal of these redundant extracted copies is interrupted.
        shutil.rmtree(held)
        cs.sync_dir(target)
    return {
        "status": "archived",
        "approval_id": approval,
        "saved_bytes": saved,
        "archive_bytes": published.stat().st_size,
        "restorable_paths": [row["path"] for row in value["rows"].values()],
        "measurement_expiry_performed": False,
        "publication_authorized": False,
    }


def restore(root, approval):
    root = cs.safe(root)
    folder, record, asset, trees = read_archive(root, approval)
    rows = record["plan"]["rows"]
    with tempfile.TemporaryDirectory(prefix=".restore-", dir=folder) as temp:
        dest = Path(temp) / "trees"
        cs.unpack(asset, record["inventory_sha256"], dest)
        for label, row in rows.items():
            path = cs.safe(root / row["path"])
            require(path.parent.is_dir(), "Missing restore parent")
            cs.ignored(root, path)
            if path.exists():
                require(
                    tree(path) == (row["kind"], trees[label]),
                    "Restore destination changed",
                )
        require(
            cs.sha(asset) == record["archive_sha256"], "Archive changed during restore"
        )
        for label, row in rows.items():
            path = cs.safe(root / row["path"])
            if not path.exists():
                source = dest / label
                if row["kind"] == "file":
                    source = source / path.name
                source.rename(path)
                cs.sync_dir(path.parent)
            require(tree(path) == (row["kind"], trees[label]), "Restored path differs")
    return {"restored": [r["path"] for r in rows.values()], "archive_retained": True}


def storage(root):
    files, unsafe, _ = retention.scan(root)
    total = sum(info.st_size for info in files.values())
    return {
        "logical_bytes": total,
        "target_bytes": 950_000_000,
        "over_target_bytes": max(0, total - 950_000_000),
        "unsafe_paths": unsafe,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("plan", "archive", "restore", "status"))
    parser.add_argument("--approval")
    parser.add_argument("--offline-confirmed", action="store_true")
    args = parser.parse_args()
    root = Path.cwd().resolve(strict=True)
    if args.action == "status":
        result = storage(root)
    elif args.action == "plan":
        result = plan(root)
        # Keep complete inventory fingerprinted, but don't print thousands of files.
        result = {
            **result,
            "rows": {
                label: {
                    "path": row["path"],
                    "kind": row["kind"],
                    "bytes": cs.size(row["inventory"]),
                }
                for label, row in result["rows"].items()
            },
        }
    else:
        if not args.approval or not args.offline_confirmed:
            parser.error("Exact approval and offline confirmation required")
        from pipeline.v2.expired_retention import locked
        from pipeline.v2.recovery_objects import store_lock

        with locked(root, True), store_lock(root / ".review"):
            result = (archive if args.action == "archive" else restore)(
                root, args.approval
            )
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
