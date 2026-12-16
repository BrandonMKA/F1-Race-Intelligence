import copy

import pytest

from pipeline.v2.production_qualification import fixtures, relative_request, summarize


def delivery():
    events = {
        f"{year}-{i:02}-race": {"telemetry_laps": 1, "coordinate_partitions": 1}
        for year, count in [(2025, 24), (2026, 23)]
        for i in range(1, count + 1)
    }
    events["2026-06-race"]["coordinate_partitions"] = 0
    return dict(seasons=[2025, 2026], missing_features=["2026-06-race"], events=events)


def test_reviewed_coverage():
    assert fixtures(delivery()) == "2026-12-race"


@pytest.mark.parametrize("change", ["window", "omission", "coverage", "count"])
def test_reject_unreviewed_coverage(change):
    report = copy.deepcopy(delivery())
    if change == "window":
        report["seasons"] = [2026, 2027]
    elif change == "omission":
        report["missing_features"] = []
    elif change == "coverage":
        report["events"]["2025-01-race"]["telemetry_laps"] = 0
    else:
        report["events"].pop("2025-01-race")
    with pytest.raises(ValueError):
        fixtures(report)


def test_mount():
    assert relative_request("/f1-review/data/events.json?x=1") == "/data/events.json"
    assert relative_request("/data/events.json") is None
    assert relative_request("/f1-review/") == "/"


def test_report_never_authorizes():
    report = summarize([], "same", "same", {}, True)
    assert not report["local_qualification_passed"]
    assert not report["publication_authorized"]
    assert not report["deployment_enabled"]


def test_changed_candidate():
    report = summarize([], "before", "after", {}, True)
    assert not report["candidate_unchanged"]
    assert not report["local_qualification_passed"]
