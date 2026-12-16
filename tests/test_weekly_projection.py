import pytest

from pipeline.v2.weekly_projection import (
    OMISSION,
    OMISSION_DIGEST,
    reviewed_omissions,
    validate_delivery,
)


def event(year, round_number, digest="a" * 64):
    return dict(
        season=year,
        round_number=round_number,
        session_name="Race",
        result_count=22,
        event_id=f"{year}-{round_number:02d}-race",
        digest=digest,
    )


def test_omission_rotates_out():
    events = [event(2026, 6, OMISSION_DIGEST), event(2027, 1)]
    assert reviewed_omissions(events) == [OMISSION]
    assert reviewed_omissions(events + [event(2028, 1)]) == []
    with pytest.raises(ValueError, match="identity changed"):
        reviewed_omissions([event(2026, 6)])


def fixture():
    state = dict(
        snapshot="a" * 64,
        candidate_seasons=[2025, 2026],
        analytics={OMISSION: {"results": 22}},
    )
    plan = dict(
        full_snapshot=state["snapshot"],
        snapshot_id="b" * 64,
        seasons=[2025, 2026],
        private_review_only=True,
        publication_authorized=False,
        profile="public",
        compact=True,
        missing_features=[OMISSION],
        omitted_replay=[OMISSION],
        events={OMISSION: {"telemetry_laps": 1429, "coordinate_partitions": 0}},
    )
    return state, plan


def test_projection_binding():
    state, plan = fixture()
    validate_delivery(plan, state)
    for key, value in [
        ("full_snapshot", "c" * 64),
        ("private_review_only", False),
        ("missing_features", ["2026-05-race"]),
        ("events", {}),
    ]:
        with pytest.raises(ValueError):
            validate_delivery(dict(plan, **{key: value}), state)


def test_missing_laps_rejected():
    state, plan = fixture()
    plan["events"][OMISSION]["telemetry_laps"] = 0
    with pytest.raises(ValueError):
        validate_delivery(plan, state)
