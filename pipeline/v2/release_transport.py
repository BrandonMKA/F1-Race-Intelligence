"""Pack and restore reviewed recovery bundles; never upload or deploy."""

import argparse
import hashlib
import json
import re
import shutil
import stat
import tempfile
import zipfile
from pathlib import Path, PurePosixPath

from pipeline.v2.durable_bundle import check_bundle, checked, vacant

ASSET_LIMIT = 2 * 1024**3 - 1
EXPANDED_LIMIT = 2_110_000_000
MEMBER_LIMIT = 200_000


def sha(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def pack(bundle, bundle_id, output, *, verify=None):
    bundle = checked(bundle)
    output = vacant(output, bundle)
    report = check_bundle(bundle, bundle_id, verify=verify)
    with tempfile.TemporaryDirectory(dir=output.parent) as scratch:
        asset = Path(scratch) / "asset.zip"
        with zipfile.ZipFile(asset, "w", compression=zipfile.ZIP_STORED) as archive:
            for path in sorted(bundle.rglob("*")):
                checked(path)
                if path.is_file():
                    archive.write(path, path.relative_to(bundle).as_posix())
        if asset.stat().st_size > ASSET_LIMIT:
            raise ValueError("Release asset exceeds transport budget")
        checksum = sha(asset)
        restore(asset, checksum, bundle_id, Path(scratch) / "verified", verify=verify)
        if check_bundle(bundle, bundle_id, verify=verify) != report:
            raise ValueError("Bundle changed during packing")
        vacant(output, bundle)
        asset.rename(output)
    return dict(
        asset_sha256=checksum,
        bundle_id=bundle_id,
        bytes=output.stat().st_size,
        publication_authorized=False,
    )


def restore(asset, expected, bundle_id, output, *, verify=None):
    asset = checked(asset)
    output = vacant(output, asset)
    if (
        not asset.is_file()
        or asset.stat().st_size > ASSET_LIMIT
        or not re.fullmatch("[a-f0-9]{64}", expected)
        or sha(asset) != expected
    ):
        raise ValueError("Unexpected release asset")
    with tempfile.TemporaryDirectory(dir=output.parent) as scratch:
        target = Path(scratch) / "bundle"
        target.mkdir()
        with zipfile.ZipFile(asset) as archive:
            entries = archive.infolist()
            if (
                len(entries) > MEMBER_LIMIT
                or sum(e.file_size for e in entries) > EXPANDED_LIMIT
            ):
                raise ValueError("Expanded asset exceeds transport budget")
            seen = set()
            for entry in entries:
                name = entry.filename
                path = PurePosixPath(name)
                mode = stat.S_IFMT(entry.external_attr >> 16)
                if (
                    not path.parts
                    or path.is_absolute()
                    or "\\" in name
                    or ":" in name
                    or path.as_posix() != name
                    or ".." in path.parts
                    or name.casefold() in seen
                    or entry.is_dir()
                    or mode not in (0, stat.S_IFREG)
                    or (
                        name != "bundle.json"
                        and path.parts[0] not in ("state", "detail")
                    )
                ):
                    raise ValueError("Unsafe archive member")
                seen.add(name.casefold())
                dest = target.joinpath(*path.parts)
                dest.parent.mkdir(parents=True, exist_ok=True)
                with archive.open(entry) as src, dest.open("xb") as out:
                    shutil.copyfileobj(src, out, length=1024 * 1024)
        report = check_bundle(target, bundle_id, verify=verify)
        if sha(asset) != expected:
            raise ValueError("Asset changed during restoration")
        vacant(output, asset)
        target.rename(output)
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="action", required=True)
    for action in ("pack", "restore"):
        command = sub.add_parser(action)
        command.add_argument("--bundle-id", required=True)
        command.add_argument("--output", type=Path, required=True)
        if action == "pack":
            command.add_argument("--bundle", type=Path, required=True)
        else:
            command.add_argument("--asset", type=Path, required=True)
            command.add_argument("--asset-sha256", required=True)
    args = parser.parse_args()
    if args.action == "pack":
        result = pack(args.bundle, args.bundle_id, args.output)
    else:
        result = restore(args.asset, args.asset_sha256, args.bundle_id, args.output)
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
