import gzip
import json

import pytest

from pipeline.v2.capabilities import delivery_bytes
from pipeline.v2.compact_release_audit import audit, report_id, sha


def candidate(root):
    root.mkdir()
    files = {}
    base = {}
    parts = {}
    events = []
    for year in (2024, 2025, 2026):
        key = f"{year}-01-race"
        events.append(
            dict(
                season=year,
                round_number=1,
                session_name="Race",
                event_id=key,
                result_count=1,
            )
        )
        parts[f"races/{key}/summary.json"] = b"{}"
        parts[f"races/{key}/laps.json"] = b"[]"
    parts["events.json"] = json.dumps(events).encode()
    declared = {k: {"bytes": len(v), "sha256": sha(v)} for k, v in parts.items()}
    snapshot = sha(json.dumps(declared, sort_keys=True, separators=(",", ":")).encode())
    eligible = [e["event_id"] for e in events[1:]]

    def write(name, raw, generated=False):
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(raw)
        if generated:
            files[name] = {"bytes": len(raw), "sha256": sha(raw)}
        else:
            base[name] = sha(raw)

    for name, raw in parts.items():
        if name.endswith("/laps.json"):
            write("data/" + name.replace(".json", ".bin"), gzip.compress(raw), True)
        else:
            write("data/" + name, raw)
    write("index.html", b'<script src="./assets/app.js"></script>')
    write("assets/app.js", b"export {};")
    manifest = json.dumps(
        dict(
            schema_version=1,
            snapshot_id=snapshot,
            files=declared,
            race_count=3,
            public_release_authorized=False,
        )
    ).encode()
    extra = delivery_bytes(snapshot, "public", [2025, 2026], eligible, eligible, True)
    write("data/manifest.json", manifest[:-1] + extra + b"}")
    base["data/manifest.json"] = sha(manifest)
    for index in ("track-index.json", "telemetry-index.json"):
        write(index, json.dumps(eligible).encode(), True)
    for event in eligible:
        prefix = f"telemetry-packed/{event}/"
        for name in ("NOR-1.pack", "circuit-0-NOR.pack", "circuit-manifest.pack"):
            write(prefix + name, gzip.compress(b"{}"), True)
        write(
            prefix + "NOR-availability.json",
            json.dumps(dict(event_id=event, driver_code="NOR", eligible=[1])).encode(),
            True,
        )
    report = dict(
        profile="public",
        compact=True,
        private_review_only=True,
        publication_authorized=False,
        missing_features=[],
        previous_snapshot="a" * 64,
        snapshot_id=snapshot,
        seasons=[2025, 2026],
        roster_gaps={},
        events={
            key: {"telemetry_laps": 1, "coordinate_partitions": 1} for key in eligible
        },
        files=files,
        bytes=sum(p.stat().st_size for p in root.rglob("*") if p.is_file()),
        base_sha256=sha(json.dumps(base, sort_keys=True).encode()),
    )
    report["candidate_id"] = report_id(report)
    return report


def test_compact_review(tmp_path):
    root = tmp_path / "site"
    report = candidate(root)
    result = audit(root, report, report["candidate_id"])
    assert result["compact_integrity"] == "pass"
    assert result["historical_races"] == 3
    assert result["advanced_races"] == 2
    assert not result["release_ready"]


@pytest.mark.parametrize("change", ["pin", "tamper", "extra", "symlink", "older"])
def test_reject(tmp_path, change):
    root = tmp_path / "site"
    report = candidate(root)
    pin = report["candidate_id"]
    if change == "pin":
        pin = "b" * 64
    elif change == "tamper":
        path = root / "data/races/2024-01-race/laps.bin"
        path.write_bytes(gzip.compress(b"[1]"))
    elif change == "extra":
        (root / "private.txt").write_text("x")
    elif change == "symlink":
        (root / "link").symlink_to(root / "index.html")
    elif change == "older":
        report["seasons"] = [2024, 2025]
        report["candidate_id"] = pin = report_id(report)
    with pytest.raises(ValueError):
        audit(root, report, pin)


def test_resealed_invalid_laps(tmp_path):
    root = tmp_path / "site"
    report = candidate(root)
    name = "data/races/2024-01-race/laps.bin"
    raw = gzip.compress(b"[1]")
    report["bytes"] += len(raw) - report["files"][name]["bytes"]
    report["files"][name] = {"bytes": len(raw), "sha256": sha(raw)}
    (root / name).write_bytes(raw)
    report["candidate_id"] = report_id(report)
    with pytest.raises(ValueError, match="Decoded lap (checksum|size)"):
        audit(root, report, report["candidate_id"])


def test_actual_stager(tmp_path):
    pytest.importorskip("duckdb")
    from test_capabilities import snapshot
    from test_static_delivery import setup

    from pipeline.v2.static_delivery import stage

    build, packed, out = setup(tmp_path)
    snapshot(build, [2026])
    previous = build / "data"
    kwargs = dict(profile="public", previous=previous)
    report = stage(build, packed, out, [], 1_000_000, **kwargs)
    staged = stage(
        build,
        packed,
        out,
        [],
        1_000_000,
        apply=True,
        approved=report["candidate_id"],
        **kwargs,
    )
    assert audit(out, staged, report["candidate_id"])["compact_integrity"] == "pass"


def test_release_audit_cli_keeps_publication_blocked(tmp_path, monkeypatch, capsys):
    from pipeline.v2.release_audit import main

    root = tmp_path / "site"
    report = candidate(root)
    path = tmp_path / "stage.json"
    path.write_text(
        json.dumps(report) + "\nPrivate review only. No publication authorization.\n"
    )
    args = [
        "release_audit",
        "--build",
        str(root),
        "--delivery-report",
        str(path),
        "--candidate-id",
        report["candidate_id"],
    ]
    monkeypatch.setattr("sys.argv", args)
    assert main() == 1
    assert json.loads(capsys.readouterr().out)["release_ready"] is False
    monkeypatch.setattr("sys.argv", args + ["--report-only"])
    assert main() == 0
    assert json.loads(capsys.readouterr().out)["compact_integrity"] == "pass"
