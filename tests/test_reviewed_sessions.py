from copy import deepcopy

import pytest

from pipeline.v2.reviewed_sessions import REVIEWED, reviewed_session
from pipeline.v2.telemetry import discover


@pytest.fixture(params=list(REVIEWED))
def special(request):
    digest = request.param
    (
        rnd,
        name,
        circuit,
        country,
        scheduled,
        actual,
        key,
        meeting,
        track,
        label,
        location,
    ) = REVIEWED[digest]
    event = dict(
        season=2026,
        round_number=rnd,
        session_date=actual,
        event_name=name,
        event_id=f"2026-{rnd:02d}-race",
        result_count=1,
        digest=digest,
    )
    classification = dict(
        season="2026",
        round=str(rnd),
        raceName=name,
        date=scheduled[:10],
        time=scheduled[11:],
        Circuit=dict(circuitId=circuit, Location=dict(country=country)),
        Results=[dict(Driver=dict(code="ABC"), number="4", position="1")],
    )
    session = dict(
        session_key=key,
        meeting_key=meeting,
        circuit_key=track,
        year=2026,
        date_start=actual,
        country_name=label,
        location=location,
        session_type="Race",
        session_name="Race",
        is_cancelled=False,
    )
    drivers = [dict(session_key=key, driver_number=4, name_acronym="ABC")]
    return event, classification, session, drivers


def test_reviewed_provider_session(special):
    event, race, session, drivers = special

    def http(url, params):
        return {
            "results": dict(MRData=dict(RaceTable=dict(Races=[race]))),
            "drivers": drivers,
            "sessions": [session],
            "laps": [],
        }[url.rstrip("/").split("/")[-1]]

    result = dict(driver_code="ABC", driver_number=4, finish_position=1)
    assert discover(event, result, http) == (session["session_key"], 4, {})
    with pytest.raises(ValueError):
        discover(event, dict(result, finish_position=2), http)


@pytest.mark.parametrize(
    "field",
    [
        "country_name",
        "date_start",
        "circuit_key",
        "meeting_key",
        "session_key",
        "is_cancelled",
    ],
)
def test_session_drift_blocked(special, field):
    event, race, session, drivers = special
    session[field] = "2030-01-01T12:00:00Z" if field == "date_start" else "changed"
    with pytest.raises(ValueError):
        reviewed_session(event, race, [session], lambda _: drivers)


def test_ambiguous_roster_start_or_session_rejected(special):
    event, race, session, drivers = special
    for sessions, roster in [
        ([session, deepcopy(session)], drivers),
        ([session], drivers * 2),
        ([session], []),
    ]:
        with pytest.raises(ValueError):
            reviewed_session(event, race, sessions, lambda _, rows=roster: rows)
    with pytest.raises(ValueError):
        reviewed_session(
            event, dict(race, time="21:15:00Z"), [session], lambda _: drivers
        )
