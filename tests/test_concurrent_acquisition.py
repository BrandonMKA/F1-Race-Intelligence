from concurrent.futures import ThreadPoolExecutor

from pipeline.v2 import concurrent_acquisition as a


def test_cached_partitions_not_requested(monkeypatch):
    monkeypatch.setattr(a.c, "read_partition", lambda path, identity: {"cached": True})
    jobs = [("AAA", 1, 2, {}, "path")]

    def fail(*args):
        raise AssertionError("Unexpected HTTP")

    with ThreadPoolExecutor(2) as pool:
        result = list(a.fetch_batches(jobs, fail, "url", pool, 2))
    assert result == [(jobs[0], {"cached": True}, None)]


def test_missing_partitions_fetched_in_batches(monkeypatch):
    monkeypatch.setattr(a.c, "read_partition", lambda path, identity: None)
    jobs = [("AAA", 1, i, {}, "path") for i in range(5)]
    with ThreadPoolExecutor(2) as pool:
        out = [
            future.result()
            for _, _, future in a.fetch_batches(
                jobs, lambda url, params: params["driver_number"], "url", pool, 2
            )
        ]
    assert out == list(range(5))


def test_cooldown_and_stop():
    gate = a.Gate()
    gate.cooldown("300")
    assert gate.stopped
    import pytest

    with pytest.raises(RuntimeError, match="stopped"):
        gate.admit()
