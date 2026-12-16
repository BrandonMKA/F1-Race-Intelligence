import json
from datetime import datetime, timezone

import pytest

from pipeline.v2 import weekly_cycle as c


@pytest.fixture
def inputs(tmp_path, monkeypatch):
    monkeypatch.setattr(c.weekly_detail, "ROOT", tmp_path)
    review = tmp_path / ".review"
    review.mkdir()
    app = tmp_path / "app"
    app.mkdir()
    asset = tmp_path / "old.zip"
    asset.write_bytes(b"old")
    calls = []
    monkeypatch.setattr(c.time, "sleep", lambda seconds: None)

    def restore(*args):
        calls.append("restore")
        return {"detail_sha256": "detail"}

    monkeypatch.setattr(c.release_transport, "restore", restore)
    monkeypatch.setattr(c, "restore_copy", lambda *args: calls.append("copy"))
    monkeypatch.setattr(c, "seal", lambda *args: calls.append("seal"))
    monkeypatch.setattr(c, "baseline_snapshot", lambda *args: tmp_path / "baseline")
    monkeypatch.setattr(c.release_transport, "sha", lambda p: "oldhash")
    args = (
        asset,
        "oldhash",
        "oldid",
        app,
        review / "run",
        "manual",
        datetime.now(timezone.utc),
    )
    return args, calls


def test_skip(inputs, monkeypatch):
    args, calls = inputs
    monkeypatch.setattr(c, "run", lambda *a, **kw: "skipped")
    assert c.cycle(*args)["status"] == "skipped"
    assert calls == ["restore", "copy"]
    assert not (args[4] / "next.zip").exists()


def test_incomplete(inputs, monkeypatch):
    args, calls = inputs
    monkeypatch.setattr(c, "run", lambda *a, **kw: "incomplete")
    with pytest.raises(ValueError, match="Refresh incomplete"):
        c.cycle(*args)
    assert calls == ["restore", "copy"]
    assert (
        json.loads((args[4] / "cycle-report.json").read_text())["status"] == "blocked"
    )
    assert args[0].read_bytes() == b"old"


def test_success(inputs, monkeypatch):
    args, calls = inputs
    monkeypatch.setattr(c, "run", lambda *a, **kw: "success")

    def detail(*a, **kw):
        calls.append("detail")
        directory = a[4] / "compact"
        directory.mkdir(parents=True)
        (directory / "audit.json").write_text(
            json.dumps(
                dict(
                    compact_integrity="pass",
                    candidate_id="review",
                    candidate_sha256="tree",
                )
            )
        )
        assert kw["baseline"].name == "baseline"
        return {
            "status": "qualified-local-candidate",
            "packed_sha256": "new",
            "omitted_detail_bytes": {},
            "qualification": {
                "delivery": {
                    "missing_features": [],
                    "candidate_id": "review",
                    "previous_snapshot": "baseline",
                }
            },
        }

    monkeypatch.setattr(c.weekly_detail, "execute", detail)
    monkeypatch.setattr(
        c.durable_bundle, "export_bundle", lambda *a: {"bundle_id": "newid"}
    )
    monkeypatch.setattr(
        c.release_transport, "pack", lambda *a: {"asset_sha256": "newhash"}
    )
    report = c.cycle(*args)
    assert calls == ["restore", "copy", "seal", "detail"]
    assert report["status"] == "qualified-local-candidate"
    assert report["publication_authorized"] is False
    assert args[0].read_bytes() == b"old"


def test_missing_detail(inputs, monkeypatch):
    args, calls = inputs
    monkeypatch.setattr(c, "run", lambda *a, **kw: "success")
    monkeypatch.setattr(
        c.weekly_detail,
        "execute",
        lambda *a, **kw: {
            "status": "qualified-local-candidate",
            "qualification": {"delivery": {"missing_features": ["race"]}},
        },
    )
    with pytest.raises(ValueError, match="not qualified"):
        c.cycle(*args)
    assert not (args[4] / "next.zip").exists()
    assert args[0].read_bytes() == b"old"


def test_lock(inputs):
    args, _ = inputs
    with (args[4].parent / ".weekly-cycle.lock").open("a") as lock:
        c.fcntl.flock(lock, c.fcntl.LOCK_EX | c.fcntl.LOCK_NB)
        with pytest.raises(BlockingIOError):
            c.cycle(*args)
    assert not args[4].exists()
