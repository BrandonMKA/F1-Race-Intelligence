"""Exact provider discrepancies documented in docs/v2/SESSION_EVIDENCE.md."""

from datetime import datetime

# Keyed by source revision. A new revision requires fresh review.
REVIEWED = {
    "a96948b3fa0f2cca275a84d04bf57006a3ffa2b493e964296e9849c544a30e3b": (
        4,
        "Miami Grand Prix",
        "miami",
        "USA",
        "2026-05-03T20:00:00Z",
        "2026-05-03T17:00:00Z",
        11280,
        1284,
        151,
        "United States",
        "Miami Gardens",
    ),
    "ae5773e6acaba5d05e6b12cd9fcf0ab0cc502ffb22df6d8cb613750d5b928b88": (
        16,
        "Bahrain Grand Prix in Malaysia",
        "sepang",
        "Malaysia",
        "2026-10-04T07:00:00Z",
        "2026-10-04T07:00:00Z",
        11731,
        1308,
        12,
        "Bahrain",
        "Kuala Lumpur",
    ),
}


def expected_session(event):
    rule = REVIEWED.get(event.get("digest"))
    return rule[6] if rule else event.get("entry_session_key")


def reviewed_session(event, race, sessions, drivers_for):
    from pipeline.v2.telemetry import resolve_driver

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
    ) = REVIEWED[event["digest"]]
    start = datetime.fromisoformat(actual)
    if (
        event["event_id"] != f"2026-{rnd:02d}-race"
        or event["event_name"] != name
        or datetime.fromisoformat(event["session_date"]) != start
        or (int(race["season"]), int(race["round"])) != (2026, rnd)
        or race["raceName"] != name
        or race["Circuit"]["circuitId"] != circuit
        or race["Circuit"]["Location"]["country"] != country
        or datetime.fromisoformat(f'{race["date"]}T{race["time"]}')
        != datetime.fromisoformat(scheduled)
    ):
        raise ValueError("Reviewed classification changed")
    matches = [
        s
        for s in sessions
        if s["session_key"] == key
        or (
            s["session_name"] == "Race"
            and datetime.fromisoformat(s["date_start"]) == start
        )
    ]
    expected = dict(
        session_key=key,
        meeting_key=meeting,
        circuit_key=track,
        country_name=label,
        location=location,
        year=2026,
        session_name="Race",
        session_type="Race",
        is_cancelled=False,
    )
    if (
        len(matches) != 1
        or datetime.fromisoformat(matches[0]["date_start"]) != start
        or any(matches[0].get(k) != v for k, v in expected.items())
    ):
        raise ValueError("Reviewed OpenF1 session changed")
    roster = drivers_for(key)
    results = race["Results"]
    if (
        len(results) != len(roster)
        or len(results) != event["result_count"]
        or len({r["Driver"]["code"] for r in results}) != len(results)
    ):
        raise ValueError("Incomplete reviewed roster")
    for row in results:
        resolve_driver(
            roster,
            key,
            dict(driver_code=row["Driver"]["code"], driver_number=row["number"]),
        )
    return key
