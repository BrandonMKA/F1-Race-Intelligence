import json
from datetime import datetime

import pytest

from pipeline.v2.operations import EASTERN, run, should_run

MONDAY = datetime(2026, 12, 14, 6, 17, tzinfo=EASTERN)
TUESDAY = datetime(2026, 12, 15, 6, 17, tzinfo=EASTERN)


def test_schedule_dst():
    summer = datetime(2026, 7, 6, 6, 17, tzinfo=EASTERN)
    assert should_run("17 10 * * 1,2", summer, {})
    assert not should_run("17 11 * * 1,2", summer, {})
    assert should_run("17 11 * * 1,2", MONDAY, {})
    assert not should_run("17 10 * * 1,2", MONDAY, {})


def test_retry_only_if_needed():
    assert should_run("17 11 * * 1,2", TUESDAY, {})
    state = {"last_success_week": "2026-12-14"}
    assert not should_run("17 11 * * 1,2", TUESDAY, state)
    assert should_run("manual", TUESDAY, state)


def test_success_and_skip(tmp_path):
    calls = []

    def refresh(db, season, provider):
        calls.append((season, provider))
        return 0

    def publish(db, output):
        return {"path": str(output / "abc"), "bytes": 100, "races": 1}

    assert (
        run(tmp_path, "manual", MONDAY, refresh=refresh, publish=publish) == "success"
    )
    assert (
        run(tmp_path, "17 11 * * 1,2", TUESDAY, refresh=refresh, publish=publish)
        == "skipped"
    )
    assert calls == [(2026, "jolpica")]
    state = json.loads((tmp_path / "operations.json").read_text())
    assert state["snapshot_id"] == "abc"


@pytest.mark.parametrize("code", [1, 2])
def test_incomplete_preserves_success(tmp_path, code):
    path = tmp_path / "operations.json"
    path.write_text(
        json.dumps({"last_success_week": "2026-12-07", "snapshot_id": "previous"})
    )

    def forbidden(*args):
        pytest.fail("Incomplete refresh must not build a snapshot")

    assert (
        run(tmp_path, "manual", MONDAY, refresh=lambda *args: code, publish=forbidden)
        == "incomplete"
    )
    state = json.loads(path.read_text())
    assert state["snapshot_id"] == "previous"
    assert state["last_success_week"] == "2026-12-07"


def test_publication_failure(tmp_path):
    def broken(*args):
        raise ValueError("Invalid snapshot")

    with pytest.raises(ValueError, match="Invalid snapshot"):
        run(tmp_path, "manual", MONDAY, refresh=lambda *args: 0, publish=broken)
    assert json.loads((tmp_path / "operations.json").read_text())["outcome"] == "failed"
