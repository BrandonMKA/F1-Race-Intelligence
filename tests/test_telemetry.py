from datetime import datetime, timezone

import pytest

from pipeline.v2.telemetry import samples

START = datetime(2026, 1, 1, tzinfo=timezone.utc)


def row(**changes):
    return {
        "session_key": 1,
        "driver_number": 2,
        "date": "2026-01-01T00:00:01Z",
        "speed": 300,
        **changes,
    }


def test_missing_not_zero():
    result = samples([row()], 1, 2, START, 10)
    assert result[0]["speed"] == 300
    assert result[0]["throttle"] is None


def test_wrong_identity():
    with pytest.raises(ValueError, match="identity"):
        samples([row(driver_number=3)], 1, 2, START, 10)


def test_window_and_duplicates():
    result = samples([row(), row(), row(date="2026-01-01T00:00:11Z")], 1, 2, START, 10)
    assert len(result) == 1
    with pytest.raises(ValueError, match="duplicate"):
        samples([row(), row(speed=301)], 1, 2, START, 10)


def test_resolve_driver_full_roster():
    from pipeline.v2.telemetry import resolve_driver

    roster = [
        {"session_key": 11353, "driver_number": 1, "name_acronym": "NOR"},
        {
            "session_key": 11353,
            "driver_number": "3",
            "name_acronym": " ver ",
            "full_name": "Max VERSTAPPEN",
            "team_name": "Red Bull Racing",
        },
    ]
    result = {"driver_number": 3, "driver_code": "VER", "full_name": "Max Verstappen"}
    assert resolve_driver(roster, 11353, result) == 3


@pytest.mark.parametrize(
    "roster",
    [
        [{"session_key": 11353, "driver_number": 1, "name_acronym": "VER"}],
        [{"session_key": 11353, "driver_number": 3, "name_acronym": "NOR"}],
        [{"session_key": 999, "driver_number": 3, "name_acronym": "VER"}],
        [{"session_key": 11353, "driver_number": 3, "name_acronym": "VER"}] * 2,
        [
            {"session_key": 11353, "driver_number": 3, "name_acronym": "VER"},
            {"session_key": 11353, "driver_number": 1, "name_acronym": "VER"},
        ],
    ],
)
def test_resolve_driver_rejects_conflicts(roster):
    from pipeline.v2.telemetry import resolve_driver

    with pytest.raises(ValueError, match="identity mismatch"):
        resolve_driver(roster, 11353, {"driver_number": 3, "driver_code": "VER"})


def test_eligible_excludes_incomplete_laps():
    from pipeline.v2.telemetry import eligible

    assert eligible(
        {
            1: {"lap_duration": None, "date_start": "x"},
            5: {"lap_duration": 85, "date_start": "x"},
            6: {"lap_duration": 85},
        }
    ) == [5]


def test_cache_rejects_stale_or_invalid_samples(tmp_path):
    import json

    from pipeline.v2.telemetry import cached

    path = tmp_path / "trace.json"
    event = {"event_id": "2026-12-race", "digest": "abc"}
    result = {"driver_code": "LEC", "driver_number": 16}
    record = {
        "schema_version": 1,
        "event_id": event["event_id"],
        "race_digest": "abc",
        **result,
        "lap": 5,
        "duration": 85,
        "samples": [
            {
                "t": 1,
                "speed": 200,
                "throttle": None,
                "brake": None,
                "n_gear": None,
                "rpm": None,
            }
        ],
    }
    path.write_text(json.dumps(record))
    assert cached(path, event, result, 5)
    assert not cached(path, {**event, "digest": "new"}, result, 5)
    record["samples"][0]["speed"] = -1
    path.write_text(json.dumps(record))
    assert not cached(path, event, result, 5)
