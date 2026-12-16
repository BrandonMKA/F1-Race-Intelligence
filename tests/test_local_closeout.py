import subprocess

import pytest

from pipeline.v2 import local_closeout as c


def fixture(tmp_path, monkeypatch):
    root = tmp_path.resolve()
    subprocess.run(["git", "init", "-q", str(root)], check=True)
    (root / ".gitignore").write_text(".review/\nlocal-data/\n")
    (root / ".review").mkdir()
    (root / "local-data").mkdir()
    tree = root / ".review/d9-rollback"
    tree.mkdir()
    (tree / "race.json").write_bytes(b"abc123" * 100000)
    db = root / "local-data/warehouse-backup-20261214-115509.duckdb"
    db.write_bytes(b"database fixture" * 50000)
    monkeypatch.setattr(
        c, "ITEMS", {"d9": ".review/d9-rollback", "old-db": str(db.relative_to(root))}
    )
    return root, tree, db


def verify(root):
    return {"snapshot": "fixture", "publication_authorized": False}


def test_roundtrip(tmp_path, monkeypatch):
    root, tree, db = fixture(tmp_path, monkeypatch)
    before = (c.tree(tree), c.tree(db))
    p = c.plan(root, verify=verify)
    result = c.archive(root, p["approval_id"], verify=verify)
    assert result["saved_bytes"] > 0
    assert not tree.exists() and not db.exists()
    c.restore(root, p["approval_id"])
    assert (c.tree(tree), c.tree(db)) == before
    c.restore(root, p["approval_id"])


def test_changed_plan(tmp_path, monkeypatch):
    root, tree, db = fixture(tmp_path, monkeypatch)
    p = c.plan(root, verify=verify)
    db.write_bytes(b"changed")
    with pytest.raises(ValueError, match="Changed"):
        c.archive(root, p["approval_id"], verify=verify)
    assert tree.exists() and db.read_bytes() == b"changed"


def test_corruption(tmp_path, monkeypatch):
    root, tree, db = fixture(tmp_path, monkeypatch)
    p = c.plan(root, verify=verify)
    c.archive(root, p["approval_id"], verify=verify)
    asset = root / c.BASE / p["approval_id"] / "archive.zip"
    with asset.open("ab") as f:
        f.write(b"corrupt")
    with pytest.raises(ValueError, match="checksum"):
        c.restore(root, p["approval_id"])
    assert not tree.exists() and not db.exists()


def test_symlink_and_wal(tmp_path, monkeypatch):
    root, tree, db = fixture(tmp_path, monkeypatch)
    (tree / "link").symlink_to(db)
    db.with_name(db.name + ".wal").touch()
    p = c.plan(root, verify=verify)
    assert len(p["blocked"]) == 2
    with pytest.raises(ValueError, match="blocked"):
        c.archive(root, p["approval_id"], verify=verify)


def test_restore_conflict(tmp_path, monkeypatch):
    root, tree, db = fixture(tmp_path, monkeypatch)
    p = c.plan(root, verify=verify)
    c.archive(root, p["approval_id"], verify=verify)
    db.write_bytes(b"new database")
    with pytest.raises(ValueError, match="destination changed"):
        c.restore(root, p["approval_id"])
    assert not tree.exists() and db.read_bytes() == b"new database"


def test_protected_state_change_rolls_back(tmp_path, monkeypatch):
    root, tree, db = fixture(tmp_path, monkeypatch)
    before = (c.tree(tree), c.tree(db))
    p = c.plan(root, verify=verify)

    def changing(root):
        return verify(root) if tree.exists() else {"snapshot": "changed"}

    with pytest.raises(ValueError, match="Protected state changed after relocation"):
        c.archive(root, p["approval_id"], verify=changing)
    assert (c.tree(tree), c.tree(db)) == before


def test_tracked_path_blocks(tmp_path, monkeypatch):
    root, tree, db = fixture(tmp_path, monkeypatch)
    subprocess.run(["git", "add", "-f", str(tree / "race.json")], cwd=root, check=True)
    p = c.plan(root, verify=verify)
    assert len(p["blocked"]) == 1
    assert p["blocked"][0]["path"] == ".review/d9-rollback"
    assert db.exists()


def test_interrupted_transaction_blocks(tmp_path, monkeypatch):
    root, _, _ = fixture(tmp_path, monkeypatch)
    (root / c.BASE / "old" / "held").mkdir(parents=True)
    with pytest.raises(ValueError, match="Interrupted"):
        c.plan(root, verify=verify)
