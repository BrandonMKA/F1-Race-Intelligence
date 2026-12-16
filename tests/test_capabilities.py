import gzip
import hashlib
import json
import shutil

import pytest
from test_static_delivery import EVENT, setup, write

from pipeline.v2.capabilities import check_history, public_events, window
from pipeline.v2.publish import analytics, coverage
from pipeline.v2.static_delivery import stage


def race(year):
    return dict(
        season=year,
        round_number=1,
        event_id=f"{year}-01-race",
        result_count=1,
        session_name="Race",
        lap_count=0,
        coverage=coverage([]),
        digest="test-digest",
    )


def test_calendar_gap_offseason_and_first_result():
    future = dict(race(2027), result_count=0)
    events = [race(2024), future, race(2026)]
    assert window(events) == [2025, 2026]
    assert public_events(events) == [EVENT]
    future["result_count"] = 1
    assert public_events(events) == [EVENT, "2027-01-race"]
    with pytest.raises(ValueError):
        window([dict(future, season=2029)])


@pytest.mark.parametrize(
    "key", ["sector_1_ms", "position", "compound", "pit_out", "laps"]
)
def test_analytics_regression(key):
    with pytest.raises(ValueError, match="regression"):
        check_history({EVENT: {key: 1}}, {EVENT: {key: 0}})


def snapshot(build, years):
    data = build / "data"
    events = [race(year) for year in years]
    for event in events:
        folder = data / "races" / event["event_id"]
        folder.mkdir(exist_ok=True)
        (folder / "laps.json").write_text("[]")
        result = dict(
            driver_code="NOR",
            driver_number=4,
            constructor_name=None,
            grid_position=1,
            finish_position=1,
        )
        (folder / "summary.json").write_text(
            json.dumps(
                dict(event=event, results=[result], analytics=analytics([result], []))
            )
        )
    (data / "events.json").write_text(json.dumps(events))
    files = {
        p.relative_to(data).as_posix(): dict(
            bytes=p.stat().st_size, sha256=hashlib.sha256(p.read_bytes()).hexdigest()
        )
        for p in data.rglob("*.json")
        if p.name != "manifest.json"
    }
    encoded = json.dumps(files, sort_keys=True, separators=(",", ":")).encode()
    manifest = dict(
        schema_version=1,
        files=files,
        race_count=len(events),
        snapshot_id=hashlib.sha256(encoded).hexdigest(),
    )
    (data / "manifest.json").write_text(json.dumps(manifest))


def test_rotation_preserves_results_and_approved_state(tmp_path):
    build, packed, out = setup(tmp_path)
    snapshot(build, [2025, 2026])
    previous = shutil.copytree(build / "data", tmp_path / "previous")
    snapshot(build, [2025, 2026, 2027])
    for year in [2025, 2027]:
        key = race(year)["event_id"]
        (packed / key).mkdir()
        for source in (packed / EVENT).glob("*.pack"):
            record = json.loads(gzip.decompress(source.read_bytes()))
            write(packed / key / source.name, dict(record, event_id=key))

    def candidate(**kwargs):
        return stage(
            build,
            packed,
            out,
            [],
            1_000_000,
            profile="public",
            previous=previous,
            **kwargs,
        )

    preview = candidate()
    assert preview["seasons"] == [2026, 2027]
    with pytest.raises(ValueError, match="approval"):
        candidate(apply=True, approved="wrong")
    assert not out.exists()
    assert candidate(apply=True, approved=preview["candidate_id"]) == preview
    assert (
        sum(p.stat().st_size for p in out.rglob("*") if p.is_file()) == preview["bytes"]
    )
    assert (packed / "2025-01-race/NOR-1.pack").exists()
    assert not (out / "telemetry-packed/2025-01-race").exists()
    assert (out / "data/races/2025-01-race/summary.json").is_file()
    delivery = json.loads((out / "data/manifest.json").read_bytes())["delivery"]
    assert delivery["telemetry"] == delivery["replay"] == [EVENT, "2027-01-race"]
    assert "delivery" not in json.loads((previous / "manifest.json").read_bytes())


def test_missing_data_blocks_apply(tmp_path):
    build, packed, out = setup(tmp_path)
    snapshot(build, [2025, 2026])
    args = dict(profile="public", previous=build / "data")
    plan = stage(build, packed, out, [], 1_000_000, **args)
    assert plan["missing_features"] == ["2025-01-race"]
    with pytest.raises(ValueError, match="Incomplete"):
        stage(
            build,
            packed,
            out,
            [],
            1_000_000,
            True,
            approved=plan["candidate_id"],
            **args,
        )
    assert not out.exists()


def test_ingestion_through_snapshot_to_private_delivery(tmp_path):
    from test_warehouse import fixture

    from pipeline.v2.ingest import refresh
    from pipeline.v2.publish import build
    from pipeline.v2.warehouse import open_warehouse

    base, packed, out = setup(tmp_path)
    db = tmp_path / "warehouse.duckdb"
    with open_warehouse(db) as conn:
        assert refresh(conn, 2026, [1], fetch=fixture) == {1: "inserted"}
    published = build(db, tmp_path / "snapshots")
    shutil.copytree(published["path"], base / "data", dirs_exist_ok=True)
    event = json.loads((base / "data/events.json").read_bytes())[0]
    for path in list((packed / EVENT).glob("*.pack")):
        record = json.loads(gzip.decompress(path.read_bytes()))
        record["race_digest"] = event["digest"]
        if "driver_number" in record:
            record["driver_number"] = 44
        if "driver_code" in record:
            record["driver_code"] = "ABC"
        if "code" in record:
            record["code"] = "ABC"
        if "drivers" in record:
            record["drivers"] = ["ABC"]
            record["windows"][0]["ready"] = ["ABC"]
        write(path.rename(path.with_name(path.name.replace("NOR", "ABC"))), record)
    kwargs = dict(profile="public", previous=base / "data")
    model = base / "research-model.json"
    model.write_text('{"snapshot":"stale"}')
    with pytest.raises(ValueError, match="model"):
        stage(base, packed, out, [], 1_000_000, **kwargs)
    snapshot_id = json.loads((base / "data/manifest.json").read_bytes())["snapshot_id"]
    model.write_text(json.dumps({"snapshot": snapshot_id}))
    plan = stage(base, packed, out, [], 1_000_000, **kwargs)
    stage(
        base, packed, out, [], 1_000_000, True, approved=plan["candidate_id"], **kwargs
    )
    assert json.loads((out / "telemetry-index.json").read_bytes()) == [EVENT]
    assert (out / "telemetry-packed" / EVENT / "ABC-1.pack").exists()


def test_compact_qualification_audits_exact_output(tmp_path):
    from pipeline.v2.compact_release_audit import audit
    from pipeline.v2.weekly_candidate import compact_review

    build, packed, output = setup(tmp_path)
    snapshot(build, [2026])
    previous = shutil.copytree(build / "data", tmp_path / "prior")
    plan = compact_review(build, packed, previous, output)
    assert json.loads((output / "delivery.json").read_bytes()) == plan
    verified = json.loads((output / "audit.json").read_bytes())
    assert verified["compact_integrity"] == "pass"
    assert not verified["publication_authorized"]
    with pytest.raises(ValueError, match="new compact"):
        compact_review(build, packed, previous, output)
    (output / "site/index.html").write_text("tampered")
    with pytest.raises(ValueError):
        audit(output / "site", plan, plan["candidate_id"])


def test_missing_recordings_never_expose_site(tmp_path):
    from pipeline.v2.weekly_candidate import compact_review

    build, packed, output = setup(tmp_path)
    snapshot(build, [2025, 2026])
    previous = shutil.copytree(build / "data", tmp_path / "prior")
    with pytest.raises(ValueError, match="Incomplete compact"):
        compact_review(build, packed, previous, output)
    assert not (output / "site").exists()
