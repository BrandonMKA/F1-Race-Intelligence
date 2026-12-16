import json

import pytest

from pipeline.v2.rollback_drill import FILES, fingerprint, restore_copy


def fixture(root):
    root.mkdir()
    for name in FILES:
        (root / name).write_bytes(name.encode())
    return root


def test_copy_preserves_source_and_ignores_extra(tmp_path):
    source = fixture(tmp_path / "source")
    (source / "private.txt").write_text("not retained")
    dest = tmp_path / "destination"
    original = fingerprint(source)
    assert restore_copy(source, dest, verify=lambda _: None) == original
    assert fingerprint(dest) == original
    assert sorted(p.name for p in dest.iterdir()) == sorted(FILES)
    assert fingerprint(source) == original


def test_failed_validation_never_exposes_destination(tmp_path):
    source = fixture(tmp_path / "source")
    dest = tmp_path / "destination"

    def verify(path):
        if path != source:
            raise ValueError("Rejected")

    with pytest.raises(ValueError, match="Rejected"):
        restore_copy(source, dest, verify=verify)
    assert not dest.exists()


def test_existing_destination_is_protected(tmp_path):
    source = fixture(tmp_path / "source")
    dest = fixture(tmp_path / "destination")
    original = fingerprint(dest)
    with pytest.raises(ValueError, match="must not exist"):
        restore_copy(source, dest, verify=lambda _: None)
    assert fingerprint(dest) == original


def test_unsafe_file_rejected(tmp_path):
    source = fixture(tmp_path / "source")
    (source / FILES[0]).unlink()
    (source / FILES[0]).symlink_to(source / FILES[1])
    with pytest.raises(ValueError, match="unsafe"):
        fingerprint(source)


def test_synthetic_recovery(tmp_path):
    pytest.importorskip("duckdb")
    from pipeline.v2.rollback_drill import rehearse, seed

    source = tmp_path / "source"
    seed(source)
    retained = tmp_path / "retained"
    restore_copy(source, retained)
    report = rehearse(retained, tmp_path / "drill")
    assert report["retained_unchanged"]
    assert report["regression_rejected"]
    assert report["tuesday_recovered"]
    assert not report["publication_authorized"]
    state = json.loads((retained / "operations.json").read_text())
    assert state["last_success_week"] == "2025-02-03"
