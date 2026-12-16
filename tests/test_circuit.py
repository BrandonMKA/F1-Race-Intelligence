from datetime import datetime, timezone

import pytest

from pipeline.v2.circuit import locations

START = datetime(2026, 1, 1, tzinfo=timezone.utc)


def row(**kwargs):
    return dict(
        {
            "session_key": 1,
            "driver_number": 2,
            "date": START.isoformat(),
            "x": 10,
            "y": 20,
        },
        **kwargs
    )


def test_location_validation():
    assert locations([row(), row()], 1, 2, START, 10) == [{"t": 0, "x": 10, "y": 20}]
    assert locations([row(x=0, y=0)], 1, 2, START, 10) == []


def test_wrong_identity():
    with pytest.raises(ValueError, match="identity"):
        locations([row(driver_number=3)], 1, 2, START, 10)


def test_conflicting_samples():
    with pytest.raises(ValueError, match="Conflicting"):
        locations([row(), row(x=30)], 1, 2, START, 10)
