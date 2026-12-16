"""Focused offline tests; live warehouse and site verification are separate."""

import json

import pytest

from pipeline.v2 import retention_activation as a


def event(year, number=1):
    return {
        "event_id": f"{year}-{number:02d}-race",
        "season": year,
        "round_number": number,
        "session_name": "Race",
        "result_count": 20,
        "lap_count": 100,
        "coverage": {},
    }


def test_projection_excludes_only_expired_partitions():
    events = [event(year) for year in (2023, 2024, 2025, 2026)]
    files = {"events.json": {"bytes": 4, "sha256": "old"}}
    for row in events:
        for name in ("summary.json", "laps.json"):
            files[f"races/{row['event_id']}/{name}"] = {"bytes": 1, "sha256": name}
    manifest, payload, eligible = a.projection_manifest({"files": files}, events)
    assert eligible == {"2025-01-race", "2026-01-race"}
    assert json.loads(payload) == events[2:]
    assert len(manifest["files"]) == 5
    assert manifest["snapshot_id"] == a.sha(a.encode(manifest["files"]))
    assert manifest["public_release_authorized"] is False
    assert len(files) == 9


def test_model_retains_training_identity():
    full = {
        "version": 1,
        "snapshot": a.CORRECTED,
        "reports": {"2024-01-race": {}, "2025-01-race": {"value": 1}},
    }
    projected = a.projected_model(full, {"snapshot_id": a.PROJECTED}, {"2025-01-race"})
    assert projected["training_snapshot"] == a.CORRECTED
    assert projected["snapshot"] == a.PROJECTED
    assert projected["reports"] == {"2025-01-race": {"value": 1}}
    assert "training_snapshot" not in full
    with pytest.raises(ValueError, match="full-history"):
        a.projected_model(projected, {"snapshot_id": a.PROJECTED}, set())


def test_predecessors_protect_older_windows(tmp_path, monkeypatch):
    events = [event(year) for year in (2024, 2025, 2026)]

    def checked(path):
        previous = events[:2] if path.name == a.OLDER else events
        meta = {"snapshot_id": path.name, "generated_at": "2026-12-14T12:00:00+00:00"}
        return meta, previous, {}, {}, 0

    monkeypatch.setattr(a, "check_snapshot", checked)
    current = {"generated_at": "2026-12-15T12:00:00+00:00"}
    assert a.predecessor_windows(tmp_path, current, events) == [2024, 2025, 2026]
    with pytest.raises(ValueError, match="chronological"):
        a.predecessor_windows(
            tmp_path, {"generated_at": "2026-12-13T12:00:00+00:00"}, events
        )


def fake_state(folder, snapshot):
    folder.mkdir(parents=True)
    (folder / "data").mkdir()
    (folder / "data/manifest.json").write_text(json.dumps({"snapshot_id": snapshot}))
    (folder / "warehouse.duckdb").write_bytes(snapshot.encode())
    for name in ("latest.json", "operations.json", "research-model.json"):
        key = "snapshot" if name == "research-model.json" else "snapshot_id"
        (folder / name).write_text(json.dumps({key: snapshot, "outcome": "success"}))


def test_independent_previous_state_restore(tmp_path, monkeypatch):
    previous = tmp_path / "previous"
    fake_state(previous, a.PRIOR)
    journal = tmp_path / a.TRANSACTION
    journal.mkdir(parents=True)
    trees = {"state": a.cs.inventory(previous)}
    asset = journal / "previous.zip"
    a.cs.pack({"state": previous}, asset, trees)
    record = {
        "plan": {"previous_state": a.folder_signatures(previous)},
        "archive_inventory": a.cs.digest(trees),
        "archive_sha256": a.cs.sha(asset),
    }
    monkeypatch.setattr(
        a, "check_snapshot", lambda path: (a.read(path / "manifest.json"),)
    )
    with a.restored_previous(tmp_path, record) as restored:
        assert a.folder_signatures(restored) == record["plan"]["previous_state"]
        assert restored != previous
    asset.write_bytes(asset.read_bytes() + b"corruption")
    with (
        pytest.raises(ValueError, match="archive changed"),
        a.restored_previous(tmp_path, record),
    ):
        pytest.fail("Corrupt archive was accepted")


def test_restore_rejects_new_work(tmp_path, monkeypatch):
    before = {key: {"bytes": 1} for key in a.TARGETS}
    after = {key: {"bytes": 2} for key in a.TARGETS}
    actual = dict(before)
    actual["data"] = after["data"]
    actual["latest.json"] = None
    monkeypatch.setattr(a, "state_signatures", lambda root: actual)
    record = {"plan": {"previous_state": before}, "next_state": after}
    a.verify_swappable(tmp_path, record)
    actual["warehouse.duckdb"] = {"bytes": 3}
    with pytest.raises(ValueError, match="New local changes"):
        a.verify_swappable(tmp_path, record)


def test_reviewed_prior_export_only_accepts_exact_session_annotations(
    tmp_path, monkeypatch
):
    from pipeline.v2.reviewed_sessions import REVIEWED

    events = []
    files = {}
    corrected = {}
    for digest, rule in REVIEWED.items():
        key = f"2026-{rule[0]:02d}-race"
        event = {"event_id": key, "digest": digest}
        events.append(event)
        name = f"races/{key}/summary.json"
        target = tmp_path / name
        target.parent.mkdir(parents=True)
        summary = {"event": event, "results": [{"driver_number": 1}]}
        raw = a.encode(summary)
        target.write_bytes(raw)
        files[name] = {"bytes": len(raw), "sha256": a.sha(raw)}
        changed = dict(summary, event=dict(event, entry_session_key=rule[6]))
        raw = a.encode(changed)
        corrected[name] = {"bytes": len(raw), "sha256": a.sha(raw)}
        lap_name = f"races/{key}/laps.json"
        corrected[lap_name] = files[lap_name] = {"bytes": 2, "sha256": a.sha(b"[]")}
    raw = a.encode(events)
    files["events.json"] = {"bytes": len(raw), "sha256": a.sha(raw)}
    updated = [dict(e, entry_session_key=REVIEWED[e["digest"]][6]) for e in events]
    raw = a.encode(updated)
    corrected["events.json"] = {"bytes": len(raw), "sha256": a.sha(raw)}
    monkeypatch.setattr(
        a,
        "check_snapshot",
        lambda path: ({"snapshot_id": a.PRIOR, "files": files}, events),
    )
    meta = {"snapshot_id": a.sha(a.encode(corrected)), "files": corrected}
    assert len(a.reviewed_prior_annotations(tmp_path, meta)) == len(events)
    corrected[lap_name] = {"bytes": 2, "sha256": "changed"}
    meta["snapshot_id"] = a.sha(a.encode(corrected))
    with pytest.raises(ValueError, match="unreviewed differences"):
        a.reviewed_prior_annotations(tmp_path, meta)
