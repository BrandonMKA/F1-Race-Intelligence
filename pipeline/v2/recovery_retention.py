"""Independently restore protected remote recovery assets; never delete them."""

import argparse
import hashlib
import json
import tempfile
from pathlib import Path

from pipeline.v2 import hosted_recovery as hosted


def verify_protected(remote, work, *, restore=hosted.restored_entry, rebuild=None):
    """Return an exact, stale-head-sensitive review of eligible remote assets."""
    if rebuild is None:
        from pipeline.v2.weekly_cycle import baseline_snapshot

        rebuild = baseline_snapshot
    head = remote.head()
    pointer = hosted.validate_pointer(remote.read(head))
    plan = hosted.retention(pointer)
    protected = set(plan["protected_tags"])
    verified = []
    for row in pointer["history"]:
        if row["tag"] not in protected:
            continue
        with tempfile.TemporaryDirectory(dir=work, prefix="recovery-check-") as temp:
            space = Path(temp).resolve(strict=True)
            asset = space / "recovery.zip"
            remote.download(row, asset)
            checkpoint = restore(asset, row, space / "restored")
            hosted.require(
                checkpoint["snapshot"] == row["snapshot"], "Restore snapshot mismatch"
            )
            snapshot = rebuild(space / "restored", space / "rebuilt")
            hosted.require(
                snapshot.name == row["snapshot"], "Warehouse reconstruction mismatch"
            )
            verified.append(
                dict(
                    tag=row["tag"],
                    asset_sha256=row["asset_sha256"],
                    snapshot=row["snapshot"],
                )
            )
    releases = remote.releases()
    known = {r["tag"] for r in pointer["history"]}
    orphans = sorted(r["tag_name"] for r in releases if r["tag_name"] not in known)
    reviewed = []
    absent = []
    for row in pointer["history"]:
        if row["tag"] not in plan["eligible_for_review"]:
            continue
        matches = [r for r in releases if r["tag_name"] == row["tag"]]
        if not matches:
            absent.append(row["tag"])
            continue
        hosted.require(len(matches) == 1, "Ambiguous retention release")
        release = matches[0]
        assets = release["assets"]
        hosted.require(
            not release["draft"]
            and release["prerelease"]
            and len(assets) == 1
            and assets[0]["name"] == "recovery.zip"
            and assets[0]["size"] == row["bytes"]
            and assets[0]["state"] == "uploaded",
            "Unexpected retention release contents",
        )
        reviewed.append(row)
    hosted.require(
        remote.head() == head and remote.read(head) == pointer,
        "Remote pointer changed during verification",
    )
    distinct = {r["snapshot"] for r in verified}
    result = dict(
        head=head,
        pointer_revision=pointer["revision"],
        verified=verified,
        protected_tags=sorted(protected),
        eligible_for_review=reviewed if len(distinct) >= 3 else [],
        absent_tags=absent,
        orphan_tags_preserved=orphans,
        blocked=(
            [] if len(distinct) >= 3 else ["Need three distinct restored snapshots"]
        ),
        deletion_authorized=False,
        deletion_performed=False,
    )
    result["review_id"] = hashlib.sha256(
        json.dumps(result, sort_keys=True).encode()
    ).hexdigest()
    return result


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--repo", required=True)
    p.add_argument(
        "--apply", action="store_true", help="Permit read-only remote downloads"
    )
    a = p.parse_args()
    if not a.apply:
        print("Preview only. No GitHub requests or downloads.")
        return
    remote = hosted.GitHub(a.repo)
    remote.verify_repository()
    with tempfile.TemporaryDirectory(prefix="f1-remote-retention-") as temp:
        print(
            json.dumps(
                verify_protected(remote, Path(temp).resolve(strict=True)), indent=2
            )
        )


if __name__ == "__main__":
    main()
