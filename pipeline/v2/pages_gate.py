"""Check exact Pages candidate bytes without granting publication permission."""

import argparse
import hashlib
import json
import re
from pathlib import Path

from pipeline.v2.deployment_plan import fingerprint
from pipeline.v2.release_audit import inspect_build


def review(build, expected, audit=inspect_build):
    if not re.fullmatch(r"[0-9a-f]{64}", expected):
        raise ValueError("Expected an exact reviewed SHA-256")
    before, files = fingerprint(build)
    if before != expected:
        raise ValueError("Candidate fingerprint mismatch")
    result = audit(build)
    after, _ = fingerprint(build)
    if before != after:
        raise ValueError("Candidate changed during audit")
    blocked = [row["check"] for row in result["checks"] if row["status"] != "pass"]
    size = sum((Path(build) / name).stat().st_size for name in files)
    if size >= 500_000_000:
        blocked.append("pages_hard_budget")
    return {
        "candidate_sha256": before,
        "files": len(files),
        "bytes": size,
        "blocked_checks": blocked,
        "audit_ready": result.get("release_ready") is True,
        "ready": result.get("release_ready") is True and not blocked,
    }


CLEARANCES = {
    "rights_and_attribution",
    "security_review",
    "browser_accessibility_performance",
    "hosted_cost_and_rollback",
    "owner_release_approval",
    "roster_gap_review",
}


def production_review(build, expected, proof, proof_hash):
    """Require a separately pinned owner dossier and independent compact audit."""
    from pipeline.v2.compact_release_audit import audit

    if proof.is_symlink() or proof.resolve().is_relative_to(build.resolve()):
        raise ValueError("Release dossier must be outside the site")
    raw = proof.read_bytes()
    if hashlib.sha256(raw).hexdigest() != proof_hash:
        raise ValueError("Unapproved release dossier")
    doc = json.loads(raw)
    if doc["candidate_sha256"] != expected or fingerprint(build)[0] != expected:
        raise ValueError("Production tree differs from owner approval")
    approvals = doc["approvals"]
    if set(approvals) != CLEARANCES or any(
        entry.get("approved") is not True
        or not re.fullmatch(r"[a-f0-9]{64}", entry.get("evidence_sha256", ""))
        for entry in approvals.values()
    ):
        raise ValueError("Incomplete owner clearance record")
    from pipeline.v2.release_policy import production_omissions

    delivery = doc["delivery"]
    omissions = production_omissions(delivery.get("omitted_replay", []))
    rights_pin = delivery.get("website_rights_sha256")
    if rights_pin is not None and (
        not re.fullmatch(r"[a-f0-9]{64}", rights_pin)
        or approvals["rights_and_attribution"]["evidence_sha256"] != rights_pin
    ):
        raise ValueError("Final dossier does not bind the website rights decision")
    result = audit(
        build,
        delivery,
        doc["candidate_id"],
        production=True,
        allow_replay_omissions=omissions,
    )
    if result["candidate_sha256"] != expected or fingerprint(build)[0] != expected:
        raise ValueError("Changed production tree")
    return dict(ready=True, candidate_sha256=expected, bytes=result["build_bytes"])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--build", required=True, type=Path)
    parser.add_argument("--expected", required=True)
    parser.add_argument("--dossier", type=Path)
    parser.add_argument("--dossier-sha256")
    args = parser.parse_args()
    if bool(args.dossier) != bool(args.dossier_sha256):
        parser.error("Provide both the approval dossier and its independent pin")
    try:
        if args.dossier:
            report = production_review(
                args.build, args.expected, args.dossier, args.dossier_sha256
            )
        else:
            report = review(args.build, args.expected)
    except (OSError, ValueError, KeyError, TypeError) as exc:
        print(json.dumps({"ready": False, "error": str(exc)}))
        return 1
    print(json.dumps(report, indent=2))
    return int(not report["ready"])


if __name__ == "__main__":
    raise SystemExit(main())
