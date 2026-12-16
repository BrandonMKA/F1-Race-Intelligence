import hashlib
import json

from pipeline.v2.release_audit import inspect_build


def fixture(root):
    (root / "data").mkdir()
    (root / "assets").mkdir()
    (root / "assets/app.js").write_text("export {};")
    (root / "index.html").write_text('<script src="./assets/app.js"></script>')
    (root / "data/races/2026-01-race").mkdir(parents=True)
    partitions = {
        "events.json": b'[{"event_id":"2026-01-race"}]',
        "races/2026-01-race/summary.json": b"{}",
        "races/2026-01-race/laps.json": b"[]",
    }
    files = {}
    for name, data in partitions.items():
        (root / "data" / name).write_bytes(data)
        files[name] = {"bytes": len(data), "sha256": hashlib.sha256(data).hexdigest()}
    encoded = json.dumps(files, sort_keys=True, separators=(",", ":")).encode()
    manifest = {
        "files": files,
        "snapshot_id": hashlib.sha256(encoded).hexdigest(),
        "schema_version": 1,
        "race_count": 1,
        "public_release_authorized": False,
    }
    (root / "data/manifest.json").write_text(json.dumps(manifest))


def status(report, name):
    return next(row["status"] for row in report["checks"] if row["check"] == name)


def test_valid_review_build_is_not_public_release(tmp_path):
    fixture(tmp_path)
    report = inspect_build(tmp_path)
    assert status(report, "snapshot_integrity") == "pass"
    assert status(report, "relative_entry_assets") == "pass"
    assert status(report, "snapshot_authorization_flag") == "blocked"
    assert not report["release_ready"]


def test_tampered_snapshot(tmp_path):
    fixture(tmp_path)
    path = tmp_path / "data/events.json"
    path.write_bytes(path.read_bytes().replace(b"2026", b"2025"))
    assert status(inspect_build(tmp_path), "snapshot_integrity") == "blocked"


def test_private_and_unexpected_files(tmp_path):
    fixture(tmp_path)
    (tmp_path / ".env").write_text("example")
    (tmp_path / "telemetry-packed").mkdir()
    assert status(inspect_build(tmp_path), "build_inventory") == "blocked"


def test_symlink_and_missing_asset(tmp_path):
    fixture(tmp_path)
    (tmp_path / "assets/app.js").unlink()
    assert status(inspect_build(tmp_path), "relative_entry_assets") == "blocked"
    (tmp_path / "assets/app.js").symlink_to(tmp_path / "index.html")
    assert status(inspect_build(tmp_path), "build_inventory") == "blocked"


def test_missing_build(tmp_path):
    assert status(inspect_build(tmp_path / "missing"), "build_inventory") == "blocked"


def test_hard_budget_and_missing_partition(tmp_path):
    fixture(tmp_path)
    (tmp_path / "data/races/2026-01-race/laps.json").unlink()
    with (tmp_path / "assets/oversize.js").open("wb") as stream:
        stream.truncate(500_000_000)
    report = inspect_build(tmp_path)
    assert status(report, "build_budget") == "blocked"
    assert status(report, "snapshot_integrity") == "blocked"
