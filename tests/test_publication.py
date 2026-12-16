import json
from datetime import datetime, timezone
from pathlib import Path

import duckdb
import pytest

from pipeline.v2.publish import build, verify


@pytest.fixture
def warehouse(tmp_path):
    path = tmp_path / "warehouse.duckdb"
    with duckdb.connect(str(path)) as db:
        db.execute(Path("database/warehouse.sql").read_text())
        now = datetime(2026, 1, 1, tzinfo=timezone.utc)
        db.execute(
            "INSERT INTO race_session VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            [2025, 1, "Race", "Fixture GP", now, "fixture", now, "a" * 64, 1, 1, None],
        )
        db.execute(
            "INSERT INTO race_result (season, round_number, session_name, "
            "driver_code, constructor_name, grid_position, "
            "finish_position, points) "
            "VALUES (2025,1,'Race','ABC','Team',2,1,25)"
        )
        db.execute(
            "INSERT INTO race_lap (season,round_number,session_name,driver_code,"
            "lap_number,lap_time_ms) VALUES (2025,1,'Race','ABC',1,90000)"
        )
    return path


def test_build_and_repeat(warehouse, tmp_path):
    out = tmp_path / "out"
    first = build(warehouse, out)
    assert first == build(warehouse, out)
    path = Path(first["path"])
    assert verify(path) == first["bytes"]
    summary = json.loads((path / "races/2025-01-race/summary.json").read_text())
    assert summary["analytics"]["fastest_laps"][0]["lap_time_ms"] == 90000
    assert summary["event"]["coverage"]["compound"] == 0
    assert summary["analytics"]["stints"] == []
    manifest = json.loads((path / "manifest.json").read_text())
    assert manifest["public_release_authorized"] is False


def test_tampering_detected(warehouse, tmp_path):
    path = Path(build(warehouse, tmp_path / "out")["path"])
    (path / "events.json").write_text("[]")
    with pytest.raises(ValueError, match="Integrity"):
        verify(path)


def test_budget_keeps_pointer(warehouse, tmp_path):
    out = tmp_path / "out"
    build(warehouse, out)
    old = (out / "latest.json").read_bytes()
    with pytest.raises(ValueError, match="budget"):
        build(warehouse, out, limit=10)
    assert (out / "latest.json").read_bytes() == old
    assert not list(out.glob(".candidate-*"))


def test_count_mismatch(warehouse, tmp_path):
    with duckdb.connect(str(warehouse)) as db:
        db.execute("UPDATE race_session SET lap_count=2")
    with pytest.raises(ValueError, match="Row count mismatch"):
        build(warehouse, tmp_path / "out")


def test_results_only(warehouse, tmp_path):
    with duckdb.connect(str(warehouse)) as db:
        db.execute("DELETE FROM race_lap")
        db.execute("UPDATE race_session SET lap_count=0")
    path = Path(build(warehouse, tmp_path / "out")["path"])
    events = json.loads((path / "events.json").read_text())
    assert events[0]["timing_status"] == "results-only"
    assert json.loads((path / "races/2025-01-race/laps.json").read_text()) == []


def test_weekly_roundtrip_and_tamper(warehouse, tmp_path):
    from pipeline.v2.operations import EASTERN, run
    from pipeline.v2.weekly_gate import restore, seal

    now = datetime(2025, 2, 3, 6, tzinfo=EASTERN)
    assert run(tmp_path, "manual", now, refresh=lambda *_: 0) == "success"
    seal(tmp_path)
    restore(tmp_path)
    assert run(tmp_path, "0 11 * * 1,2", now) == "skipped"
    warehouse.write_bytes(b"changed")
    with pytest.raises(ValueError, match="checksum"):
        restore(tmp_path)
