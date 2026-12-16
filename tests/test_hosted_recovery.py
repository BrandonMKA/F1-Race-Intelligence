import json
import shutil

import pytest

from pipeline.v2 import hosted_recovery as h
from pipeline.v2.release_transport import sha


def row(key, snapshot, seasons=None):
    return h.entry(
        dict(asset_sha256=key * 64, bundle_id="b" * 64, bytes=7),
        dict(snapshot=snapshot * 64, candidate_seasons=seasons or [2025, 2026]),
    )


def test_retention_distinct():
    pointer = None
    for key, snapshot in [("1", "a"), ("2", "a"), ("3", "b"), ("4", "b"), ("5", "c")]:
        pointer = h.append(pointer, row(key, snapshot))
    plan = h.retention(pointer)
    assert plan["distinct_protected_snapshots"] == 3
    assert plan["protected_tags"] == sorted(h.PREFIX + x * 64 for x in "1245")
    assert plan["eligible_for_review"] == [h.PREFIX + "3" * 64]
    assert not plan["deletion_performed"]


def test_no_prune_until_distinct():
    pointer = h.append(h.append(None, row("1", "a")), row("2", "a"))
    assert h.retention(pointer)["blocked"]
    assert not h.retention(pointer)["eligible_for_review"]


def test_pointer_validation():
    pointer = h.append(None, row("1", "a", [2026, 2027]))
    with pytest.raises(ValueError, match="regression"):
        h.append(pointer, row("2", "b"))
    with pytest.raises(ValueError, match="Duplicate"):
        h.append(pointer, pointer["history"][0])
    with pytest.raises(ValueError, match="policy"):
        h.validate_pointer(dict(pointer, publication_authorized=True))
    with pytest.raises(ValueError, match="tag"):
        h.validate_entry(dict(pointer["history"][0], tag="latest"))


class Remote:
    def __init__(self, folder, mode="ok"):
        self.folder = folder
        self.mode = mode
        self.pointer = None
        self.events = []
        self.commit = "a" * 40

    def head(self):
        return self.commit

    def read(self, head):
        assert head == self.commit
        return self.pointer

    def upload(self, record, asset, source, limit):
        self.events.append("upload")
        assert record["bytes"] <= limit
        shutil.copyfile(asset, self.folder / "uploaded.zip")

    def download(self, record, dest):
        self.events.append("download")
        if self.mode == "corrupt":
            dest.write_bytes(b"corrupt")
        else:
            shutil.copyfile(self.folder / "uploaded.zip", dest)

    def advance(self, head, pointer):
        self.events.append("advance")
        if self.mode == "conflict":
            raise ValueError("conflict")
        assert head == self.commit
        self.commit = "c" * 40
        self.pointer = pointer
        return self.commit


def fixture(tmp_path, mode):
    remote = Remote(tmp_path, mode)
    asset = tmp_path / "recovery.zip"
    asset.write_bytes(b"fixture bytes")
    record = h.entry(
        dict(asset_sha256=sha(asset), bundle_id="b" * 64, bytes=asset.stat().st_size),
        dict(snapshot="c" * 64, candidate_seasons=[2025, 2026]),
    )

    def restore(path, entry, destination):
        remote.events.append(destination.name)
        if sha(path) != entry["asset_sha256"]:
            raise ValueError("corruption")
        destination.mkdir()

    return remote, asset, record, restore


def test_promotion_order(tmp_path):
    remote, asset, record, restore = fixture(tmp_path, "ok")
    report = h.promote(
        remote,
        remote.head(),
        None,
        asset,
        record,
        "d" * 40,
        100,
        tmp_path,
        restore=restore,
    )
    assert remote.events == [
        "local-proof",
        "upload",
        "download",
        "remote-proof",
        "advance",
    ]
    assert remote.pointer["history"] == [record]
    assert report["publication_authorized"] is False


@pytest.mark.parametrize(
    "mode,error", [("corrupt", "corruption"), ("conflict", "conflict")]
)
def test_failed_promotion_preserves_pointer(tmp_path, mode, error):
    remote, asset, record, restore = fixture(tmp_path, mode)
    with pytest.raises(ValueError, match=error):
        h.promote(
            remote,
            remote.head(),
            None,
            asset,
            record,
            "d" * 40,
            100,
            tmp_path,
            restore=restore,
        )
    assert remote.pointer is None
    assert remote.head() == "a" * 40
    if mode == "corrupt":
        assert "advance" not in remote.events


def test_budget_counts_orphans(tmp_path, monkeypatch):
    remote = h.GitHub("owner/repo")
    _, asset, record, _ = fixture(tmp_path, "ok")
    monkeypatch.setattr(
        remote,
        "releases",
        lambda: [{"tag_name": h.PREFIX + "x", "assets": [{"size": 99}]}],
    )
    monkeypatch.setattr(remote, "gh", lambda *args: pytest.fail("Unexpected upload"))
    with pytest.raises(ValueError, match="budget"):
        remote.upload(record, asset, "d" * 40, 100)


def test_approval_gates(monkeypatch):
    for gate in h.GATES:
        monkeypatch.setenv(gate, "true")
    monkeypatch.setenv("V2_REMOTE_RECOVERY_MAX_BYTES", "100")
    assert h.approved_budget() == 100
    monkeypatch.delenv(h.GATES[0])
    with pytest.raises(ValueError, match="gates"):
        h.approved_budget()


def test_advance_never_forces(monkeypatch):
    remote = h.GitHub("owner/repo")
    pointer = h.append(None, row("1", "a"))
    calls = []
    monkeypatch.setattr(remote, "head", lambda: "a" * 40)
    monkeypatch.setattr(remote, "read", lambda head: pointer)

    def api(suffix, method="GET", payload=None):
        calls.append((suffix, method, payload))
        if suffix.startswith("git/commits/"):
            return {"tree": {"sha": "b" * 40}}
        if suffix == "git/trees":
            return {"sha": "c" * 40}
        if suffix == "git/commits":
            assert payload["parents"] == ["a" * 40]
            return {"sha": "d" * 40}
        assert suffix == f"git/refs/heads/{h.BRANCH}" and method == "PATCH"
        assert payload == {"sha": "d" * 40, "force": False}
        return {"object": {"sha": "d" * 40}}

    monkeypatch.setattr(remote, "api", api)
    assert remote.advance("a" * 40, pointer) == "d" * 40
    assert json.loads(calls[1][2]["tree"][0]["content"]) == pointer


def test_real_transport_roundtrip(tmp_path, monkeypatch):
    from pipeline.v2 import durable_bundle, release_transport
    from pipeline.v2.deployment_plan import fingerprint

    state = tmp_path / "state"
    state.mkdir()
    (state / "warehouse.duckdb").write_bytes(b"fixture warehouse")
    (state / "operations.json").write_text("{}")
    checkpoint = dict(snapshot="a" * 64, candidate_seasons=[2025, 2026])
    (state / "checkpoint.json").write_text(json.dumps(checkpoint))
    detail = tmp_path / "detail"
    detail.mkdir()
    (detail / "fixture").write_bytes(b"fixture detail")

    def verify(path):
        pass

    bundle = tmp_path / "bundle"
    manifest = durable_bundle.export_bundle(
        state, detail, fingerprint(detail)[0], bundle, verify=verify
    )
    asset = tmp_path / "recovery.zip"
    transport = release_transport.pack(
        bundle, manifest["bundle_id"], asset, verify=verify
    )
    original_restore = release_transport.restore

    def restore(*args, **kwargs):
        return original_restore(*args, **kwargs, verify=verify)

    monkeypatch.setattr(release_transport, "restore", restore)
    remote = Remote(tmp_path)
    record = h.entry(transport, checkpoint)
    h.promote(remote, remote.head(), None, asset, record, "d" * 40, 1000000, tmp_path)
    assert remote.pointer["history"] == [record]
    assert (tmp_path / "remote-proof/detail/fixture").read_bytes() == b"fixture detail"
