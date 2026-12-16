"""Qualify the pinned two-season build privately; never publish or delete data."""

import argparse
import json
import sys
import tempfile
import threading
from datetime import datetime, timezone
from functools import partial
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[2]
PREFIX = "/f1-review/"


def fixtures(delivery):
    """Require the actual reviewed window, not a fabricated historical fixture."""
    if delivery["seasons"] != [2025, 2026]:
        raise ValueError("Review fixture must be updated for the new season")
    if delivery["missing_features"] != ["2026-06-race"]:
        raise ValueError("Unexpected replay coverage; review before proceeding")
    events = delivery["events"]
    if len(events) != 47 or any(int(key[:4]) not in (2025, 2026) for key in events):
        raise ValueError("Unexpected event window")
    if events["2026-06-race"]["coordinate_partitions"] != 0:
        raise ValueError("Reviewed omission no longer matches")
    if events["2026-06-race"]["telemetry_laps"] <= 0:
        raise ValueError("Missing retained telemetry")
    if not all(
        value["coordinate_partitions"] > 0 and value["telemetry_laps"] > 0
        for key, value in events.items()
        if key != "2026-06-race"
    ):
        raise ValueError("Incomplete replay or telemetry coverage")
    return (
        "2026-12-race"
        if "2026-12-race" in events
        else next(key for key in events if key != "2026-06-race")
    )


def relative_request(path):
    path = urlsplit(path).path
    return "/" + path[len(PREFIX) :] if path.startswith(PREFIX) else None


def summarize(rows, before, after, proof, unchanged):
    required = {
        "python-lint",
        "python-format",
        "python-tests",
        "frontend-tests",
        "frontend-lint",
        "compact-integrity",
        "rights-inventory",
        "recovery",
        "browser",
        "experience",
        "hosted-seed",
        "hosted-gate",
        "storage",
    }
    passed = {row["name"] for row in rows if row["status"] == "passed"}
    return {
        "checks": rows,
        "candidate": proof,
        "candidate_unchanged": bool(before and before == after),
        "protected_state_unchanged": unchanged,
        "local_qualification_passed": bool(
            required <= passed
            and all(row["status"] == "passed" for row in rows)
            and before
            and before == after
            and unchanged
        ),
        "publication_authorized": False,
        "deployment_enabled": False,
        "live_provider_qualification": False,
        "remote_execution_performed": False,
        "remaining": [
            "Manual accessibility and visual review",
            "Data distribution rights and public recovery asset review",
            "Live providers and hosted permissions/zero-cost qualification",
            "Durable remote retention and actual annual expiry",
            "Persistent storage budget and explicit owner approval",
        ],
        "staged_candidate_reused": True,
    }


def execute(root, output, *, staged_production=None, expected_production=None):
    from pipeline.v2 import release_transport
    from pipeline.v2.closeout import run_step
    from pipeline.v2.compact_release_audit import audit, load_report
    from pipeline.v2.deployment_plan import fingerprint
    from pipeline.v2.local_closeout import pins
    from pipeline.v2.static_qualification import Server, StaticFiles
    from pipeline.v2.weekly_projection import validate_delivery
    from pipeline.v2.weekly_rehearsal import seed_inputs

    rows = []
    front = root / "frontend"
    py = sys.executable
    before = after = None
    proof = None
    unchanged = False

    def check(name, command, cwd=root, required=()):
        print(f"Running {name}", flush=True)
        row = run_step(name, command, cwd, output, 2400, required)
        rows.append(row)
        print(row["status"], flush=True)
        return row["status"] == "passed"

    def block(name, exc):
        rows.append({"name": name, "status": "blocked", "reason": str(exc)})

    class MountedFiles(StaticFiles):
        def translate_path(self, path):
            relative = relative_request(path)
            if relative is None:
                return str(Path(self.directory) / "__outside_review__")
            return super().translate_path(relative)

    try:
        protected = pins(root)
        check("python-lint", [py, "-m", "ruff", "check", "."])
        check(
            "python-format",
            [
                py,
                "-m",
                "black",
                "--check",
                "pipeline/v2/production_qualification.py",
                "tests/test_production_qualification.py",
            ],
        )
        check("python-tests", [py, "-m", "pytest", "-m", "not legacy_db", "-q"])
        tests = sorted(str(p) for p in (front / "tests").glob("*.test.mjs"))
        if tests:
            check("frontend-tests", ["node", "--test", *tests], front)
        else:
            block("frontend-tests", "No frontend tests")
        check("frontend-lint", ["npm", "run", "lint"], front)
        check("hosted-seed", [py, "-m", "pipeline.v2.hosted_recovery", "seed-manifest"])
        check("hosted-gate", [py, "-m", "pipeline.v2.hosted_recovery", "run"])
        check("storage", [py, "-m", "pipeline.v2.local_closeout", "status"])
        asset, site = seed_inputs(root)
        seed = json.loads((asset.parent / "seed.json").read_bytes())
        transport = seed["transport"]
        is_production = staged_production is not None
        expected_candidate = protected["candidate"]
        if is_production:
            from pipeline.v2.production_release import source_rights

            original_tree, _ = fingerprint(site)
            stage = staged_production.absolute()
            if (
                stage.parent != root / ".review"
                or any(p.is_symlink() for p in (stage, *stage.parents))
                or not stage.is_dir()
            ):
                raise ValueError(
                    "Production stage must be a direct real review directory"
                )
            site = stage / "site"
            report = load_report(stage / "delivery.json")
            if (
                report.get("source_candidate_id") != protected["candidate"]
                or report.get("source_candidate_sha256") != original_tree
            ):
                raise ValueError(
                    "Production stage differs from qualified private source"
                )
            source_rights(
                stage / "website-rights.json",
                report["website_rights_sha256"],
                protected["candidate"],
                original_tree,
            )
            expected_candidate = report["candidate_id"]
        else:
            report = load_report(site.parent / "delivery.json")
        before, _ = fingerprint(site)
        if is_production and before != expected_production:
            raise ValueError(
                "Production candidate differs from independently pinned tree"
            )
        event = fixtures(report)
        audited = audit(
            site,
            report,
            expected_candidate,
            production=is_production,
            allow_replay_omissions=report["missing_features"],
        )
        if audited["candidate_sha256"] != before:
            raise ValueError("Candidate fingerprint mismatch")
        if audited["build_bytes"] > 250_000_000:
            raise ValueError("Candidate exceeds preferred delivery budget")
        with tempfile.TemporaryDirectory(dir=output) as tmp:
            restored = Path(tmp).resolve(strict=True) / "restored"
            release_transport.restore(
                asset, transport["asset_sha256"], transport["bundle_id"], restored
            )
            checkpoint = json.loads((restored / "state/checkpoint.json").read_bytes())
            validate_delivery(seed["offline_qualification"], checkpoint)
            if (
                checkpoint["snapshot"] != protected["snapshot"]
                or seed["offline_qualification"]["events"] != report["events"]
                or seed["offline_qualification"]["snapshot_id"] != report["snapshot_id"]
            ):
                raise ValueError("Seed projection differs from staged candidate")
            rows.append({"name": "recovery", "status": "passed"})
        proof = {
            "candidate_id": report["candidate_id"],
            "sha256": before,
            "bytes": audited["build_bytes"],
            "snapshot": report["snapshot_id"],
            "full_snapshot": seed["snapshot"],
            "events": len(report["events"]),
            "missing_features": report["missing_features"],
        }
        rows.append({"name": "compact-integrity", "status": "passed"})
        (output / "delivery.json").write_text(json.dumps(report, indent=2))
        check(
            "rights-inventory",
            [
                py,
                "-m",
                "pipeline.v2.rights_inventory",
                "--report-only",
                "--build",
                str(site),
            ],
        )
        with Server(
            ("127.0.0.1", 4174), partial(MountedFiles, directory=str(site))
        ) as server:
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                check(
                    "browser",
                    [
                        "node",
                        "scripts/production-browser.mjs",
                        PREFIX,
                        event,
                        "all",
                        str(output / "browser"),
                    ],
                    front,
                )
                check(
                    "experience",
                    [
                        "node",
                        "scripts/production-experience.mjs",
                        PREFIX,
                        event,
                        str(output / "experience"),
                    ],
                    front,
                )
            finally:
                server.shutdown()
                thread.join()
        after, _ = fingerprint(site)
        unchanged = pins(root) == protected
    except (OSError, ValueError, RuntimeError, KeyError, TypeError) as exc:
        block("qualification", exc)
    report = summarize(rows, before, after, proof, unchanged)
    if any(row["status"] != "passed" for row in rows):
        report["local_qualification_passed"] = False
    (output / "report.json").write_text(json.dumps(report, indent=2) + "\n")
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--offline-confirmed", action="store_true")
    parser.add_argument("--staged-production", type=Path)
    parser.add_argument("--expected-production")
    args = parser.parse_args()
    if bool(args.staged_production) != bool(args.expected_production):
        parser.error(
            "Supply both the staged production directory and independent tree pin"
        )
    if not args.apply:
        print("Preview only. No files, provider calls or remote changes.")
        return 0
    if not args.offline_confirmed:
        parser.error("Stop all acquisition and development processes first")
    review = ROOT / ".review"
    if review.is_symlink() or not review.is_dir():
        parser.error("Expected existing real .review directory")
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    output = review / ("production-" + stamp)
    output.mkdir(exist_ok=False)
    from pipeline.v2.expired_retention import locked
    from pipeline.v2.recovery_objects import store_lock

    with locked(ROOT, True), store_lock(review):
        result = execute(
            ROOT,
            output,
            staged_production=args.staged_production,
            expected_production=args.expected_production,
        )
    print(json.dumps(result | {"evidence": str(output)}, indent=2))
    return int(not result["local_qualification_passed"])


if __name__ == "__main__":
    raise SystemExit(main())
