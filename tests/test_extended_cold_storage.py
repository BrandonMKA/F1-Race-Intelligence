"""Additional cold-review and clone safety regression tests."""

import hashlib
import shutil

import pytest

from pipeline.v2 import cold_storage as c


def test_archived_review_restores_single_tree(tmp_path, monkeypatch):
    review = tmp_path / ".review"
    review.mkdir()
    names = ["cutover", "final-20261215T212403161291Z"]
    for name in names:
        folder = review / name
        folder.mkdir()
        (folder / "file.json").write_bytes(b"shared payload" * 10000)
    monkeypatch.setattr(c, "ignored", lambda *_: None)
    rows = [
        {
            "name": name,
            "inventory": c.digest(c.inventory(review / name)),
            "bytes": c.size(c.inventory(review / name)),
        }
        for name in names
    ]
    result = c.archive_reviews(tmp_path, rows, "a" * 64)
    assert result["saved_bytes"] > 0
    assert all(not (review / name).exists() for name in names)
    with c.materialized_review_path(tmp_path, review / names[1] / "file.json") as path:
        assert path.read_bytes() == b"shared payload" * 10000
    assert not (review / names[1]).exists()
    c.restore_review(tmp_path, names[0])
    assert (review / names[0] / "file.json").read_bytes() == b"shared payload" * 10000
    assert not (review / names[1]).exists()


def test_clone_checks_content_and_keeps_separate_inodes(tmp_path):
    a, b, t = (tmp_path / n for n in ("a", "b", "temp"))
    a.write_bytes(b"abc")
    b.write_bytes(b"abc")
    info = {
        "bytes": 3,
        "sha256": hashlib.sha256(b"abc").hexdigest(),
        "mode": a.stat().st_mode & 0o777,
    }
    assert c.clone_duplicate(a, b, info, t, shutil.copy2, lambda _: False)
    assert a.stat().st_ino != b.stat().st_ino
    a.write_bytes(b"def")
    assert b.read_bytes() == b"abc"
    with pytest.raises(ValueError, match="content changed"):
        c.clone_duplicate(a, b, info, t, shutil.copy2, lambda _: False)
    assert b.read_bytes() == b"abc"


def test_clone_rejects_hard_link(tmp_path):
    a, b, t = (tmp_path / n for n in ("a", "b", "temp"))
    a.write_bytes(b"abc")
    b.hardlink_to(a)
    info = {
        "bytes": 3,
        "sha256": hashlib.sha256(b"abc").hexdigest(),
        "mode": a.stat().st_mode & 0o777,
    }
    with pytest.raises(ValueError, match="metadata changed"):
        c.clone_duplicate(a, b, info, t, shutil.copy2, lambda _: False)
    assert b.read_bytes() == b"abc"


def test_clone_skips_extended_metadata(tmp_path):
    a, b, t = (tmp_path / n for n in ("a", "b", "temp"))
    a.write_bytes(b"abc")
    b.write_bytes(b"abc")
    info = {
        "bytes": 3,
        "sha256": hashlib.sha256(b"abc").hexdigest(),
        "mode": a.stat().st_mode & 0o777,
    }
    assert not c.clone_duplicate(a, b, info, t, shutil.copy2, lambda _: True)
    assert b.read_bytes() == b"abc"
