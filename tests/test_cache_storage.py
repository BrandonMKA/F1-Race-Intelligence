import fcntl
import gzip
import hashlib

import pytest

from pipeline.v2.cache_storage import NAME, change, require_hot


@pytest.fixture
def cache(tmp_path):
    (tmp_path / "cache").mkdir()
    (tmp_path / "local-data").mkdir()
    (tmp_path / "local-data/.performance-acquisition.lock").touch()
    hot = tmp_path / "cache" / NAME
    hot.write_bytes(b"fixture" * 10000)
    return tmp_path, hot, hashlib.sha256(hot.read_bytes()).hexdigest()


def test_roundtrip(cache):
    root, hot, key = cache
    original = hot.read_bytes()
    result = change(root, "compress", key, offline=True)
    assert result["recovered_bytes"] > 0
    assert not hot.exists()
    with pytest.raises(ValueError, match="Cold cache"):
        require_hot(hot.parent)
    assert change(root, "compress", key, offline=True)["mode"] == "already-complete"
    change(root, "restore", key, offline=True)
    assert hot.read_bytes() == original
    require_hot(hot.parent)


@pytest.mark.parametrize(
    "case", ["approval", "checksum", "journal", "lock", "conflict"]
)
def test_refuses(cache, case):
    root, hot, key = cache
    original = hot.read_bytes()
    cold = hot.with_suffix(".sqlite.gz")
    with (root / "local-data/.performance-acquisition.lock").open() as lock:
        if case == "journal":
            hot.with_name(NAME + "-wal").touch()
        if case == "lock":
            fcntl.flock(lock, fcntl.LOCK_EX)
        if case == "conflict":
            cold.write_bytes(gzip.compress(b"different"))
        with pytest.raises((ValueError, BlockingIOError)):
            change(
                root,
                "compress",
                "0" * 64 if case == "checksum" else key,
                offline=case != "approval",
            )
    assert hot.read_bytes() == original


def test_interrupted_copy_resumes(cache):
    root, hot, key = cache
    cold = hot.with_suffix(".sqlite.gz")
    cold.write_bytes(gzip.compress(hot.read_bytes()))
    change(root, "compress", key, offline=True)
    assert not hot.exists()
    assert cold.exists()


def test_rejects_symlink(cache):
    root, hot, key = cache
    cold = hot.with_suffix(".sqlite.gz")
    cold.symlink_to(hot)
    with pytest.raises(ValueError, match="Unsafe"):
        change(root, "compress", key, offline=True)
    assert hot.exists()
