from pipeline.v2.final_qualification import summarize


def rows():
    return [
        {"name": name, "status": "reported" if name == "rights-inventory" else "passed"}
        for name in (
            "python-lint",
            "python-format",
            "python-tests",
            "frontend-tests",
            "frontend-lint",
            "build",
            "technical-audit",
            "rights-inventory",
            "static-browser-review",
        )
    ]


def test_local_pass_never_authorizes():
    report = summarize(rows(), "a", "a")
    assert report["local_checks_passed"]
    assert not report["publication_authorized"]
    assert not report["deployment_enabled"]


def test_missing_and_changed_build_fail():
    assert not summarize(rows()[:-1], "a", "a")["local_checks_passed"]
    assert not summarize(rows(), "a", "b")["local_checks_passed"]
    assert not summarize(rows(), None, None)["local_checks_passed"]


def test_failed_browser_blocks():
    checks = rows()
    checks[-1]["status"] = "failed"
    assert not summarize(checks, "a", "a")["local_checks_passed"]
