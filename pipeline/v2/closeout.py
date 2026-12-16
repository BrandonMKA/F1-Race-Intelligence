"""Run local qualification without acquiring, rebuilding or publishing data."""

import argparse
import json
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def run_step(name, command, cwd, output, timeout, required=()):
    row = {"name": name, "command": command, "status": "blocked"}
    missing = [str(p) for p in required if not p.exists()]
    if missing:
        return row | {"reason": "Missing prerequisites", "missing": missing}
    log = output / f"{name}.log"
    try:
        with log.open("w", encoding="utf-8") as stream:
            result = subprocess.run(
                command,
                cwd=cwd,
                stdout=stream,
                stderr=subprocess.STDOUT,
                timeout=timeout,
                check=False,
            )
        return row | {
            "status": "passed" if result.returncode == 0 else "failed",
            "exit_code": result.returncode,
            "log": str(log),
        }
    except (OSError, subprocess.TimeoutExpired) as exc:
        return row | {"reason": str(exc), "log": str(log)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--archive", action="store_true", help="Only after acquisition stops"
    )
    parser.add_argument(
        "--browser", action="store_true", help="Use existing private static server"
    )
    parser.add_argument(
        "--rollback", action="store_true", help="Run synthetic recovery rehearsal"
    )
    parser.add_argument("--event", default="2026-12-race")
    parser.add_argument("--timeout", type=int, default=1800, help="Seconds per check")
    args = parser.parse_args()
    if args.timeout <= 0:
        parser.error("Timeout must be positive")
    front = ROOT / "frontend"
    review = ROOT / ".review"
    if review.is_symlink():
        parser.error("Refusing symbolic-link review directory")
    output = review / (
        "closeout-" + datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    )
    output.mkdir(parents=True, exist_ok=False)
    rows = []

    def check(name, command, cwd=ROOT, required=()):
        print(f"Running {name}", flush=True)
        row = run_step(name, command, cwd, output, args.timeout, required)
        rows.append(row)
        print(f"  {row['status']}", flush=True)
        return row

    def module(name, *flags, required=()):
        return check(
            name,
            [sys.executable, "-m", "pipeline.v2." + name, *flags],
            required=(ROOT / f"pipeline/v2/{name}.py", *required),
        )

    check("python-lint", [sys.executable, "-m", "ruff", "check", "."])
    check("python-tests", [sys.executable, "-m", "pytest", "-m", "not legacy_db", "-q"])
    tests = sorted(
        str(p.relative_to(front)) for p in (front / "tests").glob("*.test.mjs")
    )
    if tests:
        check("frontend-tests", ["node", "--test", *tests], front)
    else:
        rows.append(
            {"name": "frontend-tests", "status": "blocked", "reason": "No tests found"}
        )
    check("frontend-lint", ["npm", "run", "lint"], front, (front / "node_modules",))
    build = front / "dist" / "index.html"
    for name, flags in [
        ("release_audit", ["--report-only"]),
        ("rights_inventory", ["--report-only"]),
        ("deployment_plan", []),
    ]:
        row = module(name, *flags, required=(build,))
        if row["status"] == "passed":
            row["status"] = "reported"
    if args.archive:
        for row in (
            module(
                "storage_plan",
                "--start",
                "2023",
                "--end",
                "2026",
                "--budget-mb",
                "500",
                required=(build,),
            ),
            module("archive_audit", required=(front / "public/data/manifest.json",)),
        ):
            if row["status"] == "passed":
                row["status"] = "reported"
    else:
        for name in ("storage_plan", "archive_audit"):
            rows.append({"name": name, "status": "deferred"})
    if args.rollback:
        module("rollback_drill", "--output", str(output / "recovery"))
    else:
        rows.append({"name": "rollback_drill", "status": "deferred"})
    for name, flags in [
        ("browser-qualification", ["/", args.event, "all"]),
        ("experience-qualification", ["/", args.event]),
    ]:
        if args.browser:
            script = front / f"scripts/{name}.mjs"
            check(
                name,
                ["node", str(script), *flags],
                front,
                (script, front / "node_modules"),
            )
        else:
            rows.append({"name": name, "status": "deferred"})
    # A successful report-only command is not evidence of authorization or coverage.
    report = {
        "checks": rows,
        "publication_authorized": False,
        "deployment_enabled": False,
        "note": (
            "Reported audits require review; "
            "passed means command exited zero. "
            "Verify build freshness."
        ),
    }
    (output / "summary.json").write_text(json.dumps(report, indent=2) + "\n")
    print(f"Report: {output / 'summary.json'}")
    return int(any(row["status"] in {"failed", "blocked"} for row in rows))


if __name__ == "__main__":
    raise SystemExit(main())
