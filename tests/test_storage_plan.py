import pytest
from test_static_delivery import EVENT, setup

from pipeline.v2.storage_plan import measure, select


def test_selection_accounts_for_indexes_and_strict_budget():
    rows = [
        {
            "event": "2026-02-race",
            "detail_bytes": 100,
            "telemetry_laps": 1,
            "coordinate_partitions": 1,
        },
        {
            "event": "2026-01-race",
            "detail_bytes": 100,
            "telemetry_laps": 1,
            "coordinate_partitions": 0,
        },
    ]
    plan = select(rows, 100, 250, ["2026-01-race"])
    assert plan["selected"] == ["2026-01-race"]
    assert plan["deferred"] == ["2026-02-race"]
    assert plan["bytes"] < 250
    assert select(rows[1:], 100, plan["bytes"])["selected"] == []


def test_measured_plan_matches_stage(tmp_path):
    build, packed, out = setup(tmp_path)
    report = measure(build, packed, out, 1_000_000, 2023, 2026)
    assert report["selected"] == [EVENT]
    assert report["bytes"] == report["all_measured_bytes"]
    assert report["measured_events"][0]["telemetry_laps"] == 1
    assert not out.exists()
    assert not report["publication_authorized"]
    assert not (build / "telemetry-packed").exists()


def test_missing_and_invalid_are_not_selected(tmp_path):
    build, packed, out = setup(tmp_path)
    path = packed / EVENT / "NOR-1.pack"
    path.write_bytes(b"not gzip")
    report = measure(build, packed, out, 1_000_000, 2023, 2026)
    assert report["blocked_events"][0]["event"] == EVENT
    assert not report["selected"]
    with pytest.raises(ValueError, match="already exceeds"):
        measure(build, packed, out, 1, 2023, 2026)
