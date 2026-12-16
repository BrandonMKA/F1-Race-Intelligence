import json
from datetime import datetime, timezone

from pipeline.v2 import full_circuit as c


def test_recovery_uses_original_clock_and_bytes(tmp_path, monkeypatch):
    event = {"event_id": "2025-14-race", "digest": "test"}
    start = datetime(2025, 1, 1, tzinfo=timezone.utc).isoformat()
    base = dict(
        schema_version=1,
        event_id=event["event_id"],
        race_digest="test",
        session_key=1,
        start=start,
    )
    source = tmp_path / "active"
    source.mkdir()
    candidate = tmp_path / "candidate"
    folder = candidate / event["event_id"]
    folder.mkdir(parents=True)
    manifest = dict(
        base, duration=20, window=300, windows=[dict(index=0, offset=0, duration=20)]
    )
    (source / "circuit-manifest.pack").write_bytes(c.packed(manifest))
    original = c.packed(
        c.partition(
            dict(base, code="ANT", driver_number=12, index=0, offset=0, duration=20),
            [{"t": 1, "x": 2, "y": 3}],
        )
    )
    name = "circuit-0-ANT.pack"
    (source / name).write_bytes(original)
    (folder / name).write_bytes(b"stale candidate")
    monkeypatch.setattr(
        c.t,
        "discover",
        lambda e, r, h: (
            1,
            r["driver_number"],
            {1: {"date_start": start, "lap_duration": 25}},
        ),
    )
    calls = []

    def http(url, filters):
        calls.append(filters["driver_number"])
        return []

    results = [
        {"driver_code": "ANT", "driver_number": 12},
        {"driver_code": "NOR", "driver_number": 4},
    ]
    assert c.acquire(event, results, http, candidate, 1000000, reference=source)
    assert calls == [4]
    assert (source / name).read_bytes() == original
    assert (folder / name).read_bytes() == original
    value = json.loads(
        c.gzip.decompress((folder / "circuit-manifest.pack").read_bytes())
    )
    assert value["duration"] == 20
    assert value["windows"][0]["ready"] == ["ANT"]
    assert value["windows"][0]["empty"] == ["NOR"]


def test_invalid_reference_fails_closed(tmp_path):
    import pytest

    source = tmp_path / "source"
    source.mkdir()
    (source / "circuit-0-ANT.pack").write_bytes(b"bad")
    with pytest.raises(ValueError, match="lack a reference manifest"):
        c.reference_timeline({"event_id": "race", "digest": "test"}, source, 1)
