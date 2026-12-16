"""Qualify a fresh private build without replacing the existing distribution."""

import argparse
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

from pipeline.v2.closeout import run_step
from pipeline.v2.deployment_plan import fingerprint

ROOT = Path(__file__).resolve().parents[2]


def summarize(rows, before, after):
    required = {
        "python-lint",
        "python-format",
        "python-tests",
        "frontend-tests",
        "frontend-lint",
        "build",
        "technical-audit",
        "rights-inventory",
        "static-browser-review",
    }
    passed = {
        row["name"]
        for row in rows
        if row["status"] == "passed"
        or (row["name"] == "rights-inventory" and row["status"] == "reported")
    }
    failed = any(row["status"] in {"failed", "blocked"} for row in rows)
    return {
        "checks": rows,
        "build_sha256": before,
        "build_unchanged": bool(before and before == after),
        "local_checks_passed": bool(
            before and before == after and required <= passed and not failed
        ),
        "publication_authorized": False,
        "deployment_enabled": False,
        "remaining": [
            "Manual accessibility and visual review",
            "Full rolling-window distribution and coverage qualification",
            "Source permissions and hosted recovery qualification",
            "Explicit owner publication approval",
        ],
        "browser_scope": "Private compact review of one selected race",
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--event", default="2026-12-race")
    parser.add_argument(
        "--acquisition-idle",
        action="store_true",
        required=True,
        help="Confirm all acquisition and snapshot writers are stopped",
    )
    args = parser.parse_args()
    if not re.fullmatch(r"[0-9]{4}-[0-9]{2}-race", args.event):
        parser.error("Invalid event ID")
    review = ROOT / ".review"
    if review.is_symlink():
        parser.error("Unsafe review directory")
    out = review / ("final-" + datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ"))
    out.mkdir(parents=True, exist_ok=False)
    front = ROOT / "frontend"
    build = out / "site"
    rows = []

    def check(name, command, cwd=ROOT, required=()):
        print(f"Running {name}", flush=True)
        row = run_step(name, command, cwd, out, 2400, required)
        rows.append(row)
        print(row["status"], flush=True)
        return row

    py = sys.executable
    check("python-lint", [py, "-m", "ruff", "check", "."])
    check("python-format", [py, "-m", "black", "--check", "."])
    check("python-tests", [py, "-m", "pytest", "-m", "not legacy_db", "-q"])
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
    result = check(
        "build",
        ["npm", "run", "build", "--", "--outDir", str(build)],
        front,
        (front / "node_modules", front / "public/data/manifest.json"),
    )
    before = after = None
    if result["status"] == "passed":
        try:
            before, _ = fingerprint(build)
            check(
                "technical-audit",
                [py, "-m", "pipeline.v2.deployment_plan", "--build", str(build)],
            )
            row = check(
                "rights-inventory",
                [
                    py,
                    "-m",
                    "pipeline.v2.rights_inventory",
                    "--report-only",
                    "--build",
                    str(build),
                ],
            )
            if row["status"] == "passed":
                row["status"] = "reported"
            check(
                "static-browser-review",
                [
                    py,
                    "-m",
                    "pipeline.v2.static_qualification",
                    "--event",
                    args.event,
                    "--build",
                    str(build),
                ],
                required=(front / "telemetry-packed" / args.event,),
            )
            after, _ = fingerprint(build)
        except (OSError, ValueError) as exc:
            rows.append({"name": "fingerprint", "status": "failed", "reason": str(exc)})
    else:
        for name in ("technical-audit", "rights-inventory", "static-browser-review"):
            rows.append(
                {"name": name, "status": "blocked", "reason": "Fresh build unavailable"}
            )
    report = summarize(rows, before, after)
    (out / "summary.json").write_text(json.dumps(report, indent=2) + "\n")
    print(f'Report: {out / "summary.json"}')
    return int(not report["local_checks_passed"])


if __name__ == "__main__":
    raise SystemExit(main())
