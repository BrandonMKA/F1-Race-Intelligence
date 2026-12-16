import json
import sys
from types import SimpleNamespace

import pytest

from pipeline.v2.weekly_detail import select


def event(year, round_number):
    return dict(
        season=year,
        round_number=round_number,
        session_name="Race",
        event_id=f"{year}-{round_number:02d}-race",
        result_count=20,
        lap_count=1000,
        coverage={"lap_time_ms": 1000},
    )


def checkpoint(events):
    from pipeline.v2.capabilities import coverage_counts, window

    counts = coverage_counts(events)
    return dict(analytics=counts, inventory=counts, candidate_seasons=window(events))


def test_only_new_race():
    old = [event(2025, 1), event(2026, 1)]
    assert select(checkpoint(old), old + [event(2026, 2)]) == ["2026-02-race"]
    assert select(checkpoint(old), old) == []


def test_rotation():
    old = [event(2025, 1), event(2026, 1)]
    assert select(checkpoint(old), old + [event(2027, 1)]) == ["2027-01-race"]


def test_no_old_backfill():
    old = [event(2025, 1), event(2026, 1)]
    assert select(checkpoint(old), old + [event(2024, 1)]) == []


def test_history_loss_rejected():
    old = [event(2025, 1), event(2026, 1)]
    with pytest.raises(ValueError, match="regression"):
        select(checkpoint(old), old[1:])


def test_limit():
    old = [event(2026, 1)]
    with pytest.raises(ValueError, match="limit exceeded"):
        select(checkpoint(old), old + [event(2026, 2), event(2026, 3)])


def test_subprocess_isolated(monkeypatch, tmp_path):
    from pipeline.v2.weekly_detail import ROOT, download

    def run(command, **kwargs):
        assert kwargs["cwd"] == tmp_path
        assert kwargs["env"]["PYTHONPATH"] == str(ROOT)
        assert kwargs["check"] and kwargs["timeout"] == 100
        assert command[command.index("--event") + 1] == "2027-01-race"
        assert command[command.index("--start") + 1] == "2027"
        assert "--apply" in command

    monkeypatch.setattr("subprocess.run", run)
    download(tmp_path, "2027-01-race", 100)


@pytest.mark.parametrize("complete", [True, False])
def test_candidate_isolation(monkeypatch, tmp_path, complete):
    from pipeline.v2 import weekly_detail as detail
    from pipeline.v2.deployment_plan import fingerprint

    monkeypatch.setattr(detail, "ROOT", tmp_path)
    monkeypatch.setattr(
        detail.shutil, "disk_usage", lambda _: SimpleNamespace(free=30_000_000_000)
    )
    previous, state, packed, app = [
        tmp_path / name for name in ("previous", "state", "packed", "app")
    ]
    for path in (previous, state, packed, app):
        path.mkdir()
    current = packed / "2025-01-race"
    current.mkdir()
    (current / "original.pack").write_bytes(b"original")
    snapshot = state / "snapshots" / ("a" * 64)
    snapshot.mkdir(parents=True)
    (snapshot / "manifest.json").write_text(json.dumps({"snapshot_id": snapshot.name}))
    expired = packed / "2024-01-race"
    expired.mkdir()
    (expired / "old.pack").write_bytes(b"old")
    pin, files = fingerprint(packed)
    events = [event(2024, 1), event(2025, 1), event(2026, 2)]
    output = tmp_path / ".review" / "new"
    output.parent.mkdir()
    monkeypatch.setattr(
        detail,
        "inputs",
        lambda *_: (
            snapshot,
            events,
            {"2026-02-race": {"ABC"}},
            ["2026-02-race"],
            11,
            files,
        ),
    )

    modules = {
        "archive_audit": {
            "inspect_event": lambda *_: {"status": "checked" if complete else "partial"}
        },
        "rollback_drill": {"fingerprint": lambda _: {"state": "unchanged"}},
        "weekly_candidate": {
            "qualify": lambda *_: {"delivery": {"missing_features": []}}
        },
        "publish": {"verify": lambda _: 0},
    }
    for name, attrs in modules.items():
        monkeypatch.setitem(
            sys.modules, f"pipeline.v2.{name}", SimpleNamespace(**attrs)
        )

    def acquire(root, *_):
        (root / "frontend/telemetry-packed/new.pack").write_bytes(b"new")

    monkeypatch.setattr(detail, "download", acquire)
    preview = detail.execute(previous, state, packed, pin, output, app)
    assert preview["status"] == "preview"
    assert not output.exists()
    if complete:
        result = detail.execute(previous, state, packed, pin, output, app, apply=True)
        assert result["status"] == "qualified-local-candidate"
    else:
        with pytest.raises(ValueError, match="incomplete"):
            detail.execute(previous, state, packed, pin, output, app, apply=True)
        result = json.loads((output / "weekly-detail-report.json").read_text())
        assert result["status"] == "blocked"
    assert result["publication_authorized"] is False
    assert preview["omitted_detail_bytes"] == {"2024-01-race": 3}
    assert preview["retained_detail_bytes"] == 8
    assert (expired / "old.pack").read_bytes() == b"old"
    assert not (output / "frontend/telemetry-packed/2024-01-race").exists()
    assert (
        output / "frontend/telemetry-packed/2025-01-race/original.pack"
    ).read_bytes() == b"original"
    assert (output / "frontend/telemetry-packed/new.pack").exists()
