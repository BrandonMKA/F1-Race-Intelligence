"""Read-only cutover readiness; never authorize, publish or retire services."""

import argparse
import hashlib
import json
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
REPO = "BrandonMKA/F1-Race-Intelligence"
REQUIRED = {
    "python-lint",
    "python-format",
    "python-tests",
    "frontend-tests",
    "frontend-lint",
    "hosted-seed",
    "hosted-gate",
    "storage",
    "recovery",
    "compact-integrity",
    "rights-inventory",
    "browser",
    "experience",
}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def read_json(path):
    require(path.is_file() and not path.is_symlink(), f"Unsafe input: {path.name}")
    return json.loads(path.read_bytes())


def validate_local(report, delivery, tree, size):
    checks = report["checks"]
    require(
        len({r["name"] for r in checks}) == len(checks)
        and {r["name"] for r in checks} >= REQUIRED
        and all(r["status"] == "passed" for r in checks),
        "Incomplete local qualification",
    )
    require(
        all(
            report.get(k) is True
            for k in (
                "local_qualification_passed",
                "candidate_unchanged",
                "protected_state_unchanged",
                "staged_candidate_reused",
            )
        ),
        "Local qualification not established",
    )
    require(
        report.get("publication_authorized") is False
        and report.get("deployment_enabled") is False,
        "Unexpected qualification authorization",
    )
    candidate = report["candidate"]
    require(
        candidate["sha256"] == tree
        and candidate["bytes"] == size == delivery["bytes"]
        and candidate["candidate_id"] == delivery["candidate_id"]
        and candidate["snapshot"] == delivery["snapshot_id"]
        and candidate["missing_features"] == delivery["missing_features"],
        "Candidate differs from qualified evidence",
    )
    return candidate


def blockers(delivery, manifest):
    result = []
    if delivery.get("private_review_only") is not False:
        result.append("Private-review candidate; production staging required")
    from pipeline.v2.release_policy import production_omissions

    try:
        omissions = production_omissions(delivery.get("omitted_replay", []))
        if omissions != delivery.get("missing_features", []):
            raise ValueError("Inconsistent omissions")
    except (TypeError, ValueError):
        result.append("Unapproved or inconsistent replay omission")
    if manifest.get("public_release_authorized") is not True:
        result.append("Snapshot public-release authorization absent")
    return result


def gh_get(endpoint):
    result = subprocess.run(
        ["gh", "api", "--method", "GET", endpoint],
        capture_output=True,
        text=True,
        timeout=60,
        check=True,
    )
    return json.loads(result.stdout)


def inspect_remote(get=gh_get):
    base = f"repos/{REPO}"
    repo = get(base)
    require(repo["full_name"] == REPO, "Unexpected remote repository")
    workflows = get(base + "/actions/workflows?per_page=100")
    require(
        workflows["total_count"] == len(workflows["workflows"]),
        "Workflow inventory incomplete",
    )
    return {
        "repository": REPO,
        "public": repo.get("visibility") == "public",
        "default_branch": repo["default_branch"],
        "pages_enabled": repo["has_pages"],
        "archived": repo["archived"],
        "workflows": [
            {k: w[k] for k in ("path", "state")} for w in workflows["workflows"]
        ],
        "zero_cost_verified": False,
        "write_permissions_verified": False,
    }


def plan(root, evidence, remote=False, *, staged_production=None):
    from pipeline.v2.compact_release_audit import audit, load_report
    from pipeline.v2.deployment_plan import fingerprint
    from pipeline.v2.hosted_recovery import entry
    from pipeline.v2.pages_gate import CLEARANCES
    from pipeline.v2.release_transport import sha

    review = root / ".review"
    require(review.is_dir() and not review.is_symlink(), "Unsafe review directory")
    require(
        evidence.parent == review and not evidence.is_symlink(),
        "Evidence must be a direct .review child",
    )
    report = read_json(evidence / "report.json")
    delivery = read_json(evidence / "delivery.json")
    staged = (
        staged_production.absolute()
        if staged_production is not None
        else review / "two-season-qualified"
    )
    require(staged.parent == review, "Stage must be a direct .review child")
    site = staged / "site"
    require(not staged.is_symlink() and not site.is_symlink(), "Unsafe staged site")
    require(delivery == load_report(staged / "delivery.json"), "Delivery changed")
    tree, files = fingerprint(site)
    size = sum((site / name).stat().st_size for name in files)
    candidate = validate_local(report, delivery, tree, size)
    audit(
        site,
        delivery,
        delivery["candidate_id"],
        production=staged_production is not None,
        allow_replay_omissions=delivery["missing_features"],
    )
    manifest = read_json(site / "data/manifest.json")
    seed_dir = review / "weekly-seed"
    require(not seed_dir.is_symlink(), "Unsafe seed directory")
    seed = read_json(seed_dir / "seed.json")
    row = entry(
        seed["transport"],
        dict(snapshot=seed["snapshot"], candidate_seasons=seed["protected"]),
    )
    asset = seed_dir / "recovery.zip"
    require(asset.is_file() and not asset.is_symlink(), "Unsafe seed archive")
    require(
        asset.stat().st_size == row["bytes"]
        and sha(asset) == row["asset_sha256"]
        and row["snapshot"] == candidate["full_snapshot"],
        "Seed changed",
    )
    require(fingerprint(site)[0] == tree, "Site changed during review")
    return {
        "candidate": candidate,
        "seed": row,
        "qualification_report_sha256": hashlib.sha256(
            (evidence / "report.json").read_bytes()
        ).hexdigest(),
        "production_blockers": blockers(delivery, manifest),
        "owner_clearances_required": sorted(CLEARANCES),
        "remote": inspect_remote() if remote else "not inspected",
        "additional_blockers": [
            "Public site AND recovery archive distribution rights",
            "Manual visual/accessibility review and security review",
            "Hosted cost, live provider and rollback qualification",
            "Remote retention and annual expiry execution",
            "Production candidate artifact source and owner approval",
        ],
        "legacy_retirement": {
            "Vercel": "retain until hosted site and rollback verified",
            "Render": "retain until no production API dependency verified",
            "Neon": "retain until independent export/restore and dependency review",
        },
        "publication_authorized": False,
        "deployment_enabled": False,
        "legacy_retirement_authorized": False,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--evidence", type=Path)
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--inspect-remote", action="store_true")
    parser.add_argument("--staged-production", type=Path)
    args = parser.parse_args()
    if not args.apply:
        print("Preview only. No local writes or remote requests.")
        return 0
    if args.evidence is None:
        parser.error("Supply the exact production qualification evidence directory")
    evidence = args.evidence.absolute()
    try:
        result = plan(
            ROOT,
            evidence,
            args.inspect_remote,
            staged_production=args.staged_production,
        )
    except (
        OSError,
        ValueError,
        KeyError,
        TypeError,
        subprocess.SubprocessError,
    ) as exc:
        print(
            json.dumps(
                {
                    "status": "blocked",
                    "error": str(exc),
                    "publication_authorized": False,
                },
                indent=2,
            )
        )
        return 1
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
