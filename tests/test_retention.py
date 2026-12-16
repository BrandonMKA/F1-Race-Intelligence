import fcntl
import json
import shutil
import subprocess

import pytest
from test_warehouse import fixture

from pipeline.v2.ingest import refresh
from pipeline.v2.publish import build
from pipeline.v2.retention import inventory, quarantine
from pipeline.v2.warehouse import open_warehouse


def populate(root, years):
    subprocess.run(["git", "init", "-q"], cwd=root, check=True)
    (root / ".gitignore").write_text(".review/\n.ruff_cache/\n")
    data = root / "local-data"
    data.mkdir()
    (data / ".performance-acquisition.lock").touch()
    for year in years:
        with open_warehouse(data / "warehouse.duckdb") as conn:
            refresh(conn, year, [1], fetch=fixture)
        result = build(data / "warehouse.duckdb", data / "snapshots")
    latest = json.loads((data / "snapshots/latest.json").read_text())
    (data / "operations.json").write_text(json.dumps(dict(latest, outcome="success")))
    shutil.copytree(result["path"], root / "frontend/public/data")
    for i in range(2):
        folder = root / f".review/closeout-20261215T00000000000{i}Z"
        folder.mkdir(parents=True)
        log = folder / "python-lint.log"
        log.write_text("passed")
        checks = [dict(log=str(log))] if i == 0 else []
        (folder / "summary.json").write_text(json.dumps(dict(checks=checks)))
    return log, latest["snapshot_id"]


def test_insufficient_history_and_active_acquisition(tmp_path):
    log, key = populate(tmp_path, [2025, 2026])
    proposal = inventory(tmp_path)
    assert proposal["snapshots"]["blocked"]
    assert proposal["potential_bytes"] == 6
    with pytest.raises(ValueError, match="Blocked"):
        quarantine(tmp_path, proposal["proposal_id"], key)
    with (tmp_path / "local-data/.performance-acquisition.lock").open() as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        with pytest.raises(BlockingIOError):
            quarantine(tmp_path, proposal["proposal_id"], key)
    assert log.exists()


def test_reviewed_quarantine_only(tmp_path):
    log, key = populate(tmp_path, [2024, 2025, 2026])
    report = inventory(tmp_path)
    assert report["snapshots"]["seasons"] == [2025, 2026]
    assert not report["snapshots"]["blocked"]
    assert report["candidates"][0]["path"] == str(log.relative_to(tmp_path))
    with pytest.raises(ValueError):
        quarantine(tmp_path, "wrong", key)
    state = tmp_path / "local-data/operations.json"
    previous = state.read_bytes()
    state.write_text('{"outcome":"failed"}')
    with pytest.raises(ValueError, match="Unsuccessful"):
        quarantine(tmp_path, report["proposal_id"], key)
    state.write_bytes(previous)
    result = quarantine(tmp_path, report["proposal_id"], key)
    assert not log.exists()
    assert (tmp_path / result["location"] / "0").read_text() == "passed"
    assert (tmp_path / report["candidates"][0]["keep"]).exists()
    assert inventory(tmp_path)["candidates"] == []


def test_symlink_and_changed_proposal(tmp_path):
    log, key = populate(tmp_path, [2024, 2025, 2026])
    report = inventory(tmp_path)
    log.write_text("new evidence")
    with pytest.raises(ValueError):
        quarantine(tmp_path, report["proposal_id"], key)
    (tmp_path / "cache").symlink_to(tmp_path.parent)
    assert "cache" in inventory(tmp_path)["skipped_links_or_special"]
    assert log.read_text() == "new evidence"


def test_unrecognized_files_and_cache(tmp_path, monkeypatch):
    subprocess.run(["git", "init", "-q"], cwd=tmp_path, check=True)
    (tmp_path / ".gitignore").write_text(".ruff_cache/\n")
    cache = tmp_path / ".ruff_cache"
    (cache / "0.1.0").mkdir(parents=True)
    (cache / "CACHEDIR.TAG").write_text("Signature: 8a477f597d28d172789f06886806bc55")
    for name in ("123", ".env", "config.json", "test.py", "download.part"):
        (cache / "0.1.0" / name).write_text("test")
    monkeypatch.setattr("pipeline.v2.retention.version", lambda _: "0.2.0")
    report = inventory(tmp_path)
    assert [r["path"] for r in report["candidates"]] == [".ruff_cache/0.1.0/123"]
    assert (cache / "0.1.0/123").exists()


def test_expired_detail_is_review_only(tmp_path):
    populate(tmp_path, [2025, 2026, 2027])
    for season in [2025, 2026, 2027]:
        for base in ["local-data/full-telemetry", "frontend/telemetry-packed"]:
            folder = tmp_path / base / f"{season}-01-race"
            folder.mkdir(parents=True)
            (folder / "measurement").write_bytes(b"data")
    cache = tmp_path / "cache"
    cache.mkdir()
    (cache / "fastf1_http_cache.sqlite").write_bytes(b"evidence")
    report = inventory(tmp_path)
    review = report["dependency_review"]
    assert list(review["historical_detail"]) == ["2025-01-race"]
    assert review["historical_detail_bytes"] == 8
    assert review["cache"][0]["classification"] == "recovery evidence"
    assert review["recoverable_bytes"] == 0
    assert all(c["path"].endswith(".log") for c in report["candidates"])


def test_cache_roundtrip_never_removes_input(tmp_path):
    from pipeline.v2.retention import cache_roundtrip

    cache = tmp_path / "cache"
    cache.mkdir()
    source = cache / "fastf1_http_cache.sqlite"
    data = b"fixture" * 1000
    source.write_bytes(data)
    report = cache_roundtrip(tmp_path)
    assert report["potential_savings"] > 0
    assert report["recovered_bytes"] == 0 and source.read_bytes() == data
    (cache / (source.name + "-wal")).touch()
    with pytest.raises(ValueError, match="journal"):
        cache_roundtrip(tmp_path)
