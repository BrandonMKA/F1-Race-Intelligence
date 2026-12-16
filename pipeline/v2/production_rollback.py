"""Verify a retained production rollback pair without changing hosted state."""

import argparse
import json
import tempfile
from pathlib import Path

from pipeline.v2 import hosted_recovery, production_release
from pipeline.v2.release_transport import sha


def verify_pair(asset, asset_pin, expected, dossier_pin, recovery, row, work):
    """Restore the prior approved site AND matching analytical warehouse."""
    hosted_recovery.validate_entry(row)
    production_release.unpack(
        asset, asset_pin, expected, dossier_pin, work / "site-proof"
    )
    doc = json.loads((work / "site-proof/approval.json").read_bytes())
    full = doc["delivery"].get("full_snapshot", doc["delivery"]["snapshot_id"])
    if row["snapshot"] != full:
        raise ValueError("Rollback website and recovery snapshot disagree")
    if sha(recovery) != row["asset_sha256"]:
        raise ValueError("Rollback recovery checksum differs")
    hosted_recovery.restored_entry(recovery, row, work / "recovery-proof")
    from pipeline.v2.weekly_cycle import baseline_snapshot

    if baseline_snapshot(work / "recovery-proof", work / "rebuilt").name != full:
        raise ValueError("Rollback warehouse reconstruction differs")
    return dict(
        candidate_sha256=expected,
        dossier_sha256=dossier_pin,
        asset_sha256=asset_pin,
        recovery_sha256=row["asset_sha256"],
        full_snapshot=full,
        independent_restore=True,
        deployment_performed=False,
        remote_mutation_authorized=False,
    )


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--asset", type=Path, required=True)
    p.add_argument("--asset-sha256", required=True)
    p.add_argument("--expected", required=True)
    p.add_argument("--dossier-sha256", required=True)
    p.add_argument("--recovery", type=Path, required=True)
    p.add_argument("--recovery-entry", type=Path, required=True)
    p.add_argument("--entry-sha256", required=True)
    p.add_argument("--apply", action="store_true")
    a = p.parse_args()
    if not a.apply:
        print("Preview only. No extraction, deployment or remote requests.")
        return
    row = production_release.pinned_json(a.recovery_entry, a.entry_sha256)
    with tempfile.TemporaryDirectory(prefix="f1-rollback-") as temp:
        print(
            json.dumps(
                verify_pair(
                    a.asset,
                    a.asset_sha256,
                    a.expected,
                    a.dossier_sha256,
                    a.recovery,
                    row,
                    Path(temp).resolve(strict=True),
                ),
                indent=2,
            )
        )


if __name__ == "__main__":
    main()
