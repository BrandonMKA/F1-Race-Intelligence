"""Prepare an isolated two-season review. Never activate, publish or delete data."""

import argparse
import gzip
import json
import shutil
import tempfile
from pathlib import Path

from pipeline.v2.archive_audit import check_snapshot, inspect_event
from pipeline.v2.capabilities import check_history, coverage_counts, public_events
from pipeline.v2.cold_storage import materialized
from pipeline.v2.compact_release_audit import audit
from pipeline.v2.release_audit import inspect_build
from pipeline.v2.research_model import build as build_model
from pipeline.v2.static_delivery import stage as deliver
from pipeline.v2.two_season import projection
from pipeline.v2.two_season import stage as project

ROOT = Path(__file__).resolve().parents[2]
CORRECTED = "80535a7dae4d27d28677f41aecc1fece92055d59eed0c18a2f682f192ead4612"
OMISSION = "2026-06-race"
OMISSION_DIGEST = "2756ea1542d4298924273cb9224c1433901d8d1a8d883ca3452a268345c60f86"


def safe(path):
    path = Path(path).absolute()
    if any(p.is_symlink() for p in (path, *path.parents)):
        raise ValueError(f"Unsafe path: {path}")
    return path


def write(path, obj):
    path.write_text(json.dumps(obj, indent=2, sort_keys=True) + "\n")


def reviewed_rows(events, rosters, packed, archive):
    selected = set(public_events(events))
    rows = []
    blocked = []
    for event in events:
        key = event["event_id"]
        if key not in selected:
            continue
        row = inspect_event(event, rosters[key], packed, archive)
        rows.append(row)
        print(key, row["status"], row["verified"], flush=True)
        if key == OMISSION:
            if (
                event["digest"] != OMISSION_DIGEST
                or row["reported"] != row["drivers"]
                or row["eligible"] != row["verified"]
                or row["unlisted"] != 0
                or not row["verified"]
                or row["status"] != "partial"
                or row["validated_partitions"] != 44
                or row["expected"] != 638
            ):
                blocked.append(key)
        elif row["status"] != "checked":
            blocked.append(key)
    return rows, blocked


def storage(root, corrected, active):
    # Reuse the existing inventory walk, avoiding a second duplicate hash pass.
    from pipeline.v2 import retention

    files, unsafe, _ = retention.scan(root)
    total = sum(info.st_size for info in files.values())
    expired = {}
    for name, info in files.items():
        for base in ("frontend/telemetry-packed", "local-data/full-telemetry"):
            if name.startswith(base + "/"):
                event = name[len(base) + 1 :].split("/")[0]
                if (
                    event not in active
                    and event[:4].isdigit()
                    and int(event[:4]) < min(int(x[:4]) for x in active)
                ):
                    directory = base + "/" + event
                    expired[directory] = expired.get(directory, 0) + info.st_size
    # Independently qualify immutable analytical snapshots; do not change pointers.
    generations = {}
    for path in [corrected, *(root / "local-data/snapshots").iterdir()]:
        if not path.is_dir() or len(path.name) != 64 or path.is_symlink():
            continue
        try:
            meta, _, _, _, size = check_snapshot(path)
            if meta["snapshot_id"] != path.name:
                raise ValueError("Snapshot identity mismatch")
            with materialized(path) as restored:
                compressed = sum(
                    len(gzip.compress(p.read_bytes(), mtime=0))
                    for p in restored.rglob("*.json")
                )
            generations[path.name] = {
                "bytes": size,
                "gzip_payload_estimate": compressed,
            }
        except (OSError, ValueError, KeyError, TypeError) as exc:
            generations[path.name] = {"blocked": str(exc)}
    valid = sum("bytes" in row for row in generations.values())
    return {
        "logical_bytes": total,
        "expired_directory_bytes_for_review_only": expired,
        "expired_bytes_for_review_only": sum(expired.values()),
        "snapshot_generations": generations,
        "distinct_verified_snapshot_ids": valid,
        "three_generation_minimum": valid >= 3,
        "unsafe_paths": unsafe,
        "reclaimed_bytes": 0,
        "permanent_deletion_authorized": False,
        "note": "Compression estimates exclude container overhead; "
        "old replay dependencies and recovery transport still require qualification.",
    }


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument(
        "--base", type=Path, default=ROOT / ".review/final-20261215T212403161291Z/site"
    )
    p.add_argument(
        "--corrected",
        type=Path,
        default=ROOT / ".review/d4-qualified/snapshots" / CORRECTED,
    )
    p.add_argument("--name", default="two-season-qualified")
    p.add_argument("--apply", action="store_true")
    p.add_argument("--offline-confirmed", action="store_true")
    p.add_argument("--budget-mb", type=int, default=350)
    a = p.parse_args()
    if a.apply and not a.offline_confirmed:
        p.error("Stop other writers and supply --offline-confirmed")
    if (
        not a.name.isascii()
        or not a.name.replace("-", "").isalnum()
        or not 1 <= a.budget_mb <= 500
    ):
        p.error("Invalid name or budget")
    from pipeline.v2.cold_storage import materialized_review_path

    with materialized_review_path(ROOT, a.base) as base:
        corrected = safe(a.corrected)
        out = safe(ROOT / ".review" / a.name)
        if a.apply and out.exists():
            p.error("Output already exists; use another --name")
        old, previous, *_ = check_snapshot(base / "data")
        meta, events, _, rosters, _ = check_snapshot(corrected)
        if meta["snapshot_id"] != CORRECTED:
            p.error("Unexpected corrected full-history snapshot")
        check_history(coverage_counts(previous), coverage_counts(events))
        packed = safe(ROOT / "frontend/telemetry-packed")
        archive = safe(ROOT / "local-data/full-telemetry")
        rows, blocked = reviewed_rows(events, rosters, packed, archive)
        if blocked:
            print(json.dumps({"blocked": blocked, "archive": rows}, indent=2))
            raise SystemExit("Archive qualification blocked; nothing changed")
        active = set(public_events(events))
        if OMISSION not in active:
            p.error("Reviewed omission outside selected window")
        with tempfile.TemporaryDirectory(prefix="two-season-", dir=out.parent) as temp:
            scratch = Path(temp)
            full = scratch / "full"
            # Keep old verified frontend assets, replace analytics only in scratch.
            required = {
                "build_inventory",
                "build_budget",
                "entrypoint",
                "relative_entry_assets",
                "snapshot_integrity",
            }
            if not required <= {
                x["check"]
                for x in inspect_build(base)["checks"]
                if x["status"] == "pass"
            }:
                raise ValueError("Base build is not technically qualified")
            shutil.copytree(
                base, full, ignore=shutil.ignore_patterns("data", "research-model.json")
            )
            with materialized(corrected) as restored:
                shutil.copytree(restored, full / "data")
            build_model(full)
            prior = scratch / "prior"
            prior_plan = projection(base)[0]
            project(base, prior, prior_plan["candidate_id"])
            shell = scratch / "shell"
            plan = projection(full)[0]
            project(full, shell, plan["candidate_id"])
            options = dict(
                profile="public",
                compact=True,
                previous=prior / "data",
                omit_replay=[OMISSION],
            )
            limit = a.budget_mb * 1_000_000
            final = scratch / "result"
            final.mkdir()
            site = final / "site"
            report = deliver(shell, packed, site, [], limit, **options)
            summary = {
                "corrected_full_snapshot": CORRECTED,
                "prior_full_snapshot": old["snapshot_id"],
                "projected_snapshot": plan["snapshot_id"],
                "seasons": report["seasons"],
                "races": len(active),
                "bytes": report["bytes"],
                "budget_band": report["budget_band"],
                "missing_features": report["missing_features"],
                "candidate_id": report["candidate_id"],
                "publication_authorized": False,
            }
            if a.apply:
                deliver(
                    shell,
                    packed,
                    site,
                    [],
                    limit,
                    True,
                    approved=report["candidate_id"],
                    **options,
                )
                qualification = audit(
                    site,
                    report,
                    report["candidate_id"],
                    allow_replay_omissions=[OMISSION],
                )
                write(final / "delivery.json", report)
                write(final / "compact-audit.json", qualification)
                write(final / "archive-audit.json", rows)
                write(final / "storage-plan.json", storage(ROOT, corrected, active))
                write(final / "summary.json", summary)
                if out.exists() or out.is_symlink():
                    raise ValueError("Output appeared during staging")
                final.rename(out)
                summary["output"] = str(out)
            print(json.dumps(summary, indent=2))
            print(
                "Private review only. No deletion, activation or publication performed."
            )


if __name__ == "__main__":
    main()
