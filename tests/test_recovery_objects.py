import sqlite3
import zipfile

import pytest

from pipeline.v2 import recovery_objects as r
from pipeline.v2.release_transport import sha


def asset(path, stamp, extra):
    with zipfile.ZipFile(path, "w") as z:
        z.writestr(zipfile.ZipInfo("detail/shared", stamp), bytes(range(256)) * 4000)
        z.writestr("state/unique", extra)
    return sha(path)


def test_roundtrip_and_sharing(tmp_path):
    db = tmp_path / "objects.sqlite"
    a, b = tmp_path / "a.zip", tmp_path / "b.zip"
    ka = asset(a, (2025, 1, 1, 0, 0, 0), b"a")
    kb = asset(b, (2026, 1, 1, 0, 0, 0), b"b")
    r.ingest(db, a, ka)
    before = r.status(db)
    r.ingest(db, b, kb)
    after = r.status(db)
    assert after["assets"] == 2
    assert after["objects"] < before["objects"] * 2
    for path, key in [(a, ka), (b, kb)]:
        with r.materialize(db, key, tmp_path) as restored:
            assert restored.read_bytes() == path.read_bytes()
    r.ingest(db, a, ka)
    assert r.status(db)["assets"] == 2


def test_corruption(tmp_path):
    db = tmp_path / "objects.sqlite"
    a = tmp_path / "a.zip"
    key = asset(a, (2025, 1, 1, 0, 0, 0), b"a")
    r.ingest(db, a, key)
    with sqlite3.connect(db) as conn:
        conn.execute("UPDATE objects SET data=?", (b"bad",))
    with pytest.raises((ValueError, r.zlib.error)):
        r.export(db, key, tmp_path / "out.zip")
    assert not (tmp_path / "out.zip").exists()
    assert sha(a) == key


def test_wrong_pin(tmp_path):
    a = tmp_path / "a.zip"
    asset(a, (2025, 1, 1, 0, 0, 0), b"a")
    db = tmp_path / "objects.sqlite"
    with pytest.raises(ValueError, match="Unexpected"):
        r.ingest(db, a, "0" * 64)
    assert not db.exists()


def test_compact_generation_retirement(tmp_path):
    pytest.importorskip("duckdb")
    import json
    from datetime import datetime, timezone

    from pipeline.v2 import durable_bundle, release_transport, weekly_cycle
    from pipeline.v2 import generation_pointer as gp
    from pipeline.v2 import generation_retention as gr
    from pipeline.v2.deployment_plan import fingerprint as detail_fingerprint
    from pipeline.v2.rollback_drill import fingerprint
    from pipeline.v2.weekly_candidate import recover
    from pipeline.v2.weekly_gate import identity

    store = tmp_path / "store"
    store.mkdir()
    keys = []
    transports = []
    for index, snapshot in enumerate(["a" * 64, "a" * 64, "b" * 64, "c" * 64], 1):
        output = tmp_path / f"cycle-{index}"
        output.mkdir()
        state = output / "incoming"
        state.mkdir()
        (state / "warehouse.duckdb").write_bytes(
            b"synthetic state " + snapshot.encode()
        )
        operations = dict(
            outcome="success",
            snapshot_id=snapshot,
            races=1,
            last_success=datetime(2026, 12, index, tzinfo=timezone.utc).isoformat(),
        )
        (state / "operations.json").write_text(json.dumps(operations))
        checkpoint = dict(
            snapshot=snapshot,
            files=identity(state),
            inventory={"2026-01-race": [1]},
            analytics={"2026-01-race": {"results": 22, "laps": index}},
            candidate_seasons=[2025, 2026],
        )
        (state / "checkpoint.json").write_text(json.dumps(checkpoint))
        plan = dict(
            profile="public",
            bytes=100,
            snapshot_id=snapshot,
            seasons=[2025, 2026],
            missing_features=[],
            events={"2026-01-race": {"telemetry_laps": 5}},
        )
        proof = {"state": fingerprint(state), "delivery": plan}
        key = gp.digest(proof)
        proof["approval_id"] = key
        detail = output / "detail"
        detail.mkdir()
        (detail / "shared").write_bytes(bytes(range(256)) * 4000)
        (detail / "unique").write_bytes(str(index).encode())
        bundle = durable_bundle.export_bundle(
            state, detail, detail_fingerprint(detail)[0], output / "bundle"
        )
        transport = release_transport.pack(
            output / "bundle", bundle["bundle_id"], output / "next.zip"
        )
        report = dict(
            status="qualified-local-candidate", qualification=proof, transport=transport
        )
        weekly_cycle.retain_cycle(store, output, report, index - 1)
        keys.append(key)
        transports.append(transport)
        assert set(p.name for p in (store / "retained" / key).iterdir()) == {
            "qualification.json",
            "object-storage.json",
        }
        assert not (store / "assets" / key / "recovery.zip").exists()
        assert gp.load_generation(store / "retained", key)["state"] == proof["state"]
        if index < 4:
            assert gr.plan(store)["blocked"]
    # Verify a real compact checkpoint restore (only fixture data).
    restored = tmp_path / "restored-state"
    recover(store / "retained", keys[-1], restored)
    assert (
        fingerprint(restored)
        == gp.load_generation(store / "retained", keys[-1])["state"]
    )
    plan = gr.plan(store)
    assert not plan["blocked"]
    assert [r["key"] for r in plan["eligible"]] == [keys[0]]
    assert {r["key"] for r in plan["protected"]} == set(keys[1:])
    with pytest.raises(ValueError, match="not approved"):
        gr.prune(store, "0" * 64)
    pointer = gp.read_pointer(store)
    result = gr.prune(store, plan["approval_id"])
    assert result["retired"] == [keys[0]]
    assert gp.read_pointer(store) == pointer
    with pytest.raises(ValueError, match="retired"):
        gp.load_generation(store / "retained", keys[0])
    for key, transport in zip(keys[1:], transports[1:], strict=True):
        with r.open_retained(store, key, transport, tmp_path) as restored_asset:
            assert sha(restored_asset) == transport["asset_sha256"]
    assert r.status(store / "recovery-objects.sqlite")["assets"] == 3


def test_rollback_blocks_retirement():
    from pipeline.v2.generation_retention import choose

    records = [
        dict(key=str(i), snapshot=str(i), time=i, legacy=False) for i in range(4)
    ]
    protected, blocked = choose(records, "1", "rollback")
    assert protected == records
    assert blocked


def test_legacy_zip_compatibility(tmp_path):
    key = "a" * 64
    folder = tmp_path / "assets" / key
    folder.mkdir(parents=True)
    path = folder / "recovery.zip"
    checksum = asset(path, (2025, 1, 1, 0, 0, 0), b"a")
    with r.open_retained(
        tmp_path, key, {"asset_sha256": checksum}, tmp_path
    ) as recovered:
        assert recovered == path
