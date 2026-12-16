"""Fingerprint a local release candidate; never authorize or upload it."""

import argparse
import hashlib
import json
from pathlib import Path

from pipeline.v2.release_audit import inspect_build

ROOT = Path(__file__).resolve().parents[2]
TECHNICAL = {
    "build_inventory",
    "build_budget",
    "entrypoint",
    "relative_entry_assets",
    "snapshot_integrity",
}


def fingerprint(build):
    build = Path(build)
    if not build.is_dir() or build.is_symlink():
        raise ValueError("Expected a real build directory")
    files = {}
    for path in sorted(build.rglob("*")):
        if path.is_symlink():
            raise ValueError(f"Symbolic link: {path}")
        if path.is_dir():
            continue
        if not path.is_file():
            raise ValueError(f"Unsupported file: {path}")
        with path.open("rb") as stream:
            checksum = hashlib.file_digest(stream, "sha256").hexdigest()
        files[path.relative_to(build).as_posix()] = checksum
    if not files:
        raise ValueError("Empty build")
    encoded = json.dumps(files, sort_keys=True, separators=(",", ":")).encode()
    return hashlib.sha256(encoded).hexdigest(), files


def plan(build):
    before, files = fingerprint(build)
    audit = inspect_build(build)
    after, _ = fingerprint(build)
    if before != after:
        raise ValueError("Build changed during review; retry with an idle build")
    passed = {row["check"] for row in audit["checks"] if row["status"] == "pass"}
    return {
        "candidate_sha256": before,
        "files": files,
        "build_bytes": audit["build_bytes"],
        "technical_ready": passed >= TECHNICAL,
        "checks": audit["checks"],
        "publication_authorized": False,
        "deployment_enabled": False,
        "hosting_target": "GitHub Pages (pending eligibility and owner review)",
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--build", type=Path, default=ROOT / "frontend/dist")
    parser.add_argument("--compare", type=Path, help="Prior candidate JSON")
    args = parser.parse_args()
    try:
        report = plan(args.build)
        if args.compare:
            previous = json.loads(args.compare.read_text())
            report["matches_reviewed_candidate"] = (
                previous["candidate_sha256"] == report["candidate_sha256"]
                and previous["files"] == report["files"]
            )
        print(json.dumps(report, indent=2))
        return int(
            not report["technical_ready"]
            or not report.get("matches_reviewed_candidate", True)
        )
    except (OSError, ValueError, KeyError, TypeError) as exc:
        print(json.dumps({"error": str(exc), "deployment_enabled": False}))
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
