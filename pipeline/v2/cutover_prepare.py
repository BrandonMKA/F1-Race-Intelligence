"""Prepare a pinned cutover dossier without granting publication rights."""

import argparse
import hashlib
import json
import zipfile
from pathlib import Path

from pipeline.v2.deployment_closeout import plan, require
from pipeline.v2.rights_inventory import inventory

ROOT = Path(__file__).resolve().parents[2]
MONACO = "2026-06-race"


def replay_policy(missing):
    require(isinstance(missing, list), "Invalid replay omissions")
    require(missing in ([], [MONACO]), "Unexpected replay omission")
    return {"allowed": [MONACO], "observed": missing, "scope": "replay only"}


def archive_inventory(asset):
    """Inspect archive metadata without extraction or public transfer."""
    with zipfile.ZipFile(asset) as archive:
        rows = archive.infolist()
        names = [row.filename for row in rows]
        require(len(names) == len(set(names)), "Duplicate archive entry")
        groups = {}
        for row in rows:
            parts = row.filename.split("/")
            require(
                not row.filename.startswith("/")
                and ".." not in parts
                and "\\" not in row.filename,
                "Unsafe archive path",
            )
            key = parts[0]
            group = groups.setdefault(key, {"files": 0, "bytes": 0})
            group["files"] += 1
            group["bytes"] += row.file_size
    return {"groups": groups, "distribution_approved": False}


def prepare(root, evidence, remote=False):
    readiness = plan(root, evidence, remote)
    candidate = readiness["candidate"]
    policy = replay_policy(candidate["missing_features"])
    review = root / ".review"
    site = review / "two-season-qualified/site"
    asset = review / "weekly-seed/recovery.zip"
    rights = inventory(site)
    require(not rights["problems"], "Rights inventory incomplete")
    recovery = archive_inventory(asset)
    with asset.open("rb") as stream:
        checksum = hashlib.file_digest(stream, "sha256").hexdigest()
    require(
        checksum == readiness["seed"]["asset_sha256"],
        "Recovery changed during inventory",
    )
    return {
        "readiness": readiness,
        "replay_policy": policy,
        "website_rights": rights,
        "recovery_rights": recovery,
        "clearances": {
            name: {"approved": False, "evidence_sha256": None}
            for name in readiness["owner_clearances_required"]
        },
        "publication_authorized": False,
        "remote_mutation_authorized": False,
        "legacy_retirement_authorized": False,
        "retention_deletion_authorized": False,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--inspect-remote", action="store_true")
    parser.add_argument("--evidence", type=Path)
    args = parser.parse_args()
    if not args.apply:
        print("Preview only. No writes or remote requests.")
        return 0
    if args.evidence is None:
        parser.error("Supply qualification evidence")
    try:
        result = prepare(ROOT, args.evidence.absolute(), args.inspect_remote)
    except (OSError, ValueError, KeyError, TypeError, zipfile.BadZipFile) as exc:
        print(json.dumps({"status": "blocked", "error": str(exc)}))
        return 1
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
