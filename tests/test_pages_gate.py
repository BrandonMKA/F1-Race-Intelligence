import pytest
from test_release_audit import fixture

from pipeline.v2.deployment_plan import fingerprint
from pipeline.v2.pages_gate import review


def test_real_audit_remains_blocked(tmp_path):
    fixture(tmp_path)
    report = review(tmp_path, fingerprint(tmp_path)[0])
    assert not report["ready"]
    assert "owner_release_approval" in report["blocked_checks"]


def test_wrong_fingerprint(tmp_path):
    fixture(tmp_path)
    with pytest.raises(ValueError, match="fingerprint mismatch"):
        review(tmp_path, "0" * 64)


def test_bad_fingerprint(tmp_path):
    with pytest.raises(ValueError, match="exact reviewed"):
        review(tmp_path, "not-a-hash")


def test_changed_during_audit(tmp_path):
    fixture(tmp_path)

    def mutate(build):
        (build / "index.html").write_text("changed")
        return {"release_ready": True, "checks": []}

    with pytest.raises(ValueError, match="changed during"):
        review(tmp_path, fingerprint(tmp_path)[0], audit=mutate)


def test_link_rejected(tmp_path):
    fixture(tmp_path)
    expected = fingerprint(tmp_path)[0]
    (tmp_path / "link").symlink_to(tmp_path / "index.html")
    with pytest.raises(ValueError, match="Symbolic link"):
        review(tmp_path, expected)


def test_audit_boolean_cannot_override_failed_check(tmp_path):
    fixture(tmp_path)
    report = review(
        tmp_path,
        fingerprint(tmp_path)[0],
        audit=lambda _: {
            "release_ready": True,
            "checks": [{"check": "rights", "status": "blocked"}],
        },
    )
    assert not report["ready"]


def test_production_requires_independent_approval_and_distinct_build(tmp_path):
    import hashlib
    import json

    from test_capabilities import snapshot
    from test_static_delivery import setup

    from pipeline.v2.pages_gate import CLEARANCES, production_review
    from pipeline.v2.static_delivery import stage

    build, packed, output = setup(tmp_path)
    snapshot(build, [2026])
    kwargs = dict(profile="public", previous=build / "data", production=True)
    args = build, packed, output, [], 1_000_000
    with pytest.raises(ValueError, match="cleared base"):
        stage(*args, **kwargs)
    path = build / "data/manifest.json"
    manifest = json.loads(path.read_bytes())
    manifest["public_release_authorized"] = True
    path.write_text(json.dumps(manifest))
    (build / "research-model.json").write_text(
        json.dumps({"snapshot": manifest["snapshot_id"]})
    )
    preview = stage(*args, **kwargs)
    report = stage(*args, apply=True, approved=preview["candidate_id"], **kwargs)
    tree = fingerprint(output)[0]
    proof = tmp_path / "approval.json"
    approvals = {
        name: dict(approved=True, evidence_sha256="1" * 64) for name in CLEARANCES
    }

    def pin():
        proof.write_text(
            json.dumps(
                dict(
                    candidate_sha256=tree,
                    delivery=report,
                    candidate_id=report["candidate_id"],
                    approvals=approvals,
                )
            )
        )
        return hashlib.sha256(proof.read_bytes()).hexdigest()

    assert production_review(output, tree, proof, pin())["ready"]
    with pytest.raises(ValueError, match="dossier"):
        production_review(output, tree, proof, "b" * 64)
    approvals.pop("owner_release_approval")
    with pytest.raises(ValueError, match="clearance"):
        production_review(output, tree, proof, pin())
