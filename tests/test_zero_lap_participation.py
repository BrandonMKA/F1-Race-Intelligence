from copy import deepcopy

import pytest

from pipeline.v2.providers import ProviderUnavailable
from pipeline.v2.telemetry import discover, zero_lap_entry


@pytest.fixture
def entry():
    result = dict(
        driver_code="ABC", driver_number=7, finish_position=20, status="Collision"
    )
    race = dict(
        season="2025",
        round="6",
        date="2025-05-04",
        time="20:00:00Z",
        Circuit=dict(Location=dict(country="USA")),
        Results=[
            dict(
                Driver=dict(code="ABC"),
                number="7",
                position="20",
                laps="0",
                status="Collision",
            )
        ],
    )
    return result, race


def test_zero_lap_evidence(entry):
    result, race = entry
    assert zero_lap_entry(race, result)
    for key, val in [
        ("laps", "1"),
        ("number", "8"),
        ("status", "Finished"),
        ("position", "19"),
    ]:
        wrong = deepcopy(race)
        wrong["Results"][0][key] = val
        assert not zero_lap_entry(wrong, result)
    race["Results"].append(deepcopy(race["Results"][0]))
    assert not zero_lap_entry(race, result)


@pytest.mark.parametrize(
    "endpoint,code,laps,allowed",
    [
        ("laps", "HTTP 404", "0", True),
        ("laps", "HTTP 404", "1", False),
        ("laps", "HTTP 500", "0", False),
        ("drivers", "HTTP 404", "0", False),
    ],
)
def test_discovery_only_accepts_zero_lap_404(
    entry, monkeypatch, endpoint, code, laps, allowed
):
    result, race = entry
    race["Results"][0]["laps"] = laps
    monkeypatch.setattr("pipeline.v2.providers.match_session", lambda *_: 42)

    def http(url, params):
        name = url.rstrip("/").split("/")[-1]
        if name == endpoint:
            raise ProviderUnavailable(code)
        return {
            "results": {"MRData": {"RaceTable": {"Races": [race]}}},
            "drivers": [dict(session_key=42, driver_number=7, name_acronym="ABC")],
            "laps": [],
        }[name]

    event = dict(season=2025, round_number=6, digest="fixture")
    if allowed:
        assert discover(event, result, http) == (42, 7, {})
    else:
        with pytest.raises(ProviderUnavailable):
            discover(event, result, http)
