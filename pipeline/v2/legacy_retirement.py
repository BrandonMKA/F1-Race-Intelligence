"""Service-by-service retirement authorization gate; no vendor mutation API."""

import argparse
import json
from pathlib import Path

from pipeline.v2.production_release import HEX, pinned_json, require

COMMON = {"hosted_site_smoke", "production_rollback", "owner_service_approval"}
REQUIRED = {
    "Vercel": COMMON | {"domain_and_traffic_migrated", "previous_site_retained"},
    "Render": COMMON | {"no_api_consumers", "jobs_migrated_or_disabled"},
    "Neon": COMMON
    | {
        "independent_database_export_restore",
        "no_database_consumers",
        "backup_retention_and_access",
    },
}


def gate(service, candidate, dossier, pin):
    """Validate service-specific evidence for manual retirement, not execute it."""
    require(
        service in REQUIRED and HEX.fullmatch(candidate), "Invalid service or candidate"
    )
    doc = pinned_json(dossier, pin)
    require(
        doc.get("schema") == 1
        and doc.get("service") == service
        and doc.get("candidate_sha256") == candidate,
        "Retirement scope mismatch",
    )
    approvals = doc.get("approvals", {})
    require(set(approvals) == REQUIRED[service], "Incomplete retirement evidence")
    for name, record in approvals.items():
        require(
            record.get("approved") is True
            and HEX.fullmatch(record.get("evidence_sha256", ""))
            and bool(record.get("reviewed_by")),
            "Unapproved retirement evidence: " + name,
        )
    return dict(
        service=service,
        candidate_sha256=candidate,
        eligible_for_manual_owner_review=True,
        retirement_performed=False,
        remote_mutation_authorized=False,
    )


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--service", choices=sorted(REQUIRED), required=True)
    p.add_argument("--candidate-sha256", required=True)
    p.add_argument("--dossier", type=Path, required=True)
    p.add_argument("--dossier-sha256", required=True)
    p.add_argument("--apply", action="store_true")
    a = p.parse_args()
    if not a.apply:
        print("Preview only. Existing infrastructure remains untouched.")
        return
    print(
        json.dumps(
            gate(a.service, a.candidate_sha256, a.dossier, a.dossier_sha256), indent=2
        )
    )


if __name__ == "__main__":
    main()
