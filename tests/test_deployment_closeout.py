import pytest

from pipeline.v2 import deployment_closeout as d


def fixture():
    candidate = dict(
        sha256="a",
        bytes=12,
        candidate_id="b",
        snapshot="c",
        missing_features=["2026-06-race"],
    )
    report = dict(
        checks=[dict(name=n, status="passed") for n in d.REQUIRED],
        local_qualification_passed=True,
        candidate_unchanged=True,
        protected_state_unchanged=True,
        staged_candidate_reused=True,
        publication_authorized=False,
        deployment_enabled=False,
        candidate=candidate,
    )
    delivery = dict(
        bytes=12,
        candidate_id="b",
        snapshot_id="c",
        missing_features=["2026-06-race"],
        private_review_only=True,
    )
    return report, delivery


def test_local():
    report, delivery = fixture()
    assert d.validate_local(report, delivery, "a", 12) == report["candidate"]


@pytest.mark.parametrize("change", ["hash", "size", "check", "approval"])
def test_reject(change):
    report, delivery = fixture()
    if change == "check":
        report["checks"].pop()
    if change == "approval":
        report["publication_authorized"] = True
    with pytest.raises(ValueError):
        d.validate_local(
            report,
            delivery,
            "x" if change == "hash" else "a",
            13 if change == "size" else 12,
        )


def test_production_blockers():
    _, delivery = fixture()
    assert len(d.blockers(delivery, {})) == 3


def test_remote_read_only():
    calls = []

    def get(endpoint):
        calls.append(endpoint)
        if len(calls) == 1:
            return dict(
                full_name=d.REPO,
                visibility="public",
                default_branch="main",
                has_pages=False,
                archived=False,
            )
        return dict(total_count=1, workflows=[dict(path="a.yml", state="active")])

    result = d.inspect_remote(get)
    assert len(calls) == 2
    assert result["pages_enabled"] is False
    assert result["zero_cost_verified"] is False
