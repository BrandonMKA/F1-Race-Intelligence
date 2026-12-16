import gzip
import json
from datetime import datetime

import pytest

from pipeline.v2.archive_audit import duplicates, inspect_event
from pipeline.v2.full_telemetry import compact
from pipeline.v2.operations import EASTERN, should_run
from pipeline.v2.packed_telemetry import pack
from pipeline.v2.weekly_gate import compare, restore


def test_dst_and_recovery():
    winter = datetime(2026, 12, 14, 6, tzinfo=EASTERN)
    summer = datetime(2026, 7, 6, 6, tzinfo=EASTERN)
    retry = datetime(2026, 7, 7, 6, tzinfo=EASTERN)
    assert should_run("0 11 * * 1,2", winter, {})
    assert not should_run("0 10 * * 1,2", winter, {})
    assert should_run("0 10 * * 1,2", summer, {})
    assert not should_run("0 11 * * 1,2", summer, {})
    assert should_run("0 10 * * 1,2", retry, {})
    assert not should_run("0 10 * * 1,2", retry, {"last_success_week": "2026-07-06"})


def test_bootstrap_requires_empty_explicit_start(tmp_path):
    with pytest.raises(FileNotFoundError):
        restore(tmp_path)
    restore(tmp_path, bootstrap=True)
    (tmp_path / "warehouse.duckdb").write_bytes(b"partial")
    with pytest.raises(FileNotFoundError):
        restore(tmp_path, bootstrap=True)


@pytest.mark.parametrize(
    "candidate", [{}, {"a": [1, 5, 4]}, {"a": [2, 4, 4]}, {"a": [2, 5, 3]}]
)
def test_regression(candidate):
    with pytest.raises(ValueError, match="regression"):
        compare({"a": [2, 5, 4]}, candidate)
    compare({"a": [2, 5, 4]}, {"a": [2, 5, 5], "b": [1, 2, 1]})


def test_duplicate_inventory_keeps_distinct_content_and_hardlinks(tmp_path):
    (tmp_path / "a").write_bytes(b"1")
    (tmp_path / "b").write_bytes(b"1")
    (tmp_path / "c").write_bytes(b"2")
    (tmp_path / "d").hardlink_to(tmp_path / "a")
    groups = duplicates([tmp_path])
    assert len(groups) == 1 and len(groups[0]["paths"]) == 2
    assert len(list(tmp_path.iterdir())) == 4


def test_packed_audit(tmp_path):
    key = "2026-01-race"
    event = {"event_id": key, "digest": "test"}
    packed = tmp_path / "packed"
    raw = tmp_path / "raw"
    folder = packed / key

    def audit():
        return inspect_event(event, {"ABC"}, packed, raw)

    assert audit()["status"] == "absent"
    folder.mkdir(parents=True)
    (raw / key).mkdir(parents=True)
    meta = dict(schema_version=1, event_id=key, race_digest="test", session_key=3)
    driver = dict(meta, driver_code="ABC")
    samples = [
        dict(t=i / 10, speed=speed, throttle=90, brake=0, n_gear=3, rpm=1000)
        for i, speed in enumerate([90, 110, 100])
    ]
    source = dict(driver, lap=1, samples=samples)

    def write(path, value):
        path.write_bytes(gzip.compress(json.dumps(value).encode()))

    write(raw / key / "ABC-1.json.gz", source)
    trace = folder / "ABC-1.pack"
    trace.write_bytes(pack(dict(source, display_bin_hz=2, samples=compact(samples, 2))))
    assert audit()["unlisted"] == 1
    (folder / "ABC-availability.json").write_text(
        json.dumps(dict(driver, eligible=[1], recorded=[1]))
    )
    window = dict(index=0, duration=20, offset=0)
    write(
        folder / "circuit-manifest.pack",
        dict(
            meta,
            drivers=["ABC"],
            duration=20,
            window=20,
            windows=[dict(window, ready=["ABC"], failed={}, empty=[])],
        ),
    )
    write(
        folder / "circuit-0-ABC.pack",
        dict(meta, **window, code="ABC", columns=dict(t=[1], x=[2], y=[3])),
    )
    result = audit()
    assert result["status"] == "checked" and result["peak_loss"] == 10
    partial = inspect_event(event, {"ABC", "XYZ"}, packed, raw)
    assert partial["status"] == "partial" and partial["windows"] == 0
    assert partial["validated_partitions"] == 1
    trace.write_bytes(b"corrupted")
    assert audit()["status"] == "partial"
    assert audit()["verified"] == 0
    assert trace.read_bytes() == b"corrupted"


def test_unchanged_snapshot_records_new_check(tmp_path):
    from pipeline.v2.operations import read_state, run

    def publish(*_):
        return {"path": "unchanged", "bytes": 1, "races": 1}

    for day in (7, 14):
        now = datetime(2026, 12, day, 6, tzinfo=EASTERN)
        run(tmp_path, "manual", now, refresh=lambda *_: 0, publish=publish)
    state = read_state(tmp_path / "operations.json")
    assert state["snapshot_changed"] is False
    assert state["last_snapshot_change"].startswith("2026-12-07")
    assert state["last_success"].startswith("2026-12-14")
