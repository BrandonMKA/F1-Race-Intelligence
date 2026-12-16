import gzip
import json
from datetime import datetime

import duckdb
import pytest
from test_static_delivery import EVENT, setup, write

from pipeline.v2.operations import EASTERN, run
from pipeline.v2.rollback_drill import fingerprint, seed
from pipeline.v2.weekly_candidate import qualify, recover, refresh_from, retain
from pipeline.v2.weekly_gate import seal


def test_weekly_detail_approval_and_independent_restore(tmp_path):
    state = tmp_path / "weekly"
    seed(state)

    def update(db, *_):
        with duckdb.connect(str(db)) as conn:
            conn.execute("UPDATE race_session SET result_count=2")
            conn.execute(
                "UPDATE race_result SET driver_number=4 WHERE driver_code='ABC'"
            )
            conn.execute(
                "INSERT INTO race_result (season, round_number, session_name, "
                "driver_code, constructor_name, grid_position,finish_position,points) "
                "VALUES (2025,1,'Race','DEF','Other Team',1,2,18)"
            )
        return 0

    run(state, "manual", datetime(2025, 2, 10, 6, tzinfo=EASTERN), refresh=update)
    seal(state)
    app, packed, _ = setup(tmp_path)
    store = tmp_path / "retained"
    before = fingerprint(state)
    plan = qualify(state, app, packed)
    assert plan["delivery"]["missing_features"] == ["2025-01-race"]
    with pytest.raises(ValueError):
        retain(state, store, plan, plan["approval_id"])
    folder = packed / "2025-01-race"
    folder.mkdir()
    for p in (packed / EVENT).glob("*.pack"):
        value = json.loads(gzip.decompress(p.read_bytes()))
        value.update(event_id=folder.name, race_digest="a" * 64)
        for k in ["driver_code", "code"]:
            if k in value:
                value[k] = "ABC"
        if "drivers" in value:
            value["drivers"] = ["ABC"]
            value["windows"][0]["ready"] = ["ABC"]
        write(folder / p.name.replace("NOR", "ABC"), value)
    report = qualify(state, app, packed)
    key = report["approval_id"]
    assert not report["delivery"]["missing_features"]
    with pytest.raises(ValueError):
        retain(state, store, report, "wrong")
    saved = retain(state, store, report, key)
    assert fingerprint(state) == before
    assert fingerprint(recover(store, key, tmp_path / "restored")) == before
    with pytest.raises(ValueError):
        recover(store, key, tmp_path / "restored")
    next_run = tmp_path / "next"
    now = datetime(2025, 2, 17, 6, tzinfo=EASTERN)
    with pytest.raises(ValueError, match="Incomplete refresh"):
        refresh_from(store, key, next_run, "0 11 * * 1,2", now, refresh=lambda *_: 2)
    assert not next_run.exists() and fingerprint(saved) == before
    assert refresh_from(store, key, next_run, "0 11 * * 1,2", now, refresh=lambda *_: 0)
    assert qualify(next_run, app, packed)["delivery"]["seasons"] == [2024, 2025]
    (saved / "warehouse.duckdb").write_bytes(b"tampered")
    with pytest.raises(ValueError):
        recover(store, key, tmp_path / "retry")
    assert not (tmp_path / "retry").exists()


def test_clean_runner_requires_pinned_input_and_vacant_data(tmp_path):
    from pipeline.v2.deployment_plan import fingerprint as detail_fingerprint
    from pipeline.v2.weekly_candidate import prepare_runner

    state = tmp_path / "weekly"
    seed(state)
    run(state, "manual", datetime(2025, 2, 10, 6, tzinfo=EASTERN), refresh=lambda *_: 0)
    seal(state)
    public = tmp_path / "public"
    public.mkdir()
    _, packed, _ = setup(tmp_path)
    expected, _ = detail_fingerprint(packed)
    with pytest.raises(ValueError, match="Unexpected approved"):
        prepare_runner(state, packed, "0" * 64, public)
    assert not (public / "data").exists()
    prepare_runner(state, packed, expected, public)
    assert sorted(p.name for p in (public / "data").iterdir()) == [
        "events.json",
        "manifest.json",
    ]
    with pytest.raises(FileExistsError):
        prepare_runner(state, packed, expected, public)
    (packed / "extra").write_bytes(b"unexpected")
    with pytest.raises(ValueError, match="Unexpected approved"):
        prepare_runner(state, packed, expected, public)
