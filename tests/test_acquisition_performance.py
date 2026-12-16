import pytest

from pipeline.v2.acquisition_performance import PersistentHTTP, StorageLedger


def test_storage_reuse_and_overwrite(tmp_path):
    ledger = StorageLedger(reserve=0)
    root = tmp_path / "archive"
    root.mkdir()
    (root / "prior").write_bytes(b"abc")
    ledger.atomic(root / "new", b"12345", root, 10)
    ledger.atomic(root / "new", b"12", root, 10)
    assert ledger.totals[root] == 5
    assert ledger.scans == 1
    with pytest.raises(RuntimeError, match="budget"):
        ledger.atomic(root / "new", b"12345678", root, 10)
    assert (root / "new").read_bytes() == b"12"
    assert ledger.reconcile(root) == 5


def test_escape_and_symlink(tmp_path):
    ledger = StorageLedger(reserve=0)
    root = tmp_path / "archive"
    root.mkdir()
    with pytest.raises(RuntimeError, match="Unsafe"):
        ledger.atomic(tmp_path / "outside", b"x", root, 10)
    (root / "link").symlink_to(tmp_path / "outside")
    with pytest.raises(RuntimeError, match="symlink"):
        ledger.reconcile(root)


class Response:
    def __init__(self, status, headers=None):
        self.status_code = status
        self.headers = headers or {}

    def __enter__(self):
        return self

    def __exit__(self, *args):
        pass

    def json(self):
        return [1]


class Session:
    def __init__(self, responses):
        self.responses = iter(responses)

    def get(self, *args, **kwargs):
        return next(self.responses)


class ProviderError(Exception):
    pass


def test_retry_and_pacing():
    sleeps = []
    http = PersistentHTTP(
        Session([Response(429, {"Retry-After": "4"}), Response(200)]),
        ProviderError,
        OSError,
        sleeps.append,
    )
    assert http("url", {}) == [1]
    assert sleeps == [0.35, 4, 0.35]
    assert http.attempts == 2


def test_extended_cooldown_stops():
    http = PersistentHTTP(
        Session([Response(429, {"Retry-After": "300"})]),
        ProviderError,
        OSError,
        lambda _: None,
    )
    with pytest.raises(RuntimeError, match="cooldown"):
        http("url", {})


def test_failed_write_keeps_original(tmp_path, monkeypatch):
    ledger = StorageLedger(reserve=0)
    root = tmp_path / "archive"
    root.mkdir()
    path = root / "old"
    path.write_bytes(b"old")

    def fail(*args):
        raise OSError("replace failed")

    monkeypatch.setattr("os.replace", fail)
    with pytest.raises(OSError):
        ledger.atomic(path, b"newer", root, 100)
    assert ledger.totals[root] == 3
    assert path.read_bytes() == b"old"
    assert list(root.iterdir()) == [path]
