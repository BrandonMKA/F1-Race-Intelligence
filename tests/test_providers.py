"""Provider contracts using synthetic paginated responses; no network calls."""

from datetime import datetime, timezone

import pandas as pd
import pytest

from pipeline.v2 import providers

RACE = {
    "season": "2026",
    "round": "12",
    "raceName": "Fixture Grand Prix",
    "date": "2026-08-23",
    "time": "13:00:00Z",
    "Circuit": {"Location": {"country": "Netherlands"}},
}


def driver(code, number, laps, finish):
    return {
        "Driver": {
            "driverId": code.lower(),
            "code": code,
            "givenName": "Test",
            "familyName": code,
        },
        "Constructor": {"name": "Fixture Team"},
        "number": str(number),
        "grid": str(finish),
        "position": str(finish),
        "points": "25.00",
        "status": "Finished",
        "laps": str(laps),
    }


RESULTS = [driver("ABC", 44, 2, 1), driver("DEF", 55, 1, 2)]
TIMINGS = [
    (1, {"driverId": "abc", "position": "1", "time": "1:30.000"}),
    (1, {"driverId": "def", "position": "2", "time": "1:35.000"}),
    (2, {"driverId": "abc", "position": "1", "time": "1:31.000"}),
]


def page(endpoint, offset, *, records=None):
    records = (
        records
        if records is not None
        else (RESULTS if endpoint == "results" else TIMINGS)
    )
    batch = records[offset : offset + 2]
    if endpoint == "laps":
        batch = [{"number": str(number), "Timings": [row]} for number, row in batch]
    return {
        "MRData": {
            "total": str(len(records)),
            "limit": "2",
            "offset": str(offset),
            "RaceTable": {
                "season": "2026",
                "round": "12",
                "Races": [
                    {**RACE, "Results" if endpoint == "results" else "Laps": batch}
                ],
            },
        }
    }


def http(url, params):
    endpoint = url.rstrip("/").split("/")[-1]
    if endpoint in ("results", "laps") and url.startswith(providers.JOLPICA):
        return page(endpoint, params["offset"])
    if endpoint == "sessions":
        return [
            {
                "session_key": 123,
                "session_name": "Race",
                "year": 2026,
                "country_name": "Netherlands",
                "date_start": "2026-08-23T13:00:00Z",
            }
        ]
    if endpoint == "drivers":
        return [
            {"session_key": 123, "driver_number": 44, "name_acronym": "ABC"},
            {"session_key": 123, "driver_number": 55, "name_acronym": "DEF"},
        ]
    if endpoint == "laps":
        return [
            {
                "session_key": 123,
                "driver_number": 44,
                "lap_number": 1,
                "lap_duration": 90.0,
                "duration_sector_1": 30.0,
                "duration_sector_2": 30.1,
                "duration_sector_3": 29.9,
                "is_pit_out_lap": False,
            },
            {
                "session_key": 123,
                "driver_number": 44,
                "lap_number": 2,
                "lap_duration": 99.0,
                "duration_sector_1": 33.0,
            },
        ]
    if endpoint == "stints":
        return [
            {
                "session_key": 123,
                "driver_number": 44,
                "lap_start": 1,
                "lap_end": 2,
                "stint_number": 1,
                "compound": "SOFT",
            }
        ]
    raise AssertionError(f"Unexpected call {url}")


def test_jolpica_paginates_timing_rows():
    called = []

    def tracked(url, params):
        called.append((url, params["offset"]))
        return http(url, params)

    results, laps, meta = providers.load_jolpica(2026, 12, http=tracked)
    assert len(results) == 2
    assert len(laps) == 3
    assert called[-1][1] == 2
    assert meta["source"] == "jolpica"
    assert laps["lap_time_ms"].tolist() == [90000, 95000, 91000]
    assert laps["pit_in"].isna().all() and laps["compound"].isna().all()


def test_missing_laps_returns_classification_only():
    def missing(url, params):
        if url.endswith("/laps/"):
            raise providers.ProviderUnavailable("offline")
        return http(url, params)

    results, laps, meta = providers.load_jolpica(2026, 12, http=missing)
    assert len(results) == 2 and laps.empty
    assert meta["source_detail"]["timing_note"] == "offline"


def test_incomplete_lap_coverage_not_saved_as_complete():
    def truncated(url, params):
        if url.endswith("/laps/"):
            return page("laps", params["offset"], records=TIMINGS[:2])
        return http(url, params)

    _, laps, meta = providers.load_jolpica(2026, 12, http=truncated)
    assert laps.empty
    assert "coverage" in meta["source_detail"]["timing_note"]


def test_duplicate_timing_fails_closed():
    def duplicate(url, params):
        if url.endswith("/laps/"):
            return page("laps", params["offset"], records=[*TIMINGS, TIMINGS[0]])
        return http(url, params)

    with pytest.raises(ValueError, match="Duplicate"):
        providers.load_jolpica(2026, 12, http=duplicate)


def test_combined_enriches_only_reconciled_laps():
    _, laps, meta = providers.load_combined(2026, 12, http=http)
    assert meta["source"] == "jolpica+openf1"
    assert meta["source_detail"]["openf1_session_key"] == 123
    assert meta["source_detail"]["enriched_laps"] == 1
    first = laps.iloc[0]
    assert first["compound"] == "SOFT" and first["sector_2_ms"] == 30100
    assert pd.notna(first["pit_out"]) and not bool(first["pit_out"])
    assert pd.isna(laps.iloc[2]["sector_1_ms"])
    assert laps["pit_in"].isna().all()


def test_enrichment_mismatch_preserves_base_data():
    def wrong(url, params):
        if url.endswith("/drivers"):
            return [{"session_key": 999, "driver_number": 44, "name_acronym": "ABC"}]
        return http(url, params)

    _, laps, meta = providers.load_combined(2026, 12, http=wrong)
    assert len(laps) == 3 and meta["source"] == "jolpica"
    assert laps["sector_1_ms"].isna().all()
    assert "mismatch" in meta["source_detail"]["enrichment_note"]


def test_schedule_filters_future_races():
    def schedule(url, params):
        return {
            "MRData": {
                "offset": "0",
                "total": "2",
                "RaceTable": {
                    "season": "2026",
                    "Races": [RACE, {**RACE, "round": "13", "date": "2026-09-01"}],
                },
            }
        }

    now = datetime(2026, 8, 24, tzinfo=timezone.utc)
    assert providers.completed_rounds(2026, http=schedule, now=now) == [12]


def test_request_retries_429(monkeypatch):
    class Response:
        headers = {"Retry-After": "1"}

        def __init__(self, status):
            self.status_code = status

        def json(self):
            return {"ok": True}

    responses = iter([Response(429), Response(200)])
    monkeypatch.setattr(providers.requests, "get", lambda *a, **k: next(responses))
    monkeypatch.setattr(providers.time, "sleep", lambda seconds: None)
    assert providers.get_json("https://example.invalid", {}) == {"ok": True}
