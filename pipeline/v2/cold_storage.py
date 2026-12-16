"""Lossless cold storage for immutable analytical snapshots and old review builds.

Never expire measurements, activate a generation, or publish. Preview by default.
Cold archives are self-contained, content-addressed and restorable offline.
"""

import argparse
import fcntl
import hashlib
import json
import os
import re
import shutil
import stat
import subprocess
import tempfile
import zipfile
from contextlib import contextmanager
from pathlib import Path, PurePosixPath

KEY = re.compile(r"[0-9a-f]{64}")
CANDIDATE = "50d10bce634152773aa5703a25f8ba71c9788a890de47b639d27fa6d7643f220"
CORRECTED = "80535a7dae4d27d28677f41aecc1fece92055d59eed0c18a2f682f192ead4612"
RECEIPT = ".cold-snapshot.json"
PAYLOAD = ".cold-snapshot.zip"
LIMIT = 1_000_000_000
MAX_FILES = 200_000
REVIEW_NAMES = {"static-delivery", "two-season-shell", "two-season-compact"}


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":")).encode()


def digest(value):
    return hashlib.sha256(canonical(value)).hexdigest()


def safe(path):
    path = Path(os.path.abspath(path))
    if any(p.is_symlink() for p in (path, *path.parents)):
        raise ValueError(f"Unsafe path: {path}")
    return path


def sha(path):
    with safe(path).open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def relative(name):
    path = PurePosixPath(name)
    if (
        not path.parts
        or path.is_absolute()
        or path.as_posix() != name
        or ".." in path.parts
        or "\\" in name
        or ":" in name
    ):
        raise ValueError(f"Unsafe relative name: {name}")
    return path


def inventory(root):
    root = safe(root)
    if not root.is_dir():
        raise ValueError(f"Missing tree: {root}")
    files, dirs, seen = {}, {}, set()
    for path in sorted(root.rglob("*")):
        name = path.relative_to(root).as_posix()
        relative(name)
        if name.casefold() in seen:
            raise ValueError("Case-insensitive filename collision")
        seen.add(name.casefold())
        info = safe(path).lstat()
        if stat.S_ISDIR(info.st_mode):
            dirs[name] = stat.S_IMODE(info.st_mode)
        elif stat.S_ISREG(info.st_mode) and info.st_nlink == 1:
            files[name] = {
                "sha256": sha(path),
                "bytes": info.st_size,
                "mode": stat.S_IMODE(info.st_mode),
            }
        else:
            raise ValueError(f"Unsafe file: {path}")
    return {"files": files, "dirs": dirs, "mode": stat.S_IMODE(root.stat().st_mode)}


def size(inv):
    return sum(row["bytes"] for row in inv["files"].values())


def layout(trees):
    """Validate a manifest and derive unique blob sizes, without extracting."""
    blobs = {}
    count = 0
    total = 0
    if not isinstance(trees, dict) or not trees:
        raise ValueError("Missing archive inventory")
    for label, inv in trees.items():
        relative(label)
        if "/" in label or set(inv) != {"files", "dirs", "mode"}:
            raise ValueError("Invalid tree inventory")
        paths = set(inv["files"]) | set(inv["dirs"])
        if len(paths) != len(inv["files"]) + len(inv["dirs"]):
            raise ValueError("Duplicate tree path")
        if len({name.casefold() for name in paths}) != len(paths):
            raise ValueError("Case-insensitive path collision")
        for name in paths:
            parent = relative(name).parent.as_posix()
            if parent != "." and parent not in inv["dirs"]:
                raise ValueError("Missing parent directory")
        modes = [inv["mode"], *inv["dirs"].values()]
        for row in inv["files"].values():
            if set(row) != {"sha256", "bytes", "mode"}:
                raise ValueError("Invalid file record")
            key, length = row["sha256"], row["bytes"]
            if not KEY.fullmatch(key) or type(length) is not int or length < 0:
                raise ValueError("Invalid blob identity")
            if blobs.setdefault(key, length) != length:
                raise ValueError("Inconsistent blob size")
            modes.append(row["mode"])
            total += length
        if any(type(mode) is not int or not 0 <= mode <= 0o777 for mode in modes):
            raise ValueError("Unsupported permissions")
        count += len(paths)
    if count > MAX_FILES or total > LIMIT:
        raise ValueError("Expanded archive budget exceeded")
    return blobs


def pack(sources, output, trees):
    blobs = layout(trees)
    locations = {}
    for label, inv in trees.items():
        for name, row in inv["files"].items():
            locations.setdefault(row["sha256"], sources[label] / name)
    with zipfile.ZipFile(
        output, "x", compression=zipfile.ZIP_DEFLATED, compresslevel=6
    ) as archive:
        archive.writestr("inventory.json", canonical(trees))
        for key in sorted(blobs):
            archive.write(safe(locations[key]), "blobs/" + key)
    if any(inventory(path) != trees[label] for label, path in sources.items()):
        raise ValueError("Source changed during archive creation")
    with output.open("rb") as stream:
        os.fsync(stream.fileno())


def read_manifest(archive, expected):
    entry = archive.getinfo("inventory.json")
    if entry.file_size > 50_000_000:
        raise ValueError("Archive inventory exceeds budget")
    trees = json.loads(archive.read(entry))
    if digest(trees) != expected:
        raise ValueError("Archive inventory fingerprint mismatch")
    blobs = layout(trees)
    names = ["inventory.json", *("blobs/" + key for key in blobs)]
    if sorted(archive.namelist()) != sorted(names):
        raise ValueError("Unexpected or duplicate archive member")
    for key, length in blobs.items():
        entry = archive.getinfo("blobs/" + key)
        if entry.file_size != length or entry.is_dir():
            raise ValueError("Unexpected expanded blob size")
    return trees


def unpack(asset, expected, destination, *, labels=None):
    """Restore selected trees to a new directory; verify all restored bytes."""
    asset, destination = safe(asset), safe(destination)
    if destination.exists() or asset.stat().st_size > LIMIT:
        raise ValueError("Invalid restore destination or archive size")
    with zipfile.ZipFile(asset) as archive:
        trees = read_manifest(archive, expected)
        labels = list(trees) if labels is None else list(labels)
        if (
            not labels
            or len(set(labels)) != len(labels)
            or not set(labels) <= set(trees)
        ):
            raise ValueError("Invalid restore selection")
        destination.mkdir()
        for label in labels:
            inv = trees[label]
            target = destination / label
            target.mkdir()
            for name in sorted(inv["dirs"], key=lambda n: (n.count("/"), n)):
                (target / name).mkdir()
            for name, row in inv["files"].items():
                out = target / name
                with archive.open("blobs/" + row["sha256"]) as src, out.open(
                    "xb"
                ) as dst:
                    shutil.copyfileobj(src, dst, length=1024 * 1024)
                os.chmod(out, row["mode"])
            for name in sorted(inv["dirs"], key=lambda n: (-n.count("/"), n)):
                os.chmod(target / name, inv["dirs"][name])
            os.chmod(target, inv["mode"])
            if inventory(target) != inv:
                raise ValueError("Restored tree differs from its inventory")
    return trees


def cold(path):
    path = Path(path)
    return any(
        (path / name).exists() or (path / name).is_symlink()
        for name in (RECEIPT, PAYLOAD)
    )


def receipt(path):
    path = safe(path)
    if {p.name for p in path.iterdir()} != {"manifest.json", RECEIPT, PAYLOAD}:
        raise ValueError("Unexpected cold snapshot contents")
    value = json.loads(safe(path / RECEIPT).read_bytes())
    if set(value) != {"schema", "snapshot_id", "inventory", "archive_sha256", "bytes"}:
        raise ValueError("Invalid cold snapshot receipt")
    manifest = json.loads(safe(path / "manifest.json").read_bytes())
    if (
        value["schema"] != 1
        or not KEY.fullmatch(value["snapshot_id"])
        or value["snapshot_id"] != manifest["snapshot_id"]
        or value["snapshot_id"] != path.name
        or sha(path / PAYLOAD) != value["archive_sha256"]
    ):
        raise ValueError("Cold snapshot identity or archive mismatch")
    return value


@contextmanager
def materialized(path):
    """Read a cold analytical snapshot through an isolated, disposable tree."""
    path = Path(path)
    if not cold(path):
        yield path
        return
    path = safe(path)
    value = receipt(path)
    with tempfile.TemporaryDirectory(prefix="f1-snapshot-read-") as tmp:
        output = Path(tmp).resolve() / "restored"
        trees = unpack(path / PAYLOAD, value["inventory"], output)
        restored = output / "tree"
        if (
            set(trees) != {"tree"}
            or size(trees["tree"]) != value["bytes"]
            or sha(restored / "manifest.json") != sha(path / "manifest.json")
            or sha(path / PAYLOAD) != value["archive_sha256"]
        ):
            raise ValueError("Cold snapshot restoration mismatch")
        yield restored


def write_json(path, value):
    with path.open("xb") as stream:
        stream.write(canonical(value) + b"\n")
        stream.flush()
        os.fsync(stream.fileno())


def sync_dir(path):
    fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def swap_tree(source, replacement, work, validate):
    """Retain the original until the replacement is installed and verified.

    The persistent work directory is deliberately not auto-cleaned on a crash.
    """
    if not shutil.rmtree.avoids_symlink_attacks:
        raise ValueError("Safe directory removal unavailable")
    backup = work / "original"
    write_json(work / "transaction.json", {"source": str(source)})
    sync_dir(replacement)
    sync_dir(work)
    source.rename(backup)
    try:
        replacement.rename(source)
        validate(source)
        sync_dir(source.parent)
    except BaseException:
        if source.exists():
            source.rename(work / "failed-replacement")
        backup.rename(source)
        raise
    shutil.rmtree(backup)
    shutil.rmtree(work)


def compact_snapshot(path, expected, validate):
    path = safe(path)
    if cold(path):
        raise ValueError("Snapshot is already cold")
    inv = inventory(path)
    if digest(inv) != expected:
        raise ValueError("Snapshot inventory changed")
    validate(path)
    work = Path(tempfile.mkdtemp(prefix=".cold-transaction-", dir=path.parent))
    stub = work / "stub"
    stub.mkdir()
    trees = {"tree": inv}
    pack({"tree": path}, stub / PAYLOAD, trees)
    shutil.copy2(path / "manifest.json", stub / "manifest.json")
    with (stub / "manifest.json").open("rb") as stream:
        os.fsync(stream.fileno())
    value = {
        "schema": 1,
        "snapshot_id": path.name,
        "inventory": digest(trees),
        "archive_sha256": sha(stub / PAYLOAD),
        "bytes": size(inv),
    }
    write_json(stub / RECEIPT, value)
    restored = work / "verify"
    unpack(stub / PAYLOAD, value["inventory"], restored)
    validate(restored / "tree")
    shutil.rmtree(restored)
    stored = size(inventory(stub))
    if stored >= size(inv):
        shutil.rmtree(work)
        return {"path": str(path), "saved_bytes": 0, "status": "no_savings"}
    if inventory(path) != inv:
        raise ValueError("Source changed before compaction")
    swap_tree(path, stub, work, validate)
    return {"path": str(path), "saved_bytes": size(inv) - stored, "status": "cold"}


def restore_hot(path, validate=None):
    if not cold(path):
        return False
    path = safe(path)
    if validate is None:
        from pipeline.v2.publish import verify as validate
    value = receipt(path)
    work = Path(tempfile.mkdtemp(prefix=".cold-transaction-", dir=path.parent))
    output = work / "restore"
    trees = unpack(path / PAYLOAD, value["inventory"], output)
    if (
        set(trees) != {"tree"}
        or size(trees["tree"]) != value["bytes"]
        or sha(output / "tree/manifest.json") != sha(path / "manifest.json")
        or sha(path / PAYLOAD) != value["archive_sha256"]
    ):
        raise ValueError("Snapshot restore mismatch")
    validate(output / "tree")
    swap_tree(path, output / "tree", work, validate)
    return True


def ignored(root, path):
    name = path.relative_to(root).as_posix()
    tracked = subprocess.run(
        ["git", "ls-files", "--", name], cwd=root, capture_output=True, check=True
    )
    result = subprocess.run(["git", "check-ignore", "-q", "--", name], cwd=root)
    if tracked.stdout or result.returncode != 0:
        raise ValueError(f"Not an ignored untracked path: {name}")


def reviewed(root):
    from pipeline.v2.archive_audit import check_snapshot
    from pipeline.v2.compact_release_audit import audit

    review = safe(root / ".review/two-season-qualified")
    summary = json.loads(safe(review / "summary.json").read_bytes())
    if (
        summary["candidate_id"] != CANDIDATE
        or summary["publication_authorized"] is not False
    ):
        raise ValueError("Unexpected review candidate")
    audit(
        review / "site",
        json.loads(safe(review / "delivery.json").read_bytes()),
        CANDIDATE,
        allow_replay_omissions=["2026-06-race"],
    )
    canonical_root = safe(root / "local-data/snapshots")
    latest = json.loads(safe(canonical_root / "latest.json").read_bytes())[
        "snapshot_id"
    ]
    staged = check_snapshot(safe(root / "frontend/public/data"))[0]["snapshot_id"]
    paths = []
    ids = set()
    for base in (canonical_root, safe(root / ".review/d4-qualified/snapshots")):
        if list(base.glob(".cold-transaction-*")):
            raise ValueError(f"Interrupted cold transaction: inspect {base}")
        for path in sorted(base.iterdir()):
            if KEY.fullmatch(path.name) and safe(path).is_dir():
                meta, *_ = check_snapshot(path)
                if meta["snapshot_id"] != path.name:
                    raise ValueError("Snapshot directory identity mismatch")
                ids.add(path.name)
                paths.append(path)
    if len(ids) < 3 or latest not in ids or staged not in ids or CORRECTED not in ids:
        raise ValueError("Three verified generations, latest and corrected required")
    return {"latest": latest, "staged": staged, "ids": sorted(ids)}, paths


def review_name(name):
    return (
        name in REVIEW_NAMES
        or name in {"cutover", "final-20261215T212403161291Z"}
        or re.fullmatch(r"rotation-build-\d+", name) is not None
    )


def make_plan(root, *, apfs_clones=False):
    from pipeline.v2.archive_audit import check_snapshot
    from pipeline.v2.retention import scan

    state, paths = reviewed(root)
    archive_base = safe(root / ".review/cold-storage")
    if archive_base.exists() and list(archive_base.glob(".review-transaction-*")):
        raise ValueError("Interrupted review transaction; restore or inspect first")
    snapshots, builds, blocked = [], [], []
    for path in paths:
        # Active/staged generations remain hot, as do other unknown review snapshots.
        if path.name in {state["latest"], state["staged"]} or cold(path):
            continue
        if path.parent != root / "local-data/snapshots":
            if path.name != CORRECTED:
                continue
            hot = check_snapshot(safe(root / ".review/d4-qualified/public/data"))[0]
            if hot["snapshot_id"] != CORRECTED:
                raise ValueError("Corrected hot acquisition snapshot missing")
        ignored(root, path)
        inv = inventory(path)
        snapshots.append(
            {
                "path": path.relative_to(root).as_posix(),
                "inventory": digest(inv),
                "bytes": size(inv),
            }
        )
    for path in sorted((root / ".review").iterdir()):
        if not review_name(path.name):
            continue
        try:
            ignored(root, path)
            inv = inventory(path)
            builds.append(
                {"name": path.name, "inventory": digest(inv), "bytes": size(inv)}
            )
        except (ValueError, OSError) as exc:
            blocked.append({"name": path.name, "reason": str(exc)})
    files, unsafe, _ = scan(root)
    if unsafe:
        raise ValueError(f"Unsafe inventory: {unsafe[:5]}")
    record = {
        "candidate": CANDIDATE,
        "snapshots": snapshots,
        "review_builds": builds,
        "protected": state,
        "blocked": blocked,
        "rollback_clone_plan": rollback_clone_plan(root, apfs_clones),
    }
    return record | {
        "approval": digest(record),
        "logical_bytes": sum(x.st_size for x in files.values()),
        "eligible_bytes": sum(r["bytes"] for r in snapshots + builds),
        "permanent_expiry_authorized": False,
    }


def archive_reviews(root, rows, approval):
    if not rows:
        return {"saved_bytes": 0, "status": "no_review_builds"}
    base = safe(root / ".review/cold-storage")
    base.mkdir(exist_ok=True)
    asset, record = base / (approval + ".zip"), base / (approval + ".json")
    if asset.exists() or record.exists():
        raise ValueError("Review archive already exists; restore or inspect first")
    sources = {row["name"]: safe(root / ".review" / row["name"]) for row in rows}
    trees = {name: inventory(path) for name, path in sources.items()}
    if any(digest(trees[row["name"]]) != row["inventory"] for row in rows):
        raise ValueError("Review tree changed")
    work = Path(tempfile.mkdtemp(prefix=".review-transaction-", dir=base))
    temp = work / "pool.zip"
    pack(sources, temp, trees)
    unpack(temp, digest(trees), work / "verify")
    shutil.rmtree(work / "verify")
    proof = {
        "approval": approval,
        "inventory": digest(trees),
        "archive_sha256": sha(temp),
        "names": sorted(sources),
    }
    original = sum(size(inv) for inv in trees.values())
    saved = original - temp.stat().st_size - len(canonical(proof)) - 1
    if saved <= 0:
        shutil.rmtree(work)
        return {"saved_bytes": 0, "status": "no_savings"}
    temp.rename(asset)
    write_json(record, proof)
    sync_dir(base)
    if sha(asset) != proof["archive_sha256"]:
        raise ValueError("Published review archive mismatch")
    if not shutil.rmtree.avoids_symlink_attacks:
        raise ValueError("Safe removal unavailable")
    for name, path in sources.items():
        ignored(root, path)
        if inventory(path) != trees[name]:
            raise ValueError("Review source changed before consolidation")
    moved = []
    try:
        for name, path in sources.items():
            dest = work / name
            path.rename(dest)
            moved.append((path, dest))
        sync_dir(root / ".review")
    except BaseException:
        for path, dest in reversed(moved):
            dest.rename(path)
        raise
    shutil.rmtree(work)
    return {
        "status": "archived",
        "archive": str(asset),
        "saved_bytes": saved,
        "unique_payload_bytes": sum(layout(trees).values()),
        "original_bytes": original,
    }


def restore_reviews(root, key):
    if not KEY.fullmatch(key):
        raise ValueError("Invalid review archive ID")
    base = safe(root / ".review/cold-storage")
    asset = safe(base / (key + ".zip"))
    proof = json.loads(safe(base / (key + ".json")).read_bytes())
    if proof["approval"] != key or sha(asset) != proof["archive_sha256"]:
        raise ValueError("Review archive receipt mismatch")
    if not all(review_name(name) for name in proof["names"]):
        raise ValueError("Unrecognized review name")
    with tempfile.TemporaryDirectory(prefix=".review-restore-", dir=base) as scratch:
        target = Path(scratch) / "restore"
        trees = unpack(asset, proof["inventory"], target)
        if sorted(trees) != proof["names"]:
            raise ValueError("Review archive inventory mismatch")
        for name in trees:
            path = safe(root / ".review" / name)
            if path.exists() and inventory(path) != trees[name]:
                raise ValueError(f"Restore destination occupied: {name}")
        for name in trees:
            path = root / ".review" / name
            if not path.exists():
                (target / name).rename(path)
    return {"restored": proof["names"], "archive_retained": True}


# Extended review retention and optional copy-on-write rollback deduplication.
def review_asset(root, name):
    if not review_name(name):
        raise ValueError("Unrecognized review name")
    base = safe(root / ".review/cold-storage")
    found = []
    for path in sorted(base.glob("*.json")):
        if not KEY.fullmatch(path.stem):
            continue
        proof = json.loads(safe(path).read_bytes())
        if name not in proof.get("names", []):
            continue
        if proof.get("approval") != path.stem:
            raise ValueError("Review archive receipt mismatch")
        asset = safe(base / (path.stem + ".zip"))
        if sha(asset) != proof["archive_sha256"]:
            raise ValueError("Review archive checksum mismatch")
        with zipfile.ZipFile(asset) as archive:
            trees = read_manifest(archive, proof["inventory"])
        if sorted(trees) != proof["names"]:
            raise ValueError("Review archive names mismatch")
        found.append((asset, proof, trees[name]))
    if not found:
        raise ValueError(f"No verified cold review archive for {name}")
    if any(row[2] != found[0][2] for row in found):
        raise ValueError(f"Ambiguous cold review generations for {name}")
    return found[0]


@contextmanager
def materialized_review_path(root, path):
    """Read an archived review without putting the old directory back permanently."""
    root, path = safe(root), safe(path)
    if path.exists() or not path.is_relative_to(root / ".review"):
        yield path
        return
    rel = path.relative_to(root / ".review")
    if not rel.parts or not review_name(rel.parts[0]):
        yield path
        return
    name = rel.parts[0]
    asset, proof, _ = review_asset(root, name)
    with tempfile.TemporaryDirectory(prefix="f1-review-read-") as scratch:
        dest = Path(scratch).resolve() / "restored"
        unpack(asset, proof["inventory"], dest, labels=[name])
        if sha(asset) != proof["archive_sha256"]:
            raise ValueError("Review archive changed during extraction")
        target = safe(dest / rel)
        if not target.exists():
            raise ValueError("Review input is missing from retained archive")
        yield target


def restore_review(root, name):
    asset, proof, expected = review_asset(root, name)
    target = safe(root / ".review" / name)
    if target.exists():
        if inventory(target) != expected:
            raise ValueError("Review restore destination occupied")
        return {"restored": name, "already_present": True}
    with tempfile.TemporaryDirectory(
        prefix=".review-restore-", dir=target.parent
    ) as scratch:
        dest = Path(scratch) / "restored"
        unpack(asset, proof["inventory"], dest, labels=[name])
        if sha(asset) != proof["archive_sha256"] or target.exists():
            raise ValueError("Review archive or destination changed")
        (dest / name).rename(target)
    return {"restored": name, "archive_retained": True}


def rollback_matches(root, event):
    """Only clone old bytes that independently match the original promotion journal."""
    if not re.fullmatch(r"(?:2025|2026)-\d{2,3}-race", event):
        raise ValueError("Invalid rollback event")
    folder = safe(root / ".review/d9-rollback" / event)
    ignored(root, folder)
    journal = json.loads(safe(folder / "plan.json").read_bytes())
    if (
        journal["identity"]["event"] != event
        or journal["after"]["status"] != "checked"
        or len(journal["inventories"]) != 2
    ):
        raise ValueError("Invalid promotion journal")
    matches, proof = [], []
    for i, (name, live) in enumerate(
        (
            ("packed", "frontend/telemetry-packed"),
            ("archive", "local-data/full-telemetry"),
        )
    ):
        old_path, new_path = safe(folder / name), safe(root / live / event)
        old, new = inventory(old_path), inventory(new_path)
        expected = journal["inventories"][i]
        if {k: v["sha256"] for k, v in old["files"].items()} != expected["old"] or {
            k: v["sha256"] for k, v in new["files"].items()
        } != expected["new"]:
            raise ValueError(
                "Rollback or active archive differs from promotion journal"
            )
        proof.append({"old": old, "new": new})
        for key, info in sorted(old["files"].items()):
            if not info["bytes"] or new["files"].get(key) != info:
                continue
            src, dst = new_path / key, old_path / key
            a, b = src.stat(), dst.stat()
            # Metadata-sensitive files are not eligible. No hard links are created.
            if (
                a.st_dev != b.st_dev
                or a.st_ino == b.st_ino
                or a.st_nlink != 1
                or b.st_nlink != 1
                or a.st_uid != b.st_uid
                or a.st_gid != b.st_gid
                or getattr(a, "st_flags", 0)
                or getattr(b, "st_flags", 0)
            ):
                continue
            matches.append((src, dst, info))
    record = {
        "event": event,
        "journal": digest(journal),
        "inventories": digest(proof),
        "matched_files": len(matches),
        "duplicate_bytes": sum(i["bytes"] for _, _, i in matches),
    }
    return record, matches


def rollback_clone_plan(root, enabled):
    import sys

    result = {"enabled": enabled, "eligible": [], "blocked": [], "duplicate_bytes": 0}
    if not enabled:
        return result
    if sys.platform != "darwin":
        result["blocked"].append({"reason": "APFS clonefile requires macOS"})
        return result
    base = safe(root / ".review/d9-rollback")
    if not base.is_dir():
        return result
    receipt_base = safe(root / ".review/cold-storage/rollback-clones")
    for folder in sorted(base.iterdir()):
        if not re.fullmatch(r"(?:2025|2026)-\d{2,3}-race", folder.name):
            continue
        try:
            record, _ = rollback_matches(root, folder.name)
            key = digest(record)
            receipt_path = safe(receipt_base / (key + ".json"))
            if receipt_path.exists():
                receipt = json.loads(receipt_path.read_bytes())
                if (
                    receipt.get("plan") != record
                    or receipt.get("completed") is not True
                ):
                    raise ValueError("Invalid prior clone receipt")
                continue
            if record["matched_files"]:
                result["eligible"].append(record)
                result["duplicate_bytes"] += record["duplicate_bytes"]
        except (OSError, ValueError, KeyError, TypeError) as exc:
            result["blocked"].append({"event": folder.name, "reason": str(exc)})
    return result


def darwin_clone_api():
    import ctypes
    import sys

    if sys.platform != "darwin":
        raise OSError("clonefile is supported here only on macOS")
    lib = ctypes.CDLL(None, use_errno=True)
    clone = lib.clonefile
    clone.argtypes = (ctypes.c_char_p, ctypes.c_char_p, ctypes.c_int)
    clone.restype = ctypes.c_int
    attrs = lib.listxattr
    attrs.argtypes = (ctypes.c_char_p, ctypes.c_void_p, ctypes.c_size_t, ctypes.c_int)
    attrs.restype = ctypes.c_ssize_t

    import errno

    acl_get = lib.acl_get_file
    acl_get.argtypes = (ctypes.c_char_p, ctypes.c_int)
    acl_get.restype = ctypes.c_void_p
    acl_free = lib.acl_free
    acl_free.argtypes = (ctypes.c_void_p,)
    acl_free.restype = ctypes.c_int
    acl_text = lib.acl_to_text
    acl_text.argtypes = (ctypes.c_void_p, ctypes.POINTER(ctypes.c_ssize_t))
    acl_text.restype = ctypes.c_void_p

    def has_acl(path):
        ctypes.set_errno(0)
        acl = acl_get(os.fsencode(path), 0x100)
        if not acl:
            # ENOENT indicates no extended ACL on an existing checked file.
            # Any other result is conservatively treated as metadata-sensitive.
            return ctypes.get_errno() != errno.ENOENT
        try:
            length = ctypes.c_ssize_t()
            text = acl_text(acl, ctypes.byref(length))
            if not text:
                return True
            try:
                raw = ctypes.string_at(text, length.value)
                return any(
                    line.strip() and not line.startswith(b"!")
                    for line in raw.splitlines()
                )
            finally:
                acl_free(text)
        finally:
            acl_free(acl)

    def has_attrs(path):
        n = attrs(os.fsencode(path), None, 0, 0)
        if n < 0:
            raise OSError(ctypes.get_errno(), "listxattr failed", str(path))
        return n != 0 or has_acl(path)

    def clone_file(src, dst):
        if clone(os.fsencode(src), os.fsencode(dst), 0) != 0:
            err = ctypes.get_errno()
            raise OSError(err, os.strerror(err), str(src))

    return clone_file, has_attrs


def clone_duplicate(src, dst, info, temporary, clone_file, has_attrs):
    """Atomic replacement of a verified duplicate with an independent COW inode."""
    src, dst, temporary = safe(src), safe(dst), safe(temporary)
    if temporary.exists():
        raise ValueError("Clone destination already exists")
    a, b = src.lstat(), dst.lstat()
    if (
        not stat.S_ISREG(a.st_mode)
        or not stat.S_ISREG(b.st_mode)
        or a.st_dev != b.st_dev
        or a.st_ino == b.st_ino
        or a.st_nlink != 1
        or b.st_nlink != 1
        or a.st_size != info["bytes"]
        or b.st_size != info["bytes"]
        or stat.S_IMODE(a.st_mode) != info["mode"]
        or stat.S_IMODE(b.st_mode) != info["mode"]
        or a.st_uid != b.st_uid
        or a.st_gid != b.st_gid
        or getattr(a, "st_flags", 0)
        or getattr(b, "st_flags", 0)
    ):
        raise ValueError("Clone input metadata changed")
    if has_attrs(src) or has_attrs(dst):
        return False
    if sha(src) != info["sha256"] or sha(dst) != info["sha256"]:
        raise ValueError("Clone input content changed")

    # Check mutable identity fields; reading can legitimately change atime.
    def stamp(st):
        return (
            st.st_dev,
            st.st_ino,
            st.st_size,
            st.st_mtime_ns,
            st.st_ctime_ns,
            st.st_mode,
            st.st_uid,
            st.st_gid,
            st.st_nlink,
        )

    try:
        clone_file(src, temporary)
        temp = temporary.lstat()
        if (
            not stat.S_ISREG(temp.st_mode)
            or temp.st_nlink != 1
            or temp.st_ino in {a.st_ino, b.st_ino}
            or temp.st_dev != b.st_dev
            or temp.st_uid != b.st_uid
            or temp.st_gid != b.st_gid
            or stat.S_IMODE(temp.st_mode) != info["mode"]
            or getattr(temp, "st_flags", 0)
            or has_attrs(temporary)
            or sha(temporary) != info["sha256"]
        ):
            raise ValueError("Clone identity, content or metadata mismatch")
        os.utime(temporary, ns=(b.st_atime_ns, b.st_mtime_ns))
        with temporary.open("rb") as stream:
            os.fsync(stream.fileno())
        if stamp(src.lstat()) != stamp(a) or stamp(dst.lstat()) != stamp(b):
            raise ValueError("Clone source or destination changed")
        os.replace(temporary, dst)
        sync_dir(dst.parent)
        if sha(dst) != info["sha256"] or dst.stat().st_nlink != 1:
            raise ValueError("Unexpected clone result")
        return True
    finally:
        if temporary.exists():
            temporary.unlink()


def clone_rollbacks(root, plan):
    if not plan["enabled"] or not plan["eligible"]:
        return {
            "cloned_files": 0,
            "cloned_logical_bytes": 0,
            "results": [],
            "blocked": plan["blocked"],
        }
    clone_file, has_attrs = darwin_clone_api()
    base = safe(root / ".review/cold-storage/rollback-clones")
    base.mkdir(parents=True, exist_ok=True)
    results = []
    for expected in plan["eligible"]:
        record, matches = rollback_matches(root, expected["event"])
        if record != expected:
            raise ValueError("Rollback clone plan changed")
        key = digest(record)
        receipt = safe(base / (key + ".json"))
        if receipt.exists():
            raise ValueError("Clone receipt appeared after approval")
        count, amount, skipped = 0, 0, 0
        error = None
        # Work on the same volume as the rollback, not in system /tmp.
        with tempfile.TemporaryDirectory(prefix=".clone-", dir=base) as work:
            temporary = Path(work) / "file"
            for src, dst, info in matches:
                try:
                    ok = clone_duplicate(
                        src, dst, info, temporary, clone_file, has_attrs
                    )
                except OSError as exc:
                    # Unsupported filesystem, insufficient space, or metadata error:
                    # stop the group; the existing original file remains intact.
                    error = str(exc)
                    break
                if ok:
                    count += 1
                    amount += info["bytes"]
                else:
                    skipped += 1
        after, _ = rollback_matches(root, record["event"])
        if after != record:
            raise ValueError("Rollback verification changed after cloning")
        result = {
            "plan": record,
            "cloned_files": count,
            "cloned_logical_bytes": amount,
            "metadata_skipped": skipped,
            "error": error,
            "completed": error is None,
        }
        if result["completed"]:
            write_json(receipt, result)
            sync_dir(base)
        results.append(result)
        print(json.dumps({"rollback_clone": result}), flush=True)
        if error is not None:
            break
    return {
        "cloned_files": sum(r["cloned_files"] for r in results),
        "cloned_logical_bytes": sum(r["cloned_logical_bytes"] for r in results),
        "results": results,
        "blocked": plan["blocked"],
        "physical_savings_not_guaranteed": True,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--apply", metavar="APPROVAL")
    mode.add_argument("--restore-snapshot", metavar="SNAPSHOT_ID")
    mode.add_argument("--restore-reviews", metavar="ARCHIVE_ID")
    mode.add_argument("--restore-review", metavar="NAME")
    parser.add_argument(
        "--apfs-clones",
        action="store_true",
        help="Optional physical rollback deduplication; does not reduce logical size",
    )
    parser.add_argument("--offline-confirmed", action="store_true")
    args = parser.parse_args()
    root = safe(Path.cwd())
    if (
        args.apply
        or args.restore_snapshot
        or args.restore_reviews
        or args.restore_review
    ) and not args.offline_confirmed:
        parser.error("Stop all archive readers and writers; confirm offline operation")
    lock = safe(root / "local-data/.performance-acquisition.lock")
    with lock.open("rb") as stream:
        fcntl.flock(stream, fcntl.LOCK_EX | fcntl.LOCK_NB)
        if args.restore_review:
            result = restore_review(root, args.restore_review)
        elif args.restore_reviews:
            result = restore_reviews(root, args.restore_reviews)
        elif args.restore_snapshot:
            if not KEY.fullmatch(args.restore_snapshot):
                parser.error("Invalid snapshot ID")
            paths = [
                root / base / args.restore_snapshot
                for base in ("local-data/snapshots", ".review/d4-qualified/snapshots")
            ]
            restored = [
                str(path) for path in paths if path.is_dir() and restore_hot(path)
            ]
            result = {"restored": restored}
        else:
            plan = make_plan(root, apfs_clones=args.apfs_clones)
            if not args.apply:
                print(json.dumps(plan, indent=2))
                return
            if plan["approval"] != args.apply:
                parser.error("Changed plan; preview again")
            from pipeline.v2.archive_audit import check_snapshot

            free_before = shutil.disk_usage(root).free
            rows = []
            for row in plan["snapshots"]:
                path = safe(root / row["path"])
                ignored(root, path)
                rows.append(compact_snapshot(path, row["inventory"], check_snapshot))
                print(json.dumps(rows[-1]), flush=True)
            review_result = archive_reviews(root, plan["review_builds"], args.apply)
            clone_result = clone_rollbacks(root, plan["rollback_clone_plan"])
            after, _ = reviewed(root)
            if after != plan["protected"]:
                raise ValueError("Protected generation identities changed")
            from pipeline.v2.retention import scan

            files, unsafe, _ = scan(root)
            if unsafe:
                raise ValueError("Unexpected unsafe paths after compaction")
            result = {
                "snapshots": rows,
                "review_archive": review_result,
                "saved_bytes": sum(x["saved_bytes"] for x in rows)
                + review_result["saved_bytes"],
                "logical_bytes_after": sum(info.st_size for info in files.values()),
                "verified_snapshot_ids": after["ids"],
                "rollback_clones": clone_result,
                "observed_disk_free_change_bytes": shutil.disk_usage(root).free
                - free_before,
                "logical_savings_exclude_clones": True,
                "permanent_expiry_authorized": False,
            }
        print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
