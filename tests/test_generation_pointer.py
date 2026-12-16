from datetime import datetime, timezone

import pytest

from pipeline.v2.generation_pointer import advance, apply, locked, read_pointer

A, B, C = "a" * 64, "b" * 64, "c" * 64


def fixture(day, count=10, season=2026, traces=4):
    return {
        "time": datetime(2026, 12, day, tzinfo=timezone.utc),
        "checkpoint": {"analytics": {"2026-01-race": {"laps": count}}},
        "plan": {
            "seasons": [season - 1, season],
            "events": {"2026-01-race": {"telemetry_laps": traces}},
        },
    }


@pytest.fixture
def loader():
    records = {A: fixture(1), B: fixture(2), C: fixture(3)}
    return lambda _, key: records[key]


def test_preview_and_promotion(tmp_path, loader):
    assert advance(tmp_path, A, 0, loader=loader)["active"] == A
    assert read_pointer(tmp_path)["revision"] == 0
    apply(tmp_path, A, 0, loader=loader)
    apply(tmp_path, B, 1, loader=loader)
    assert read_pointer(tmp_path)["active"] == B
    with pytest.raises(ValueError, match="Stale"):
        apply(tmp_path, C, 1, loader=loader)
    assert read_pointer(tmp_path)["revision"] == 2


def test_rollback_and_history(tmp_path, loader):
    apply(tmp_path, A, 0, loader=loader)
    apply(tmp_path, B, 1, loader=loader)
    with pytest.raises(ValueError, match="never active"):
        apply(tmp_path, C, 2, rollback=True, loader=loader)
    apply(tmp_path, A, 2, rollback=True, loader=loader)
    assert read_pointer(tmp_path)["active"] == A
    assert len(read_pointer(tmp_path)["history"]) == 3


@pytest.mark.parametrize(
    "candidate",
    [fixture(1), fixture(2, count=9), fixture(2, season=2025), fixture(2, traces=3)],
)
def test_regression(tmp_path, candidate):
    records = {A: fixture(1), B: candidate}

    def load(_, key):
        return records[key]

    apply(tmp_path, A, 0, loader=load)
    original = (tmp_path / "generation-pointer.json").read_bytes()
    with pytest.raises(ValueError):
        apply(tmp_path, B, 1, loader=load)
    assert (tmp_path / "generation-pointer.json").read_bytes() == original


def test_lock(tmp_path, loader):
    with locked(tmp_path), pytest.raises(BlockingIOError):
        apply(tmp_path, A, 0, loader=loader)
    assert read_pointer(tmp_path)["revision"] == 0


def test_failed_validation(tmp_path, loader):
    apply(tmp_path, A, 0, loader=loader)

    def fail(*_):
        raise ValueError("Tampered")

    with pytest.raises(ValueError, match="Tampered"):
        apply(tmp_path, B, 1, loader=fail)
    assert read_pointer(tmp_path)["active"] == A


def test_symlink(tmp_path, loader):
    (tmp_path / "generation-pointer.json").symlink_to(tmp_path / "other")
    with pytest.raises(ValueError, match="Unsafe"):
        apply(tmp_path, A, 0, loader=loader)


def test_real_checkpoint_loader(tmp_path):
    import json

    pytest.importorskip("duckdb")
    from pipeline.v2.generation_pointer import digest, load_generation
    from pipeline.v2.rollback_drill import fingerprint, seed

    source = tmp_path / "seed"
    seed(source)
    checkpoint = json.loads((source / "checkpoint.json").read_text())
    plan = {
        "profile": "public",
        "snapshot_id": checkpoint["snapshot"],
        "seasons": checkpoint["candidate_seasons"],
        "missing_features": [],
        "bytes": 100,
        "events": {"2025-01-race": {"telemetry_laps": 1}},
    }
    record = {"state": fingerprint(source), "delivery": plan}
    key = digest(record)
    (source / "qualification.json").write_text(
        json.dumps({**record, "approval_id": key})
    )
    store = tmp_path / "retained"
    store.mkdir()
    source.rename(store / key)
    assert load_generation(store, key)["checkpoint"] == checkpoint
    (store / key / "warehouse.duckdb").write_bytes(b"changed")
    with pytest.raises(ValueError, match="unqualified"):
        load_generation(store, key)
