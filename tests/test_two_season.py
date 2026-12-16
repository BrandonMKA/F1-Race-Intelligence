import json

import pytest

from pipeline.v2.two_season import encode, sha, stage


def fixture(root, years):
    root.mkdir()
    (root / "assets").mkdir()
    (root / "assets/index.js").write_text("// fixture")
    (root / "index.html").write_text('<script src="./assets/index.js"></script>')
    data = root / "data"
    events = []
    for year, count in years:
        key = f"{year}-01-race"
        event = dict(
            event_id=key,
            season=year,
            round_number=1,
            session_name="Race",
            result_count=count,
            digest=key,
        )
        events.append(event)
        folder = data / "races" / key
        folder.mkdir(parents=True)
        (folder / "summary.json").write_bytes(encode({"event": event}))
        (folder / "laps.json").write_bytes(b"[]")
    (data / "events.json").write_bytes(encode(events))
    files = {
        p.relative_to(data).as_posix(): {
            "bytes": p.stat().st_size,
            "sha256": sha(p.read_bytes()),
        }
        for p in data.rglob("*.json")
    }
    identity = sha(encode(files))
    (data / "manifest.json").write_bytes(
        encode(
            dict(
                schema_version=1,
                snapshot_id=identity,
                files=files,
                race_count=len(events),
            )
        )
    )
    (root / "research-model.json").write_bytes(
        encode(
            dict(
                version=1,
                snapshot=identity,
                reports={e["event_id"]: {"digest": e["digest"]} for e in events},
            )
        )
    )


def test_preview_excludes_old_races(tmp_path):
    source = tmp_path / "source"
    fixture(source, [(2024, 1), (2025, 1), (2026, 1), (2027, 0)])
    out = tmp_path / "out"
    plan = stage(source, out)
    assert plan["seasons"] == [2025, 2026]
    assert plan["races"] == 2
    assert plan["excluded_races"] == 2
    assert not any("2024-" in name or "2027-" in name for name in plan["files"])
    assert not out.exists()
    assert stage(source, out) == plan


def test_rotation(tmp_path):
    source = tmp_path / "source"
    fixture(source, [(2025, 1), (2026, 1), (2027, 1)])
    plan = stage(source, tmp_path / "out")
    assert plan["seasons"] == [2026, 2027]
    assert not any("2025-" in name for name in plan["files"])


def test_stale_approval(tmp_path):
    source = tmp_path / "source"
    fixture(source, [(2025, 1), (2026, 1)])
    with pytest.raises(ValueError, match="Changed plan"):
        stage(source, tmp_path / "out", "wrong")


def test_bad_model(tmp_path):
    source = tmp_path / "source"
    fixture(source, [(2025, 1), (2026, 1)])
    path = source / "research-model.json"
    model = json.loads(path.read_bytes())
    model["reports"]["2026-01-race"]["digest"] = "wrong"
    path.write_bytes(encode(model))
    with pytest.raises(ValueError, match="digest mismatch"):
        stage(source, tmp_path / "out")


def test_stage_inventory(tmp_path, monkeypatch):
    import sys
    from types import SimpleNamespace

    # Isolate filesystem mechanics; the actual analytical audit is separate.
    monkeypatch.setitem(
        sys.modules,
        "pipeline.v2.archive_audit",
        SimpleNamespace(check_snapshot=lambda _: None),
    )
    source = tmp_path / "source"
    fixture(source, [(2024, 1), (2025, 1), (2026, 1)])
    out = tmp_path / "out"
    plan = stage(source, out)
    assert stage(source, out, plan["candidate_id"]) == plan
    assert not (out / "data/races/2024-01-race").exists()
    assert (source / "data/races/2024-01-race").exists()
    model = json.loads((out / "research-model.json").read_bytes())
    assert model["training_snapshot"] == plan["source_snapshot"]
    assert model["snapshot"] == plan["snapshot_id"]
    assert set(model["reports"]) == {"2025-01-race", "2026-01-race"}
