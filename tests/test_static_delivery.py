import gzip
import hashlib
import json

import pytest
from test_release_audit import fixture

from pipeline.v2.static_delivery import stage

EVENT = "2026-01-race"


def setup(root):
    build = root / "build"
    build.mkdir()
    fixture(build)
    summary = build / f"data/races/{EVENT}/summary.json"
    event = {"event_id": EVENT, "digest": "test-digest"}
    summary.write_text(
        json.dumps(
            {"event": event, "results": [{"driver_code": "NOR", "driver_number": 4}]}
        )
    )
    path = build / "data/manifest.json"
    manifest = json.loads(path.read_text())
    data = summary.read_bytes()
    manifest["files"][f"races/{EVENT}/summary.json"] = {
        "bytes": len(data),
        "sha256": hashlib.sha256(data).hexdigest(),
    }
    encoded = json.dumps(manifest["files"], sort_keys=True, separators=(",", ":"))
    manifest["snapshot_id"] = hashlib.sha256(encoded.encode()).hexdigest()
    path.write_text(json.dumps(manifest))
    packed = root / "packed"
    folder = packed / EVENT
    folder.mkdir(parents=True)
    identity = dict(
        schema_version=1, event_id=EVENT, race_digest=event["digest"], session_key=7
    )
    trace = dict(
        identity,
        driver_code="NOR",
        driver_number=4,
        lap=1,
        duration=90,
        source="OpenF1 car_data",
        encoding="columns-v1",
        columns={
            "t": [0, 1],
            "speed": [100, 110],
            "throttle": [90, 90],
            "brake": [0, 0],
            "n_gear": [3, 3],
            "rpm": [9000, 9100],
        },
    )
    write(folder / "NOR-1.pack", trace)
    base = dict(identity, start="2026-01-01T12:00:00+00:00")
    write(
        folder / "circuit-manifest.pack",
        dict(
            base,
            duration=90,
            window=300,
            bounds=[1, 2, 3, 4],
            drivers=["NOR"],
            errors={},
            windows=[
                dict(index=0, offset=0, duration=90, ready=["NOR"], empty=[], failed={})
            ],
        ),
    )
    write(
        folder / "circuit-0-NOR.pack",
        dict(
            base,
            code="NOR",
            driver_number=4,
            index=0,
            offset=0,
            duration=90,
            columns={"t": [0, 1], "x": [1, 3], "y": [2, 4]},
        ),
    )
    return build, packed, root / "review"


def write(path, value):
    path.write_bytes(gzip.compress(json.dumps(value).encode()))


def test_preview_and_stage(tmp_path):
    build, packed, out = setup(tmp_path)
    report = stage(build, packed, out, [EVENT], 1_000_000)
    assert not out.exists()
    assert report["events"][EVENT] == {"telemetry_laps": 1, "coordinate_partitions": 1}
    assert stage(build, packed, out, [EVENT], 1_000_000, True) == report
    assert json.loads((out / "track-index.json").read_text()) == [EVENT]
    assert json.loads((out / "telemetry-index.json").read_text()) == [EVENT]
    availability = out / f"telemetry-packed/{EVENT}/NOR-availability.json"
    assert json.loads(availability.read_text())["eligible"] == [1]
    assert not (build / "telemetry-packed").exists()
    with pytest.raises(ValueError, match="already exists"):
        stage(build, packed, out, [EVENT], 1_000_000, True)


def test_stale_trace(tmp_path):
    build, packed, out = setup(tmp_path)
    path = packed / EVENT / "NOR-1.pack"
    value = json.loads(gzip.decompress(path.read_bytes()))
    value["race_digest"] = "stale"
    write(path, value)
    with pytest.raises(ValueError, match="Stale"):
        stage(build, packed, out, [EVENT], 1_000_000, True)
    assert not out.exists()


def test_missing_partition(tmp_path):
    build, packed, out = setup(tmp_path)
    (packed / EVENT / "circuit-0-NOR.pack").unlink()
    with pytest.raises(ValueError, match="Missing"):
        stage(build, packed, out, [EVENT], 1_000_000, True)
    assert not out.exists()


def test_budget_and_symlink(tmp_path):
    build, packed, out = setup(tmp_path)
    with pytest.raises(ValueError, match="budget"):
        stage(build, packed, out, [EVENT], 1, True)
    assert not out.exists()
    path = packed / EVENT / "NOR-1.pack"
    target = packed / "outside.pack"
    path.rename(target)
    path.symlink_to(target)
    with pytest.raises(ValueError, match="Unsafe"):
        stage(build, packed, out, [EVENT], 1_000_000, True)
    assert not out.exists()
