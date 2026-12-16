import sys

from pipeline.v2.closeout import run_step


def test_pass_and_fail(tmp_path):
    for code, status in [(0, "passed"), (2, "failed")]:
        row = run_step(
            str(code),
            [sys.executable, "-c", f"print('test'); exit({code})"],
            tmp_path,
            tmp_path,
            10,
        )
        assert row["status"] == status
        assert row["exit_code"] == code
        assert (tmp_path / f"{code}.log").read_text().strip() == "test"


def test_missing(tmp_path):
    row = run_step(
        "missing", ["never-run"], tmp_path, tmp_path, 10, (tmp_path / "absent",)
    )
    assert row["status"] == "blocked"
    assert not (tmp_path / "missing.log").exists()


def test_timeout(tmp_path):
    row = run_step(
        "timeout",
        [sys.executable, "-c", "import time; time.sleep(5)"],
        tmp_path,
        tmp_path,
        0.05,
    )
    assert row["status"] == "blocked"
