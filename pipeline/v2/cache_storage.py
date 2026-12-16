"""Explicit offline, lossless storage of the FastF1 HTTP cache.

All cache clients must be stopped before mutation. The acquisition lock covers
cooperating acquisition processes, not arbitrary external SQLite clients.
"""

import fcntl
import gzip
import hashlib
import os
import re
import stat
import tempfile
from pathlib import Path

NAME = "fastf1_http_cache.sqlite"


def require_hot(cache):
    """Do not silently start a new cache while a cold copy exists."""
    cold = Path(cache) / (NAME + ".gz")
    if cold.exists() or cold.is_symlink():
        raise ValueError("Cold cache present; restore via pipeline.v2.retention first")


def _hash(path, compressed=False):
    opener = gzip.open if compressed else open
    with opener(path, "rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def _safe(path):
    if path.is_symlink():
        raise ValueError("Unsafe cache path")
    if path.exists():
        info = path.stat()
        if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
            raise ValueError("Unsafe cache file")
        return info
    return None


def _signature(info):
    return (info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns)


def _sync(folder):
    fd = os.open(folder, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def change(root, direction, expected, *, offline=False):
    """Replace only the approved cache representation, with verified bytes."""
    if not offline or not re.fullmatch(r"[0-9a-f]{64}", expected):
        raise ValueError("Offline confirmation and exact decoded SHA-256 required")
    if direction not in {"compress", "restore"}:
        raise ValueError("Unknown cache operation")
    root = Path(root)
    cache, local = root / "cache", root / "local-data"
    for folder in (root, cache, local):
        if folder.is_symlink() or not folder.is_dir():
            raise ValueError("Unsafe or missing directory")
    lock_path = local / ".performance-acquisition.lock"
    with os.fdopen(os.open(lock_path, os.O_RDONLY | os.O_NOFOLLOW), "rb") as lock:
        if not stat.S_ISREG(os.fstat(lock.fileno()).st_mode):
            raise ValueError("Unsafe acquisition lock")
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        hot, cold = cache / NAME, cache / (NAME + ".gz")
        source, target = (hot, cold) if direction == "compress" else (cold, hot)
        compressed = direction == "restore"

        def journals():
            if any(p.name.startswith(NAME + "-") for p in cache.iterdir()):
                raise ValueError("SQLite journal or sidecar present")

        journals()
        before = _safe(source)
        existing = _safe(target)
        if before is None:
            if existing is not None and _hash(target, not compressed) == expected:
                return dict(mode="already-complete", recovered_bytes=0)
            raise ValueError("Approved source missing")
        if _hash(source, compressed) != expected:
            raise ValueError("Source checksum differs from approval")
        if existing is None:
            fd, temp_name = tempfile.mkstemp(prefix=".cache-storage-", dir=cache)
            temp = Path(temp_name)
            try:
                with os.fdopen(fd, "wb") as raw:
                    if compressed:
                        with gzip.open(source, "rb") as src:
                            _copy(src, raw)
                    else:
                        with open(source, "rb") as src, gzip.GzipFile(
                            fileobj=raw, mode="wb", mtime=0, compresslevel=6
                        ) as dst:
                            _copy(src, dst)
                    raw.flush()
                    os.fsync(raw.fileno())
                if _hash(temp, not compressed) != expected:
                    raise ValueError("Replacement checksum mismatch")
                # Atomic no-overwrite publication. A crash before unlink leaves
                # two verified representations; repeating the command resumes.
                os.link(temp, target)
            finally:
                temp.unlink(missing_ok=True)
        if _hash(target, not compressed) != expected:
            raise ValueError("Existing replacement differs; preserve both copies")
        _sync(cache)
        journals()
        if _signature(_safe(source)) != _signature(before):
            raise ValueError("Source changed; preserve both copies")
        if _hash(source, compressed) != expected:
            raise ValueError("Source changed; preserve both copies")
        journals()
        size = target.stat().st_size
        source.unlink()
        _sync(cache)
        return dict(
            mode=direction,
            sha256=expected,
            original_bytes=before.st_size,
            replacement_bytes=size,
            recovered_bytes=before.st_size - size,
        )


def _copy(source, target):
    while chunk := source.read(1024 * 1024):
        target.write(chunk)
