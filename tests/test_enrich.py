import pytest

from pipeline.v2.enrich import (
    BoundedHTTP,
    RequestBudgetExceeded,
    select_events,
    select_pair,
)


def test_latest_eligible():
    events = [
        {"season": y, "round_number": r, "lap_count": n}
        for y, r, n in [(2022, 1, 2), (2026, 1, 2), (2026, 2, 0), (2025, 2, 3)]
    ]
    assert select_events(events, None, 2) == [events[1], events[3]]
    assert select_events(events, 2026, 3) == [events[1]]


def test_common_laps():
    assert select_pair([("VER", []), ("LEC", [2, 4, 6]), ("NOR", [4, 6])]) == (
        "LEC",
        "NOR",
        4,
    )
    assert select_pair([("A", [1]), ("B", [2])]) is None


def test_request_budget_and_reuse():
    calls = []

    def http(url, params):
        calls.append(url)
        return [params]

    bounded = BoundedHTTP(http, 1)
    assert bounded("a", {"x": 1}) == bounded("a", {"x": 1})
    with pytest.raises(RequestBudgetExceeded):
        bounded("b", {})
    assert calls == ["a"]


def test_failed_requests_count():
    def http(url, params):
        raise ValueError("unavailable")

    bounded = BoundedHTTP(http, 1)
    with pytest.raises(ValueError):
        bounded("a", {})
    with pytest.raises(RequestBudgetExceeded):
        bounded("a", {})
