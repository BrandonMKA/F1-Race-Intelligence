import pytest
from test_release_audit import fixture

from pipeline.v2.deployment_plan import fingerprint, plan


def test_review_never_authorizes(tmp_path):
    fixture(tmp_path)
    result = plan(tmp_path)
    assert result["technical_ready"]
    assert not result["publication_authorized"]
    assert not result["deployment_enabled"]


def test_asset_change_changes_identity(tmp_path):
    fixture(tmp_path)
    first = fingerprint(tmp_path)[0]
    (tmp_path / "assets/app.js").write_text("export const changed = true;")
    assert fingerprint(tmp_path)[0] != first


def test_tampered_data_blocks(tmp_path):
    fixture(tmp_path)
    (tmp_path / "data/events.json").write_text("[]")
    assert not plan(tmp_path)["technical_ready"]


def test_link_blocks(tmp_path):
    fixture(tmp_path)
    (tmp_path / "link").symlink_to(tmp_path / "index.html")
    with pytest.raises(ValueError, match="Symbolic link"):
        plan(tmp_path)


def test_empty_blocks(tmp_path):
    with pytest.raises(ValueError, match="Empty build"):
        fingerprint(tmp_path)
