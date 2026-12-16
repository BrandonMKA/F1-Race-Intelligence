import stat
import zipfile

import pytest

from pipeline.v2.deployment_plan import fingerprint
from pipeline.v2.durable_bundle import export_bundle
from pipeline.v2.release_transport import pack, restore, sha
from pipeline.v2.rollback_drill import FILES


def make_bundle(tmp):
    state = tmp / "state"
    state.mkdir()
    for name in FILES:
        (state / name).write_text(name)
    detail = tmp / "detail"
    detail.mkdir()
    (detail / "trace.pack").write_bytes(b"fixture")
    bundle = tmp / "bundle"
    report = export_bundle(
        state, detail, fingerprint(detail)[0], bundle, verify=lambda _: None
    )
    return bundle, report["bundle_id"]


def test_roundtrip(tmp_path):
    bundle, pin = make_bundle(tmp_path)
    asset = tmp_path / "asset.zip"
    report = pack(bundle, pin, asset, verify=lambda _: None)
    assert not report["publication_authorized"]
    target = tmp_path / "recovered"
    restore(asset, report["asset_sha256"], pin, target, verify=lambda _: None)
    assert (target / "detail/trace.pack").read_bytes() == b"fixture"
    with pytest.raises(ValueError):
        restore(asset, sha(asset), pin, target, verify=lambda _: None)
    with pytest.raises(ValueError):
        restore(asset, "0" * 64, pin, tmp_path / "wrong", verify=lambda _: None)


@pytest.mark.parametrize(
    "name",
    ["../outside", "/absolute", "detail/../outside", "detail\\outside", "other.txt"],
)
def test_unsafe_members(tmp_path, name):
    asset = tmp_path / "asset.zip"
    with zipfile.ZipFile(asset, "w") as archive:
        archive.writestr(name, b"bad")
    with pytest.raises(ValueError, match="Unsafe archive member"):
        restore(asset, sha(asset), "0" * 64, tmp_path / "out", verify=lambda _: None)
    assert not (tmp_path / "out").exists()


def test_symlink(tmp_path):
    asset = tmp_path / "asset.zip"
    entry = zipfile.ZipInfo("detail/link")
    entry.create_system = 3
    entry.external_attr = (stat.S_IFLNK | 0o777) << 16
    with zipfile.ZipFile(asset, "w") as archive:
        archive.writestr(entry, "outside")
    with pytest.raises(ValueError, match="Unsafe archive member"):
        restore(asset, sha(asset), "0" * 64, tmp_path / "out", verify=lambda _: None)


def test_wrong_bundle_pin(tmp_path):
    bundle, pin = make_bundle(tmp_path)
    asset = tmp_path / "asset.zip"
    pack(bundle, pin, asset, verify=lambda _: None)
    with pytest.raises(ValueError):
        restore(asset, sha(asset), "0" * 64, tmp_path / "out", verify=lambda _: None)
    assert not (tmp_path / "out").exists()
