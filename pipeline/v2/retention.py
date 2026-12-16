"""Read-only storage audit by default. Apply only quarantines reviewed duplicates."""

import argparse
import fcntl
import gzip
import hashlib
import json
import os
import re
import secrets
import stat
import subprocess
import tempfile
from collections import Counter, defaultdict
from contextlib import contextmanager
from datetime import datetime
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path

from pipeline.v2.archive_audit import DATA_ERRORS, check_snapshot
from pipeline.v2.cache_storage import change
from pipeline.v2.capabilities import (
    check_history,
    coverage_counts,
    historical_events,
    verify_model,
    window,
)

ROOT = Path(__file__).resolve().parents[2]
REASONS = {
    "local-data/snapshots": "Immutable analytics and rollback history",
    "local-data/full-telemetry": "Original research measurements",
    "local-data": "Warehouse, migration backups, acquisition state and evidence",
    "frontend/telemetry-packed": "Replay coordinates and local research traces",
    "frontend/telemetry-local": "Legacy fallback, equivalence unqualified",
    "frontend/public/data": "Application and model inputs",
    "frontend/public/research-model.json": "Walk-forward model results",
    "frontend/public": "Artwork and research model",
    "frontend/dist/assets": "Generated app assets",
    "frontend/dist": "Static qualification and release audit input",
    "frontend/.review": "Browser qualification evidence",
    ".review": "Static review, recovery drill and referenced evidence",
    "cache": "FastF1 offline reproduction and download avoidance",
    "data": "Legacy exports and migration inputs",
    "weekly-state": "Refresh recovery",
    "generated": "Unknown generated dependencies",
    ".pytest_cache": "Test runner state",
    ".ruff_cache": "Lint runner state",
}
LOG = re.compile(
    r"\.review/closeout-\d{8}T\d{12}Z/"
    r"(?:python-lint|frontend-lint|python-tests|frontend-tests|"
    r"release_audit|rights_inventory|deployment_plan)\.log"
)
TEMP = re.compile(
    r"(^|/)(\.(candidate|delivery|snapshot|status)-|.*\.(part|tmp|wal|failed)$)"
)
DIRECTORY = os.O_DIRECTORY | os.O_NOFOLLOW


def digest(obj):
    return hashlib.sha256(json.dumps(obj, sort_keys=True).encode()).hexdigest()


def scan(root):
    files, unsafe = {}, []
    sizes = Counter()

    # Walk only project data trees. Never descend via an untrusted directory link.
    def visit(fd, parent):
        for name in sorted(os.listdir(fd)):
            path = f"{parent}/{name}" if parent else name
            if not any(
                path == k or path.startswith(k + "/") or k.startswith(path + "/")
                for k in REASONS
            ):
                continue
            info = os.stat(name, dir_fd=fd, follow_symlinks=False)
            if stat.S_ISDIR(info.st_mode):
                child = os.open(name, DIRECTORY, dir_fd=fd)
                try:
                    visit(child, path)
                finally:
                    os.close(child)
            elif stat.S_ISREG(info.st_mode):
                files[path] = info
                for k in REASONS:
                    if path == k or path.startswith(k + "/"):
                        sizes[k] += info.st_size
            else:
                unsafe.append(path)

    fd = os.open(root, DIRECTORY)
    try:
        visit(fd, "")
    finally:
        os.close(fd)
    return files, unsafe, sizes


@contextmanager
def directory(root, name):
    fd = os.open(root, DIRECTORY)
    try:
        for part in Path(name).parts:
            if part in ("/", ".."):
                raise ValueError("Outside repository")
            child = os.open(part, DIRECTORY, dir_fd=fd)
            os.close(fd)
            fd = child
        yield fd
    finally:
        os.close(fd)


def checksum_at(fd, name, info):
    with os.fdopen(
        os.open(name, os.O_RDONLY | os.O_NOFOLLOW, dir_fd=fd), "rb"
    ) as stream:
        if os.fstat(stream.fileno()) != info:
            raise ValueError("Files changed during inventory")
        return hashlib.file_digest(stream, "sha256").hexdigest()


def checksum(root, name, info):
    path = Path(name)
    with directory(root, path.parent) as fd:
        return checksum_at(fd, path.name, info)


def duplicates(root, files):
    groups = defaultdict(list)
    for name, info in files.items():
        if (
            info.st_size
            and info.st_nlink == 1
            and (
                name.startswith(
                    (
                        "local-data/snapshots/",
                        "frontend/public/data/",
                        "frontend/dist/",
                        ".review/",
                        "frontend/telemetry-local/",
                    )
                )
                or name.endswith(".duckdb")
            )
        ):
            groups[info.st_size].append(name)
    by_hash = defaultdict(list)
    for names in groups.values():
        if len(names) > 1:
            for name in names:
                by_hash[checksum(root, name, files[name])].append(name)
    return {key: paths for key, paths in by_hash.items() if len(paths) > 1}


def history(root, files, unsafe):
    result = {"verified": [], "blocked": [], "minimum": 3}
    if any(p.split("/")[0] in {"local-data", "frontend"} for p in unsafe):
        result["blocked"].append("Unsafe data path")
        return result
    snapshots = root / "local-data/snapshots"
    try:
        latest = json.loads((snapshots / "latest.json").read_bytes())["snapshot_id"]
        generations = {}
        histories = {}
        for name in sorted(files):
            if re.fullmatch("local-data/snapshots/[0-9a-f]{64}/manifest.json", name):
                folder = (root / name).parent
                manifest, events, *_ = check_snapshot(folder)
                if manifest["snapshot_id"] != folder.name:
                    raise ValueError("Snapshot directory mismatch")
                generations[folder.name] = datetime.fromisoformat(
                    manifest["generated_at"]
                )
                histories[folder.name] = coverage_counts(events)
                result["verified"].append(folder.name)
        staged, events, *_ = check_snapshot(root / "frontend/public/data")
        if latest not in result["verified"] or latest != staged["snapshot_id"]:
            raise ValueError("Current snapshot mismatch")
        result.update(
            current=latest,
            races=len(events),
            seasons=window(events),
            historical_events=historical_events(events),
            analytics_sha256=digest(coverage_counts(events)),
        )
        result["predecessors"] = sorted(
            key for key, dt in generations.items() if dt < generations[latest]
        )
        verify_model(root / "frontend/public/research-model.json", latest)
        for key in result["predecessors"]:
            check_history(histories[key], histories[latest])
        if len(result["predecessors"]) < 2:
            result["blocked"].append("Need current and two distinct predecessors")
    except DATA_ERRORS as exc:
        result["blocked"].append(str(exc))
    return result


def ignored(root, name):
    def git(*args):
        return subprocess.run(
            ["git", *args], cwd=root, capture_output=True, check=False
        )

    tracked = git("ls-files", "--", name)
    return (
        tracked.returncode == 0
        and not tracked.stdout
        and git("check-ignore", "-q", "--", name).returncode == 0
    )


def proposals(root, files, groups, unsafe):
    # Only orphaned duplicates qualify among closeout logs. A referenced
    # log must remain in place. Missing or malformed evidence fails closed.
    if unsafe:
        return []
    refs = set()
    summaries = set()
    for name in files:
        if name.startswith(".review/closeout-") and name.endswith("/summary.json"):
            try:
                record = json.loads((root / name).read_bytes())
                for row in record["checks"]:
                    if row.get("log"):
                        refs.add(Path(row["log"]).as_posix())
                summaries.add(Path(name).parent)
            except DATA_ERRORS:
                return []

    def referenced(name):
        return any(ref == name or ref.endswith("/" + name) for ref in refs)

    candidates = []
    for sha, names in groups.items():
        for name in names:
            if not LOG.fullmatch(name) or Path(name).parent not in summaries:
                continue
            kept = next(
                (
                    p
                    for p in names
                    if LOG.fullmatch(p)
                    and Path(p).name == Path(name).name
                    and referenced(p)
                ),
                None,
            )
            if kept and not referenced(name) and ignored(root, name):
                candidates.append(
                    dict(
                        path=name,
                        sha256=sha,
                        keep=kept,
                        bytes=files[name].st_size,
                        reason="Unreferenced identical closeout log",
                    )
                )
    # Ruff keeps binary cache entries under the exact tool version.
    tag = ".ruff_cache/CACHEDIR.TAG"
    if (
        tag in files
        and (root / tag).read_bytes() == b"Signature: 8a477f597d28d172789f06886806bc55"
    ):
        try:
            installed = version("ruff")
        except PackageNotFoundError:
            return candidates
        for name, info in files.items():
            match = re.fullmatch(r"\.ruff_cache/(\d+\.\d+\.\d+)/\d+", name)
            if (
                match
                and info.st_nlink == 1
                and re.fullmatch(r"\d+\.\d+\.\d+", installed)
                and tuple(map(int, match[1].split(".")))
                < tuple(map(int, installed.split(".")))
                and ignored(root, name)
            ):
                candidates.append(
                    dict(
                        path=name,
                        sha256=checksum(root, name, info),
                        bytes=info.st_size,
                        reason=(
                            f"Rebuildable Ruff {match[1]} cache, "
                            f"installed version {installed}"
                        ),
                    )
                )
    return candidates


def dependency_review(files, snapshots):
    """Inventory only. No cache or recording is a quarantine proposal."""
    expired = set(snapshots.get("historical_events", []))
    detail = defaultdict(Counter)
    cache = []
    for name, info in files.items():
        match = re.fullmatch(
            r"(frontend/telemetry-packed|local-data/full-telemetry)/(\d{4}-\d{2,3}-race)/.+",
            name,
        )
        if match and match[2] in expired:
            detail[match[2]][match[1]] += info.st_size
        if not name.startswith("cache/"):
            continue
        if name in (
            "cache/fastf1_http_cache.sqlite",
            "cache/fastf1_http_cache.sqlite.gz",
        ):
            kind = "recovery evidence"
            reader = "recovery_plan.cached_results and FastF1 HTTP cache"
            reason = "Cached race classifications support offline number reconciliation"
        elif name.endswith(".ff1pkl"):
            kind = "parsed session"
            reader = "ingest.fetch_fastf1 via fetch_session.load_race (potential read)"
            reason = (
                "Raw timing and session fields may exceed normalized warehouse coverage"
            )
        else:
            kind, reader, reason = "unknown", "unverified", "Dependency not established"
        cache.append(
            dict(
                path=name,
                bytes=info.st_size,
                classification=kind,
                dependency=reader,
                reason=reason,
                reproducibility="unverified",
                requires="Finish recovery, prove equivalence and obtain approval",
                recoverable_bytes=0,
            )
        )
    return dict(
        cache=cache,
        historical_detail=detail,
        historical_detail_bytes=sum(sum(row.values()) for row in detail.values()),
        recoverable_bytes=0,
        requires=(
            "Verify approved window, restore, research and recovery "
            "dependencies, then review exact paths"
        ),
    )


def cache_roundtrip(root):
    """Measure lossless cold storage without modifying or executing cache data."""
    name = "fastf1_http_cache.sqlite"
    with directory(root, "cache") as fd:

        def stable():
            if any(entry.startswith(name + "-") for entry in os.listdir(fd)):
                raise ValueError("SQLite journal present")
            info = os.stat(name, dir_fd=fd, follow_symlinks=False)
            if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
                raise ValueError("Unsafe cache path")
            return info

        info = stable()
        with (
            os.fdopen(
                os.open(name, os.O_RDONLY | os.O_NOFOLLOW, dir_fd=fd), "rb"
            ) as source,
            tempfile.TemporaryFile() as temp,
        ):
            if os.fstat(source.fileno()) != info:
                raise ValueError("Cache changed before qualification")
            original = hashlib.sha256()
            with gzip.GzipFile(
                fileobj=temp, mode="wb", mtime=0, compresslevel=6
            ) as dst:
                while chunk := source.read(1024 * 1024):
                    original.update(chunk)
                    dst.write(chunk)
            size = temp.tell()
            temp.seek(0)
            with gzip.GzipFile(fileobj=temp, mode="rb") as decoded:
                restored = hashlib.file_digest(decoded, "sha256").hexdigest()
            after = stable()
            # Reading the source may change atime without changing the file.
            fields = ("st_dev", "st_ino", "st_size", "st_mtime_ns", "st_ctime_ns")
            if restored != original.hexdigest() or any(
                getattr(after, k) != getattr(info, k) for k in fields
            ):
                raise ValueError("Cache round trip failed or input changed")
    return dict(
        path="cache/" + name,
        bytes=info.st_size,
        gzip_bytes=size,
        sha256=restored,
        potential_savings=max(0, info.st_size - size),
        recovered_bytes=0,
        deletion_authorized=False,
        limitation="Cold storage requires restoring SQLite before use",
    )


def review_paths(root, files, snapshots):
    """Exact protected paths for owner review, entirely outside the apply list."""
    expired = set(snapshots.get("historical_events", []))
    for name, info in files.items():
        parts = name.split("/")
        category = None
        if parts[0] == "cache":
            category = "provider cache"
        elif (
            len(parts) >= 4
            and "/".join(parts[:2])
            in ("frontend/telemetry-packed", "local-data/full-telemetry")
            and parts[2] in expired
        ):
            category = "historical detail"
        elif name.startswith("frontend/telemetry-local/"):
            category = "legacy fallback"
        elif re.match(r"^\.review/(rotation-build-[0-9]+|static-delivery)/", name):
            category = "superseded build review"
        if category:
            yield dict(
                path=name,
                category=category,
                bytes=info.st_size,
                sha256=checksum(root, name, info),
                links=info.st_nlink,
            )


def inventory(root):
    files, unsafe, sizes = scan(root)
    groups = duplicates(root, files)
    snapshots = history(root, files, unsafe)
    candidates = proposals(root, files, groups, unsafe)
    seasons = defaultdict(Counter)
    for name, info in files.items():
        match = re.match(
            r"(frontend/telemetry-packed|local-data/full-telemetry|"
            r"frontend/public/data/races|cache)/(\d{4})(?:-|/)",
            name,
        )
        if match:
            kind, year = match.groups()
            if kind.endswith("packed"):
                kind = (
                    "indexes"
                    if name.endswith((".json", "manifest.pack"))
                    else "coordinates" if "/circuit-" in name else "telemetry"
                )
            elif kind.endswith("races"):
                kind = "laps" if name.endswith("laps.json") else "results"
            seasons[year][kind] += info.st_size
    partitions = Counter()
    for name, info in files.items():
        parts = name.split("/")
        if parts[0] == ".review" and len(parts) > 2:
            partitions["/".join(parts[:2])] += info.st_size
        if name.startswith("local-data/snapshots/") and len(parts) > 3:
            partitions["/".join(parts[:3])] += info.st_size
    total = sum(v.st_size for v in files.values())
    annual = {}
    for year in snapshots.get("seasons", []):
        row = seasons[str(year)]
        annual[str(year)] = {
            "detail": sum(
                row[k]
                for k in (
                    "local-data/full-telemetry",
                    "telemetry",
                    "coordinates",
                    "indexes",
                )
            ),
            "analytics_per_copy": row["results"] + row["laps"],
        }
    limits = {
        "local-data/full-telemetry": 5_000_000_000,
        "frontend/telemetry-packed": 2_000_000_000,
    }

    return dict(
        mode="dry-run",
        bytes=total,
        files=len(files),
        directories={k: dict(bytes=sizes[k], retain=v) for k, v in REASONS.items()},
        partitions=partitions,
        seasons=seasons,
        snapshots=snapshots,
        dependency_review=dependency_review(files, snapshots),
        skipped_links_or_special=unsafe,
        protected_files={
            k: v.st_size
            for k, v in files.items()
            if TEMP.search(k)
            or k.endswith((".duckdb", ".sqlite", ".lock"))
            or re.fullmatch("local-data/[^/]+\\.json", k)
        },
        duplicate_groups=groups,
        candidates=candidates,
        proposal_id=digest([snapshots, candidates]),
        potential_bytes=sum(c["bytes"] for c in candidates),
        recovered_bytes=0,
        limits=limits,
        remaining={k: limit - sizes[k] for k, limit in limits.items()},
        annual_observations=annual,
        repeated_logical_bytes=sum(
            files[names[0]].st_size * (len(names) - 1) for names in groups.values()
        ),
    )


def quarantine(root, approved, qualified):
    # No report-supplied filenames. Recompute under the acquisition lock.
    with (
        directory(root, "local-data") as local,
        os.fdopen(
            os.open(
                ".performance-acquisition.lock",
                os.O_RDONLY | os.O_NOFOLLOW,
                dir_fd=local,
            ),
            "rb",
        ) as lock,
    ):
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        report = inventory(root)
        if (
            report["snapshots"]["blocked"]
            or report["skipped_links_or_special"]
            or not qualified
            or qualified != report["snapshots"]["current"]
            or not report["candidates"]
            or approved != report["proposal_id"]
        ):
            raise ValueError("Blocked, unqualified or changed proposal")
        state = json.loads((root / "local-data/operations.json").read_bytes())
        if state.get("outcome") != "success" or state.get("snapshot_id") != qualified:
            raise ValueError("Unsuccessful refresh")
        target = "quarantine-" + secrets.token_hex(12)
        with directory(root, ".review") as review:
            os.mkdir(target, mode=0o700, dir_fd=review)
        location = Path(".review") / target
        with directory(root, location) as dest:
            flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW
            with os.fdopen(
                os.open("plan.json", flags, 0o600, dir_fd=dest), "w"
            ) as plan:
                json.dump(report["candidates"], plan, indent=2)
            for index, item in enumerate(report["candidates"]):
                path = Path(item["path"])
                with directory(root, path.parent) as source:
                    info = os.stat(path.name, dir_fd=source, follow_symlinks=False)
                    if (
                        not stat.S_ISREG(info.st_mode)
                        or info.st_nlink != 1
                        or not ignored(root, str(path))
                        or checksum_at(source, path.name, info) != item["sha256"]
                    ):
                        raise ValueError("Candidate changed during quarantine")
                    os.rename(path.name, str(index), src_dir_fd=source, dst_dir_fd=dest)
        return dict(report, mode="quarantined", location=str(location))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--apply", metavar="APPROVED_PROPOSAL_ID")
    mode.add_argument("--cache-roundtrip", action="store_true")
    mode.add_argument("--review-paths", action="store_true")
    mode.add_argument("--compress-cache", metavar="SHA256")
    mode.add_argument("--restore-cache", metavar="SHA256")
    parser.add_argument("--offline-confirmed", action="store_true")
    parser.add_argument("--qualified-snapshot")
    args = parser.parse_args()
    if args.compress_cache or args.restore_cache:
        result = change(
            ROOT,
            "compress" if args.compress_cache else "restore",
            args.compress_cache or args.restore_cache,
            offline=args.offline_confirmed,
        )
        print(json.dumps(result, indent=2))
        return
    if args.cache_roundtrip:
        print(json.dumps(cache_roundtrip(ROOT), indent=2))
        return
    if args.review_paths:
        files, unsafe, _ = scan(ROOT)
        if unsafe:
            parser.error("Unsafe links or special files")
        snapshots = history(ROOT, files, unsafe)
        if not snapshots.get("current"):
            parser.error("Staged window unavailable")
        for row in review_paths(ROOT, files, snapshots):
            print(json.dumps(row, separators=(",", ":")))
        return
    report = (
        quarantine(ROOT, args.apply, args.qualified_snapshot)
        if args.apply
        else inventory(ROOT)
    )
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
