import zipfile

import pytest

from pipeline.v2.cutover_prepare import archive_inventory, replay_policy


def test_monaco():
    assert replay_policy(["2026-06-race"])["scope"] == "replay only"


def test_complete():
    assert replay_policy([])["observed"] == []


@pytest.mark.parametrize("missing", [["2026-07-race"], ["2026-06-race"] * 2, None])
def test_unexpected(missing):
    with pytest.raises(ValueError):
        replay_policy(missing)


def test_inventory(tmp_path):
    path = tmp_path / "seed.zip"
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("state/checkpoint.json", "{}")
    result = archive_inventory(path)
    assert result["groups"]["state"]["bytes"] == 2
    assert result["distribution_approved"] is False


def test_unsafe_archive(tmp_path):
    path = tmp_path / "seed.zip"
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("../escape", "x")
    with pytest.raises(ValueError):
        archive_inventory(path)
