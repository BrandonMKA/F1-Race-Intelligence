from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from unittest.mock import patch
from urllib.parse import unquote

import pytest

from pipeline.v2 import bulk_acquisition as bulk
from pipeline.v2 import concurrent_acquisition as concurrent
from pipeline.v2 import full_circuit as circuit
from pipeline.v2 import full_telemetry as telemetry
from pipeline.v2 import packed_telemetry

START = datetime(2025, 1, 1, tzinfo=timezone.utc)
EVENT = {"event_id": "2025-01-race", "digest": "abc"}
RESULT = {"driver_code": "AAA", "driver_number": 1}
PARAMS = {"session_key": 11, "driver_number": 1}


def rows(start, end, params):
    """Generate deterministic one-Hz provider rows at exact timestamp boundaries."""
    first = int((start - START).total_seconds())
    last = int((end - START).total_seconds())
    return [
        dict(
            params,
            date=(START + timedelta(seconds=i)).isoformat(),
            speed=200,
            throttle=50,
            brake=0,
            n_gear=4,
            rpm=10000,
            x=i + 1,
            y=10,
        )
        for i in range(first, last + 1)
    ]


class FakeHTTP:
    def __init__(self, truncate=False):
        self.calls = []
        self.truncate = truncate

    def __call__(self, url, params):
        start, end = unquote(url).split("?date>=")[1].split("&date<=")
        start, end = datetime.fromisoformat(start), datetime.fromisoformat(end)
        self.calls.append((start, end))
        if self.truncate and (end - start).total_seconds() > 480:
            end = start + timedelta(seconds=30)
        return rows(start, end, params)


def discover(*_args):
    return (
        11,
        1,
        {
            i
            + 1: {
                "date_start": (START + timedelta(seconds=i * 120)).isoformat(),
                "lap_duration": 120,
            }
            for i in range(10)
        },
    )


def test_real_telemetry_writer(tmp_path):
    http, stats, report = FakeHTTP(), bulk.Stats(), {}
    with (
        patch.object(telemetry.t, "discover", discover),
        patch.object(telemetry.t, "eligible", lambda rows: sorted(rows)),
    ):
        bulk.telemetry_driver(
            telemetry.run_driver,
            stats,
            EVENT,
            RESULT,
            http,
            tmp_path / "archive",
            tmp_path / "browser",
            10**7,
            10**7,
            2,
            report,
        )
    assert report["ready"] == list(range(1, 11))
    assert not report["failed"]
    assert len(http.calls) == 1
    assert stats.counts["car_data_bulk_served"] == 3
    archive = tmp_path / "archive" / EVENT["event_id"] / "AAA-5.json.gz"
    record = telemetry.read_archive(archive, EVENT, RESULT, 5, 11)
    assert len(record["samples"]) == 121
    assert record["samples"][0]["t"] == 0
    assert record["samples"][-1]["t"] == 120
    browser = tmp_path / "browser" / EVENT["event_id"] / "AAA-5.pack"
    assert packed_telemetry.unpack(browser.read_bytes())["lap"] == 5


def test_truncation_falls_back(tmp_path):
    http, stats, report = FakeHTTP(truncate=True), bulk.Stats(), {}
    with (
        patch.object(telemetry.t, "discover", discover),
        patch.object(telemetry.t, "eligible", lambda rows: sorted(rows)),
    ):
        bulk.telemetry_driver(
            telemetry.run_driver,
            stats,
            EVENT,
            RESULT,
            http,
            tmp_path / "archive",
            tmp_path / "browser",
            10**7,
            10**7,
            2,
            report,
        )
    assert report["ready"] == list(range(1, 11))
    assert len(http.calls) == 4
    assert stats.counts["car_data_small_calls"] == 3


def test_real_concurrent_circuit_writer(tmp_path):
    http, stats = FakeHTTP(), bulk.Stats()
    with patch.object(circuit.t, "discover", discover), ThreadPoolExecutor(2) as pool:
        assert bulk.circuit_race(
            concurrent.acquire,
            stats,
            EVENT,
            [RESULT],
            http,
            tmp_path,
            10**7,
            pool,
            2,
        )
    assert len(http.calls) == 1
    assert stats.counts["location_bulk_served"] == 4
    assert (tmp_path / EVENT["event_id"] / "circuit-3-AAA.pack").is_file()
    # A second run must perform no coordinate requests for valid cached windows.
    http.calls.clear()
    with patch.object(circuit.t, "discover", discover), ThreadPoolExecutor(2) as pool:
        assert bulk.circuit_race(
            concurrent.acquire,
            bulk.Stats(),
            EVENT,
            [RESULT],
            http,
            tmp_path,
            10**7,
            pool,
            2,
        )
    assert not http.calls


def test_bulk_identity_and_coverage():
    wrong = rows(START, START, dict(PARAMS, driver_number=2))
    with pytest.raises(ValueError, match="identity"):
        bulk.Buffer(wrong, PARAMS, START, START)
    assert not bulk.coverage([{"t": 0}, {"t": 10}], 10)
    assert bulk.coverage([{"t": 0}, {"t": 1}], 1)


def test_benchmark_detects_truncation():
    windows = [
        (START, START + timedelta(seconds=300)),
        (START + timedelta(seconds=300), START + timedelta(seconds=600)),
    ]

    def normalize(raw, a, b):
        return bulk.t.samples(raw, 11, 1, a, (b - a).total_seconds())

    report = bulk.compare_block(FakeHTTP(), "car_data", PARAMS, windows, normalize)
    assert report["normalized_equal"] and report["coverage_ok"]
    with pytest.raises(ValueError, match="No observed"):
        bulk.compare_block(
            FakeHTTP(truncate=True), "car_data", PARAMS, windows, normalize
        )


def test_rate_limited_bulk_does_not_trigger_fallback():
    def denied(*_args):
        raise bulk.ProviderUnavailable("HTTP 429")

    with pytest.raises(bulk.ProviderUnavailable, match="429"):
        bulk.try_bulk(
            denied,
            "car_data",
            PARAMS,
            START,
            START + timedelta(seconds=20),
            bulk.Stats(),
        )
