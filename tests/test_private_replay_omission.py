import json

import pytest
from test_compact_release_audit import candidate

from pipeline.v2.capabilities import delivery_bytes
from pipeline.v2.compact_release_audit import audit, report_id, sha


def test_explicit_private_replay_omission(tmp_path):
    root = tmp_path / "site"
    report = candidate(root)
    omitted = "2026-01-race"
    tracks = ["2025-01-race"]
    for name in ("circuit-0-NOR.pack", "circuit-manifest.pack"):
        key = f"telemetry-packed/{omitted}/{name}"
        (root / key).unlink()
        report["files"].pop(key)
    index = json.dumps(tracks).encode()
    (root / "track-index.json").write_bytes(index)
    report["files"]["track-index.json"] = {"bytes": len(index), "sha256": sha(index)}
    path = root / "data/manifest.json"
    original = path.read_bytes()
    old = delivery_bytes(
        report["snapshot_id"],
        "public",
        [2025, 2026],
        tracks + [omitted],
        tracks + [omitted],
        True,
    )
    new = delivery_bytes(
        report["snapshot_id"], "public", [2025, 2026], tracks, tracks + [omitted], True
    )
    assert original.endswith(old + b"}")
    path.write_bytes(original[: -len(old) - 1] + new + b"}")
    report["events"][omitted]["coordinate_partitions"] = 0
    report["missing_features"] = [omitted]
    report["omitted_replay"] = [omitted]
    report["bytes"] = sum(p.stat().st_size for p in root.rglob("*") if p.is_file())
    report["candidate_id"] = report_id(report)
    pin = report["candidate_id"]
    with pytest.raises(ValueError, match="Unapproved"):
        audit(root, report, pin)
    with pytest.raises(ValueError, match="Production"):
        audit(root, report, pin, production=True, allow_replay_omissions=[omitted])
    assert (
        audit(root, report, pin, allow_replay_omissions=[omitted])["compact_integrity"]
        == "pass"
    )
    (root / "track-index.json").write_text("[]")
    with pytest.raises(ValueError):
        audit(root, report, pin, allow_replay_omissions=[omitted])
