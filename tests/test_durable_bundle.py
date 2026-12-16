import pytest

from pipeline.v2.deployment_plan import fingerprint as detail_fingerprint
from pipeline.v2.durable_bundle import (
    check_bundle,
    export_bundle,
    inventory,
    restore_bundle,
)
from pipeline.v2.rollback_drill import FILES


def fixture(tmp_path):
    state = tmp_path / "state"
    state.mkdir()
    for name in FILES:
        (state / name).write_bytes(name.encode())
    detail = tmp_path / "detail"
    detail.mkdir()
    (detail / "trace.pack").write_bytes(b"fixture")
    return state, detail, detail_fingerprint(detail)[0]


def verify_fixture(state):
    assert all((state / name).read_bytes() == name.encode() for name in FILES)


def test_roundtrip(tmp_path):
    state, detail, pin = fixture(tmp_path)
    report = inventory(state, detail, pin, verify=verify_fixture)
    backup = tmp_path / "backup"
    assert export_bundle(state, detail, pin, backup, verify=verify_fixture) == report
    assert not report["publication_authorized"]
    assert (
        restore_bundle(
            backup, report["bundle_id"], tmp_path / "restored", verify=verify_fixture
        )
        == report
    )
    assert (tmp_path / "restored/detail/trace.pack").read_bytes() == b"fixture"


def test_changed_input_and_wrong_pin(tmp_path):
    state, detail, pin = fixture(tmp_path)
    backup = tmp_path / "backup"
    with pytest.raises(ValueError):
        export_bundle(state, detail, "bad", backup, verify=verify_fixture)
    assert not backup.exists()
    report = export_bundle(state, detail, pin, backup, verify=verify_fixture)
    with pytest.raises(ValueError):
        check_bundle(backup, "bad", verify=verify_fixture)
    (backup / "detail/trace.pack").write_bytes(b"changed")
    with pytest.raises(ValueError):
        restore_bundle(
            backup, report["bundle_id"], tmp_path / "restored", verify=verify_fixture
        )
    assert not (tmp_path / "restored").exists()


def test_existing_overlap_and_symlink(tmp_path):
    state, detail, pin = fixture(tmp_path)
    for dest in (state, detail / "nested"):
        with pytest.raises(ValueError):
            export_bundle(state, detail, pin, dest, verify=verify_fixture)
    (detail / "link").symlink_to(state / FILES[0])
    with pytest.raises(ValueError):
        inventory(state, detail, pin, verify=verify_fixture)


def test_real_checkpoint(tmp_path):
    pytest.importorskip("duckdb")
    from pipeline.v2.rollback_drill import seed

    state = tmp_path / "real"
    seed(state)
    _, detail, pin = fixture(tmp_path)
    report = export_bundle(state, detail, pin, tmp_path / "backup")
    assert check_bundle(tmp_path / "backup", report["bundle_id"]) == report
