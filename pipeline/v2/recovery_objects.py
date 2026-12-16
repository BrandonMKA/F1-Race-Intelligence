"""Lossless content-addressed ZIP storage; no source deletion or hosted actions."""

import argparse
import fcntl
import hashlib
import json
import os
import re
import sqlite3
import struct
import tempfile
import zipfile
import zlib
from contextlib import closing, contextmanager
from pathlib import Path

from pipeline.v2.durable_bundle import checked, vacant
from pipeline.v2.release_transport import ASSET_LIMIT, MEMBER_LIMIT, sha

CHUNK = 1024 * 1024
KEY = re.compile(r"[a-f0-9]{64}")


def identity(data):
    return hashlib.sha256(data).hexdigest()


def require(condition, message):
    if not condition:
        raise ValueError(message)


def connect(path, *, readonly=False):
    path = checked(path)
    require(not path.exists() or path.is_file(), "Invalid object database")
    for suffix in ("-journal", "-wal", "-shm"):
        checked(Path(str(path) + suffix))
    if readonly:
        require(path.is_file(), "Missing object database")
        return sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)
    db = sqlite3.connect(path)
    db.execute("PRAGMA foreign_keys=ON")
    db.execute(
        "CREATE TABLE IF NOT EXISTS objects "
        "(id TEXT PRIMARY KEY, size INTEGER NOT NULL, data BLOB NOT NULL)"
    )
    db.execute(
        "CREATE TABLE IF NOT EXISTS manifests "
        "(id TEXT PRIMARY KEY, data TEXT NOT NULL)"
    )
    db.execute("CREATE TABLE IF NOT EXISTS pins (id TEXT PRIMARY KEY)")
    db.execute(
        "CREATE TABLE IF NOT EXISTS retired "
        "(generation TEXT PRIMARY KEY, asset TEXT NOT NULL, approval TEXT NOT NULL)"
    )
    return db


def segments(asset):
    # Separate local headers from compressed payloads so unchanged members share
    # objects even when offsets, timestamps or central directories change.
    with zipfile.ZipFile(asset) as archive, asset.open("rb") as stream:
        entries = sorted(archive.infolist(), key=lambda entry: entry.header_offset)
        require(len(entries) <= MEMBER_LIMIT, "Too many ZIP members")
        cursor = 0

        def read_range(start, stop):
            stream.seek(start)
            while start < stop:
                data = stream.read(min(CHUNK, stop - start))
                require(bool(data), "Truncated ZIP")
                start += len(data)
                yield data

        for entry in entries:
            offset = entry.header_offset
            stream.seek(offset)
            header = stream.read(30)
            require(
                len(header) == 30 and header[:4] == b"PK\x03\x04",
                "Invalid local header",
            )
            name, extra = struct.unpack_from("<HH", header, 26)
            start = offset + 30 + name + extra
            end = start + entry.compress_size
            require(
                cursor <= offset < start <= end <= archive.start_dir,
                "Overlapping ZIP members",
            )
            # Header bytes must remain in their original order, including padding.
            yield from ((None, raw) for raw in read_range(cursor, start))
            member = (
                entry.filename if entry.compress_type == zipfile.ZIP_STORED else None
            )
            yield from ((member, raw) for raw in read_range(start, end))
            cursor = end
        yield from ((None, raw) for raw in read_range(cursor, asset.stat().st_size))


def read_manifest(db, key):
    require(isinstance(key, str) and KEY.fullmatch(key), "Invalid asset checksum")
    row = db.execute("SELECT data FROM manifests WHERE id=?", (key,)).fetchone()
    require(row is not None, "Unknown recovery asset")
    manifest = json.loads(row[0])
    require(
        manifest["sha256"] == key and 0 < manifest["bytes"] <= ASSET_LIMIT,
        "Invalid manifest",
    )
    return manifest


def object_bytes(db, object_id):
    row = db.execute(
        "SELECT size,data FROM objects WHERE id=?", (object_id,)
    ).fetchone()
    require(row is not None, "Missing recovery object")
    size, payload = row
    require(0 < size <= CHUNK, "Invalid object size")
    decoder = zlib.decompressobj()
    raw = decoder.decompress(payload, size + 1)
    require(
        decoder.eof
        and not decoder.unused_data
        and len(raw) == size
        and identity(raw) == object_id,
        "Corrupt recovery object",
    )
    return raw


def reconstruct(db, key, destination):
    manifest = read_manifest(db, key)
    digest = hashlib.sha256()
    total = 0
    with destination.open("xb") as stream:
        for object_id in manifest["objects"]:
            raw = object_bytes(db, object_id)
            total += len(raw)
            require(total <= manifest["bytes"], "Invalid reconstructed length")
            digest.update(raw)
            stream.write(raw)
        require(
            total == manifest["bytes"] and digest.hexdigest() == key,
            "Reconstructed ZIP checksum mismatch",
        )
    return manifest


def ingest(database, asset, expected, *, pin=True):
    asset = checked(asset)
    require(
        asset.is_file()
        and 0 < asset.stat().st_size <= ASSET_LIMIT
        and sha(asset) == expected,
        "Unexpected recovery ZIP",
    )
    with closing(connect(database)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        ids = []
        members = {}
        for member, raw in segments(asset):
            key = identity(raw)
            ids.append(key)
            if member in {
                "state/warehouse.duckdb",
                "state/operations.json",
                "state/checkpoint.json",
            }:
                members.setdefault(member, []).append(key)
            if (
                db.execute("SELECT 1 FROM objects WHERE id=?", (key,)).fetchone()
                is None
            ):
                db.execute(
                    "INSERT INTO objects VALUES (?,?,?)",
                    (key, len(raw), zlib.compress(raw, 6)),
                )
        manifest = dict(
            sha256=expected,
            bytes=asset.stat().st_size,
            objects=ids,
            state_members=members,
        )
        serialized = json.dumps(manifest, separators=(",", ":"))
        db.execute(
            "INSERT OR IGNORE INTO manifests VALUES (?,?)", (expected, serialized)
        )
        require(read_manifest(db, expected) == manifest, "Changed recovery manifest")
        if pin:
            db.execute("INSERT OR IGNORE INTO pins VALUES (?)", (expected,))
        with tempfile.TemporaryDirectory(dir=database.parent) as temp:
            reconstruct(db, expected, Path(temp) / "verified.zip")
        require(sha(asset) == expected, "Source changed during import")
    return dict(
        asset_sha256=expected,
        bytes=manifest["bytes"],
        objects=len(ids),
        database_bytes=database.stat().st_size,
    )


@contextmanager
def materialize(database, key, directory):
    with tempfile.TemporaryDirectory(dir=checked(directory)) as temp:
        target = Path(temp).resolve(strict=True) / "recovery.zip"
        require(checked(database).is_file(), "Missing object database")
        with closing(connect(database, readonly=True)) as db:
            reconstruct(db, key, target)
        yield target


def copy_checkpoint(database, key, destination):
    from pipeline.v2.rollback_drill import FILES, LIMIT

    destination = vacant(destination, database)
    with tempfile.TemporaryDirectory(dir=destination.parent) as temp:
        stage = Path(temp) / "state"
        stage.mkdir()
        with closing(connect(database, readonly=True)) as db:
            manifest = read_manifest(db, key)
            members = manifest["state_members"]
            require(
                set(members) == {f"state/{name}" for name in FILES},
                "Missing checkpoint members",
            )
            total = 0
            for name in FILES:
                with (stage / name).open("xb") as stream:
                    for object_id in members[f"state/{name}"]:
                        raw = object_bytes(db, object_id)
                        total += len(raw)
                        require(total <= LIMIT, "Checkpoint exceeds budget")
                        stream.write(raw)
        vacant(destination, database)
        stage.rename(destination)


@contextmanager
def checkpoint_source(store, key):
    from pipeline.v2.rollback_drill import FILES, fingerprint

    require(isinstance(key, str) and KEY.fullmatch(key), "Invalid generation identity")
    source = checked(store / key)
    marker = checked(source / "object-storage.json")
    if not marker.exists():
        yield source
        return
    require(
        set(p.name for p in source.iterdir())
        == {"qualification.json", "object-storage.json"},
        "Unexpected compact checkpoint files",
    )
    pin = json.loads(marker.read_bytes())
    transport = json.loads(
        checked(store.parent / "assets" / key / "transport.json").read_bytes()
    )
    require(pin == transport, "Checkpoint transport changed")
    require(set(pin) >= {"asset_sha256", "bundle_id"}, "Invalid checkpoint transport")
    proof = json.loads(checked(source / "qualification.json").read_bytes())
    database = store.parent / "recovery-objects.sqlite"
    assert_live(database, key)
    with tempfile.TemporaryDirectory(dir=store.parent) as temp:
        state = Path(temp) / "state"
        copy_checkpoint(database, pin["asset_sha256"], state)
        require(
            set(proof["state"]) == set(FILES) and fingerprint(state) == proof["state"],
            "Reconstructed checkpoint differs from approval",
        )
        yield state


@contextmanager
def open_retained(root, key, transport, directory):
    require(isinstance(key, str) and KEY.fullmatch(key), "Invalid generation identity")
    folder = checked(root / "assets" / key)
    asset = checked(folder / "recovery.zip")
    checksum = transport["asset_sha256"]
    if asset.exists():
        require(asset.is_file() and sha(asset) == checksum, "Changed retained ZIP")
        yield asset
    else:
        database = root / "recovery-objects.sqlite"
        assert_live(database, key)
        with materialize(database, checksum, directory) as restored:
            yield restored


def verify_retained(root, key, expected_state):
    from pipeline.v2.release_transport import restore
    from pipeline.v2.rollback_drill import fingerprint

    transport = json.loads(
        checked(root / "assets" / key / "transport.json").read_bytes()
    )
    with tempfile.TemporaryDirectory(dir=root) as temp:
        work = Path(temp).resolve(strict=True)
        with open_retained(root, key, transport, work) as asset:
            restore(
                asset,
                transport["asset_sha256"],
                transport["bundle_id"],
                work / "restored",
            )
        require(
            fingerprint(work / "restored/state") == expected_state,
            "Recovery archive differs from approved checkpoint",
        )


def assert_live(database, key):
    with closing(connect(database, readonly=True)) as db:
        require(
            db.execute("SELECT 1 FROM retired WHERE generation=?", (key,)).fetchone()
            is None,
            "Generation was explicitly retired",
        )


@contextmanager
def store_lock(root):
    lock = checked(root / ".recovery-store.lock")
    fd = os.open(lock, os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        yield
    finally:
        os.close(fd)


def export(database, key, destination):
    destination = vacant(destination, database)
    with materialize(database, key, destination.parent) as source:
        os.replace(source, destination)


def status(database):
    if not checked(database).exists():
        return dict(assets=0, objects=0, logical_zip_bytes=0, database_bytes=0)
    with closing(connect(database, readonly=True)) as db:
        manifests = [
            json.loads(row[0]) for row in db.execute("SELECT data FROM manifests")
        ]
        count = db.execute("SELECT count(*) FROM objects").fetchone()[0]
        stored = db.execute(
            "SELECT coalesce(sum(length(data)),0) FROM objects"
        ).fetchone()[0]
        free = (
            db.execute("PRAGMA freelist_count").fetchone()[0]
            * db.execute("PRAGMA page_size").fetchone()[0]
        )
    return dict(
        assets=len(manifests),
        objects=count,
        logical_zip_bytes=sum(m["bytes"] for m in manifests),
        compressed_object_bytes=stored,
        database_bytes=database.stat().st_size,
        reusable_sqlite_bytes=free,
    )


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("action", choices=("status", "import", "export"))
    p.add_argument(
        "--database", type=Path, default=Path(".review/weekly-objects.sqlite")
    )
    p.add_argument("--asset", type=Path)
    p.add_argument("--sha256")
    p.add_argument("--destination", type=Path)
    p.add_argument("--apply", action="store_true")
    p.add_argument("--offline-confirmed", action="store_true")
    a = p.parse_args()
    if a.action == "status":
        result = status(a.database)
    elif not (a.apply and a.offline_confirmed):
        p.error("Explicit apply and offline confirmation required")
    elif a.action == "import":
        if not a.asset or not a.sha256:
            p.error("Provide asset and independent checksum")
        result = ingest(a.database, a.asset, a.sha256)
    else:
        if not a.destination or not a.sha256:
            p.error("Provide destination and checksum")
        export(a.database, a.sha256, a.destination)
        result = {"restored": a.sha256}
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
