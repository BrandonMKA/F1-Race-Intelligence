import json

import pytest

from pipeline.v2 import cold_storage as c


def sample(path, payload=b"abc\n" * 10000):
    path.mkdir(parents=True)
    (path / "races").mkdir()
    (path / "races/laps.json").write_bytes(payload)
    (path / "manifest.json").write_text(json.dumps({"snapshot_id": path.name}))
    return c.inventory(path)


def test_content_pool_deduplicates_and_restores(tmp_path):
    paths = {name: tmp_path / name for name in ("one", "two")}
    inv = {name: sample(path) for name, path in paths.items()}
    assert sum(c.layout(inv).values()) < sum(c.size(row) for row in inv.values())
    archive = tmp_path / "pool.zip"
    c.pack(paths, archive, inv)
    target = tmp_path / "restored"
    assert c.unpack(archive, c.digest(inv), target) == inv
    assert all(c.inventory(target / name) == row for name, row in inv.items())


def test_snapshot_roundtrip(tmp_path):
    path = tmp_path / ("a" * 64)
    inv = sample(path)

    def verify(folder):
        with c.materialized(folder) as actual:
            assert c.inventory(actual) == inv

    result = c.compact_snapshot(path, c.digest(inv), verify)
    assert result["saved_bytes"] > 0
    assert c.cold(path)
    verify(path)
    assert c.restore_hot(path, verify)
    assert c.inventory(path) == inv
    assert not c.cold(path)
    assert not list(tmp_path.glob(".cold-transaction-*"))


def test_tampering_is_rejected(tmp_path):
    path = tmp_path / ("b" * 64)
    inv = sample(path)
    c.compact_snapshot(path, c.digest(inv), lambda _: None)
    with (path / c.PAYLOAD).open("ab") as stream:
        stream.write(b"tampered")
    with pytest.raises(ValueError, match="archive mismatch"), c.materialized(path):
        pass
    assert c.cold(path)


def test_symlinks_and_hardlinks_blocked(tmp_path):
    path = tmp_path / "original"
    sample(path)
    link = path / "link"
    link.symlink_to(path / "manifest.json")
    with pytest.raises(ValueError, match="Unsafe"):
        c.inventory(path)
    link.unlink()
    import os

    os.link(path / "manifest.json", link)
    with pytest.raises(ValueError, match="Unsafe"):
        c.inventory(path)


def test_malformed_manifest_rejected(tmp_path):
    path = tmp_path / "one"
    inv = sample(path)
    row = inv["files"].pop("manifest.json")
    inv["files"]["../escape"] = row
    with pytest.raises(ValueError, match="Unsafe"):
        c.layout({"one": inv})


def test_review_pool_roundtrip(tmp_path, monkeypatch):
    monkeypatch.setattr(c, "ignored", lambda *_: None)
    names = ["static-delivery", "rotation-build-123"]
    inv = {name: sample(tmp_path / ".review" / name) for name in names}
    rows = [
        dict(name=name, inventory=c.digest(row), bytes=c.size(row))
        for name, row in inv.items()
    ]
    key = "c" * 64
    result = c.archive_reviews(tmp_path, rows, key)
    assert result["saved_bytes"] > 0
    assert all(not (tmp_path / ".review" / name).exists() for name in names)
    c.restore_reviews(tmp_path, key)
    assert all(
        c.inventory(tmp_path / ".review" / name) == row for name, row in inv.items()
    )
    (tmp_path / ".review" / names[0] / "manifest.json").write_text("changed")
    with pytest.raises(ValueError, match="occupied"):
        c.restore_reviews(tmp_path, key)
