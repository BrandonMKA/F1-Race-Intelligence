from pathlib import Path

import pytest

from pipeline.v2.targeted_recovery import seed, select_drivers


def test_select_uses_session_numbers():
    rows = [
        {"driver_code": "NOR", "driver_number": 4},
        {"driver_code": "VER", "driver_number": 1},
    ]
    assert select_drivers(rows, ["NOR"])[0]["driver_number"] == 4
    with pytest.raises(ValueError):
        select_drivers(rows, ["ABC"])
    with pytest.raises(ValueError):
        select_drivers(rows, ["NOR", "NOR"])


def test_seed_preserves_resume(tmp_path):
    source, target = tmp_path / "source", tmp_path / "target"
    source.mkdir()
    target.mkdir()
    (source / "new").write_bytes(b"new")
    (source / "existing").write_bytes(b"old")
    (target / "existing").write_bytes(b"recovered")
    seed(source, target)
    assert (target / "new").read_bytes() == b"new"
    assert (target / "existing").read_bytes() == b"recovered"


def test_seed_rejects_symlinks(tmp_path):
    source = tmp_path / "source"
    source.mkdir()
    (source / "link").symlink_to(Path("/tmp"))
    with pytest.raises(ValueError):
        seed(source, tmp_path / "target")


def test_seed_budget(tmp_path):
    source = tmp_path / "source"
    source.mkdir()
    (source / "large").write_bytes(b"123")
    with pytest.raises(ValueError, match="budget"):
        seed(source, tmp_path / "target", limit=2)
    assert not (tmp_path / "target").exists()
