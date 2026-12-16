"""Copy pinned recovery inputs locally, independently of hosted artifact expiry."""

import argparse
import hashlib
import json
import shutil
import tempfile
from pathlib import Path

from pipeline.v2.deployment_plan import fingerprint as detail_fingerprint
from pipeline.v2.rollback_drill import FILES, fingerprint, restore_copy

LIMIT = 2_000_000_000


def canonical(record):
    return json.dumps(record, sort_keys=True, separators=(",", ":")).encode()


def checked(path):
    path = Path(path).absolute()
    if any(p.is_symlink() for p in (path, *path.parents)):
        raise ValueError("Symbolic link in recovery path")
    return path


def inventory(state, detail, expected_detail, *, verify=None):
    state, detail = checked(state), checked(detail)
    if verify is None:
        from pipeline.v2.weekly_gate import restore

        verify = restore
    verify(state)
    state_files = fingerprint(state)
    detail_hash, files = detail_fingerprint(detail)
    if detail_hash != expected_detail:
        raise ValueError("Detail does not match reviewed fingerprint")
    size = sum((detail / name).stat().st_size for name in files)
    if size > LIMIT:
        raise ValueError("Detail exceeds local 2 GB allowance")
    record = dict(
        schema=1,
        state=state_files,
        detail_sha256=detail_hash,
        detail_files=files,
        detail_bytes=size,
        publication_authorized=False,
    )
    return dict(record, bundle_id=hashlib.sha256(canonical(record)).hexdigest())


def vacant(destination, *sources):
    dest = checked(destination)
    if dest.exists() or not dest.parent.is_dir():
        raise ValueError("Destination must be new with an existing parent")
    for source in sources:
        source = checked(source)
        if dest == source or source in dest.parents or dest in source.parents:
            raise ValueError("Recovery destination overlaps source")
    return dest


def check_bundle(bundle, expected, *, verify=None):
    bundle = checked(bundle)
    if set(p.name for p in bundle.iterdir()) != {"state", "detail", "bundle.json"}:
        raise ValueError("Unexpected bundle contents")
    report = json.loads(checked(bundle / "bundle.json").read_bytes())
    if set(p.name for p in checked(bundle / "state").iterdir()) != set(FILES):
        raise ValueError("Unexpected state files")
    current = inventory(
        bundle / "state", bundle / "detail", report["detail_sha256"], verify=verify
    )
    if report != current or current["bundle_id"] != expected:
        raise ValueError("Bundle does not match independently retained ID")
    return current


def copy_inputs(state, detail, target, report, *, verify=None):
    restore_copy(state, target / "state", verify=verify)
    (target / "detail").mkdir()
    for name in report["detail_files"]:
        dest = target / "detail" / name
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(checked(detail / name), dest)
    (target / "bundle.json").write_bytes(canonical(report) + b"\n")
    check_bundle(target, report["bundle_id"], verify=verify)


def export_bundle(state, detail, expected_detail, destination, *, verify=None):
    state, detail = checked(state), checked(detail)
    dest = vacant(destination, state, detail)
    report = inventory(state, detail, expected_detail, verify=verify)
    with tempfile.TemporaryDirectory(dir=dest.parent) as scratch:
        target = Path(scratch) / "bundle"
        target.mkdir()
        copy_inputs(state, detail, target, report, verify=verify)
        if inventory(state, detail, expected_detail, verify=verify) != report:
            raise ValueError("Inputs changed during backup")
        vacant(dest, state, detail)
        target.rename(dest)
    return report


def restore_bundle(bundle, expected, destination, *, verify=None):
    bundle = checked(bundle)
    dest = vacant(destination, bundle)
    report = check_bundle(bundle, expected, verify=verify)
    with tempfile.TemporaryDirectory(dir=dest.parent) as scratch:
        target = Path(scratch) / "bundle"
        target.mkdir()
        copy_inputs(bundle / "state", bundle / "detail", target, report, verify=verify)
        check_bundle(bundle, expected, verify=verify)
        vacant(dest, bundle)
        target.rename(dest)
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="action", required=True)
    for action in ("inspect", "export"):
        command = sub.add_parser(action)
        command.add_argument("--state", type=Path, required=True)
        command.add_argument("--detail", type=Path, required=True)
        command.add_argument("--detail-sha256", required=True)
        if action == "export":
            command.add_argument("--output", type=Path, required=True)
    for action in ("verify", "restore"):
        command = sub.add_parser(action)
        command.add_argument("--bundle", type=Path, required=True)
        command.add_argument("--bundle-id", required=True)
        if action == "restore":
            command.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.action == "inspect":
        report = inventory(args.state, args.detail, args.detail_sha256)
    elif args.action == "export":
        report = export_bundle(args.state, args.detail, args.detail_sha256, args.output)
    elif args.action == "verify":
        report = check_bundle(args.bundle, args.bundle_id)
    else:
        report = restore_bundle(args.bundle, args.bundle_id, args.output)
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
