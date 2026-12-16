import pytest

from pipeline.v2 import weekly_rehearsal as r


def test_schedule():
    assert r.schedule_fixture() == {"winter_utc_hour": 11, "summer_utc_hour": 10}


def test_rotation():
    result = r.rotation_fixture()
    assert result["scheduled"] == [2025, 2026]
    assert result["completed"] == [2026, 2027]
    assert result["eligible_expiry"] == ["2025-01-race"]


def test_inventory_identical_not_equal_length(tmp_path):
    for name, contents in [("a", b"abc"), ("b", b"abc"), ("c", b"xyz")]:
        (tmp_path / name).write_bytes(contents)
    result = r.storage_inventory(tmp_path, ("a", "b", "c"))
    assert result["scanned_bytes"] == 9
    assert result["theoretical_duplicate_bytes"] == 3
    assert result["deletion_authorized"] is False
    assert (tmp_path / "b").read_bytes() == b"abc"


def test_inventory_refuses_symlink(tmp_path):
    (tmp_path / "a").write_bytes(b"abc")
    (tmp_path / "b").symlink_to(tmp_path / "a")
    with pytest.raises(ValueError, match="Unsafe path"):
        r.storage_inventory(tmp_path, ("a", "b"))


def test_inventory_excludes_existing_hardlinks(tmp_path):
    (tmp_path / "a").write_bytes(b"abc")
    (tmp_path / "b").hardlink_to(tmp_path / "a")
    assert r.storage_inventory(tmp_path, ("a", "b"))["theoretical_duplicate_bytes"] == 0
