from copy import deepcopy

import pytest

from pipeline.v2.session_evidence import BoundedHTTP, classify, gather


@pytest.fixture
def evidence():
    summary = dict(
        event=dict(
            event_id="2025-02-race",
            season=2025,
            round_number=2,
            session_date="2025-03-23T07:00:00+00:00",
            digest="example",
        ),
        results=[
            dict(driver_code="NOR", driver_number=1, finish_position=2),
            dict(driver_code="VER", driver_number=3, finish_position=1),
        ],
    )
    race = dict(
        season="2025",
        round="2",
        date="2025-03-23",
        time="07:00:00Z",
        Circuit={"Location": {"country": "China"}},
        Results=[
            dict(Driver=dict(code="NOR"), number="4", position="2"),
            dict(Driver=dict(code="VER"), number="1", position="1"),
        ],
    )
    sessions = [
        dict(
            session_name="Race",
            year=2025,
            date_start="2025-03-23T07:00:00Z",
            country_name="China",
            session_key=9998,
        )
    ]
    roster = [
        dict(session_key=9998, driver_number=4, name_acronym="NOR"),
        dict(session_key=9998, driver_number=1, name_acronym="VER"),
    ]
    return summary, race, sessions, roster


def test_corroborates_only_session_numbers(evidence):
    summary, race, sessions, roster = evidence
    original = deepcopy(summary)
    result = classify(summary, race, sessions, lambda key: roster)
    assert result["status"] == "corroborated"
    assert result["session_numbers"] == {"NOR": 4, "VER": 1}
    assert result["corrections"]["VER"] == {"snapshot": 3, "race": 1}
    assert len(result["roster_sha256"]) == 64
    assert result["acquisition_authorized"] is False
    assert summary == original


@pytest.mark.parametrize("conflict", ["time", "country", "duplicate", "snapshot"])
def test_conflict_does_not_request_roster(evidence, conflict):
    summary, race, sessions, _ = evidence
    if conflict == "time":
        sessions[0]["date_start"] = "2025-03-23T10:00:00Z"
    elif conflict == "country":
        sessions[0]["country_name"] = "Bahrain"
    elif conflict == "duplicate":
        sessions.append(dict(sessions[0], session_key=9999))
    else:
        summary["event"]["session_date"] = None
    result = classify(
        summary, race, sessions, lambda _: pytest.fail("Unexpected roster request")
    )
    assert result["status"] == (
        "snapshot-date-conflict" if conflict == "snapshot" else "session-conflict"
    )
    assert result["candidates"]
    assert result["acquisition_authorized"] is False
    assert "session_numbers" not in result


def test_bad_classification_or_roster_stays_blocked(evidence):
    summary, race, sessions, roster = evidence
    roster[0]["session_key"] = 9000
    assert classify(summary, race, sessions, lambda _: roster)["status"] == (
        "identity-conflict"
    )
    race["Results"][0]["position"] = "8"
    result = classify(
        summary, race, sessions, lambda _: pytest.fail("Unexpected roster request")
    )
    assert result["status"] == "identity-conflict"
    assert "Classification conflict" in result["reason"]


def test_metadata_gather_reuses_session_listing(evidence):
    summary, race, sessions, roster = evidence
    calls = []

    def http(url, params):
        calls.append(url)
        if url.endswith("/results/"):
            return {"MRData": {"total": "2", "RaceTable": {"Races": [race]}}}
        if url.endswith("/sessions"):
            return sessions
        assert params == {"session_key": 9998}
        return roster

    cache = {}
    assert gather(summary, http, cache)["status"] == "corroborated"
    assert gather(summary, http, cache)["status"] == "corroborated"
    assert len([url for url in calls if url.endswith("/sessions")]) == 1
    assert len(calls) == 5


class Response:
    def __init__(self, status=200):
        self.status_code = status

    def __enter__(self):
        return self

    def __exit__(self, *args):
        pass

    def iter_content(self, _):
        yield b"[]"


class Client:
    def __init__(self, status=200):
        self.status = status
        self.calls = 0

    def get(self, *args, **kwargs):
        assert kwargs["allow_redirects"] is False
        self.calls += 1
        return Response(self.status)


def test_http_budget_and_throttle_stop():
    client = Client()
    http = BoundedHTTP(client, budget=1)
    assert http("metadata", {}) == []
    with pytest.raises(RuntimeError, match="budget"):
        http("metadata", {})
    assert client.calls == 1
    client = Client(429)
    http = BoundedHTTP(client)
    with pytest.raises(RuntimeError, match="429"):
        http("metadata", {})
    with pytest.raises(RuntimeError, match="stopped"):
        http("metadata", {})
    assert client.calls == 1


def test_incomplete_classification_never_requests_roster(evidence):
    summary, race, sessions, _ = evidence
    race["Results"][0]["number"] = 4.5
    result = classify(
        summary, race, sessions, lambda _: pytest.fail("Unexpected roster request")
    )
    assert result["status"] == "identity-conflict"
    assert "session_numbers" not in result


def test_roster_transport_failure_preserves_candidates(evidence):
    summary, race, sessions, _ = evidence

    def failed(_):
        raise RuntimeError("Provider HTTP 429")

    result = classify(summary, race, sessions, failed)
    assert result["status"] == "provider-unavailable"
    assert result["candidates"][0]["session_key"] == 9998
    assert result["acquisition_authorized"] is False
