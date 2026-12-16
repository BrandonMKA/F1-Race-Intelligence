from pathlib import Path

import pytest

from pipeline.v2 import expired_retention as e


@pytest.fixture
def repo(tmp_path, monkeypatch):
    for folder in (".review", "local-data", *e.BASES):
        (tmp_path / folder).mkdir(parents=True, exist_ok=True)
    (tmp_path / "local-data/.performance-acquisition.lock").touch()
    for event in ("2023-01-race", "2025-01-race", "2026-01-race", "2022-99-race"):
        for base in e.BASES:
            path = tmp_path / base / event
            path.mkdir()
            (path / "ABC-1.pack").write_bytes(b"measurement")
    history = {
        "current": "a" * 64,
        "historical_events": ["2023-01-race", "2025-01-race"],
    }
    monkeypatch.setattr(e, "gate", lambda *_: (history, [2025, 2026], "b" * 64))
    monkeypatch.setattr(e, "untracked", lambda *_: None)
    return tmp_path


def test_exact_expiry(repo):
    plan = e.plan(repo, "site", "report")
    assert len(plan["entries"]) == 2
    assert plan["bytes"] == 22
    assert all("2023-01-race" in row["directory"] for row in plan["entries"])
    assert e.plan(repo, "site", "report") == plan


def test_quarantine_restore(repo):
    plan = e.plan(repo, "site", "report")
    key = plan["approval_id"]
    result = e.quarantine(repo, key, "site", "report", offline=True)
    assert result["recovered_bytes"] == 0
    assert not (repo / plan["entries"][0]["directory"]).exists()
    assert e.restore(repo, key, offline=True)["restored_directories"] == 2
    assert e.plan(repo, "site", "report") == plan


def test_purge_exact(repo):
    plan = e.plan(repo, "site", "report")
    key = plan["approval_id"]
    e.quarantine(repo, key, "site", "report", offline=True)
    assert e.purge(repo, key, offline=True)["recovered_bytes"] == 22
    assert (repo / e.BASES[0] / "2025-01-race/ABC-1.pack").exists()
    assert (repo / e.BASES[0] / "2022-99-race/ABC-1.pack").exists()
    assert (repo / ".review" / f"expired-{key}" / "plan.json").exists()


def test_changed_plan_and_offline(repo):
    key = e.plan(repo, "site", "report")["approval_id"]
    with pytest.raises(ValueError, match="offline"):
        e.quarantine(repo, key, "site", "report")
    (repo / e.BASES[0] / "2023-01-race/ABC-1.pack").write_bytes(b"changed")
    with pytest.raises(ValueError, match="changed plan"):
        e.quarantine(repo, key, "site", "report", offline=True)


def test_symlink_rejected(repo):
    path = repo / e.BASES[0] / "2023-01-race/link"
    path.symlink_to(Path("/tmp"))
    with pytest.raises(ValueError, match="Unsafe measurement"):
        e.plan(repo, "site", "report")


def test_purge_changed_quarantine(repo):
    key = e.plan(repo, "site", "report")["approval_id"]
    result = e.quarantine(repo, key, "site", "report", offline=True)
    (repo / result["location"] / "0/ABC-1.pack").write_bytes(b"changed")
    with pytest.raises(ValueError, match="changed"):
        e.purge(repo, key, offline=True)
    assert (repo / result["location"] / "1/ABC-1.pack").exists()


def test_purge_window_change(repo, monkeypatch):
    key = e.plan(repo, "site", "report")["approval_id"]
    result = e.quarantine(repo, key, "site", "report", offline=True)
    monkeypatch.setattr(e, "gate", lambda *_: ({"current": "c" * 64}, [], "b" * 64))
    with pytest.raises(ValueError, match="Generation changed"):
        e.purge(repo, key, offline=True)
    assert (repo / result["location"] / "0/ABC-1.pack").exists()
