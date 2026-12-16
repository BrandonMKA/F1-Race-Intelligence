"""Inventory publication dependencies; never authorize or publish a build."""

import argparse
import json
from collections import Counter
from pathlib import Path

SOURCES = {
    "jolpica": ["jolpica"],
    "jolpica+openf1": ["jolpica", "openf1"],
    "openf1": ["openf1"],
    "fastf1": ["fastf1"],
    "legacy-postgresql": ["legacy-provenance-unresolved"],
}


def inventory(build):
    """Report observed source labels, unresolved provenance and asset paths."""
    build = Path(build)
    problems = []
    counts = Counter()
    events = []
    files = []
    if not build.is_dir() or build.is_symlink():
        problems.append("Missing or unsafe build directory")
    else:
        for path in sorted(build.rglob("*")):
            name = path.relative_to(build).as_posix()
            if path.is_symlink():
                problems.append(f"Symbolic link: {name}")
            elif path.is_file():
                files.append(name)
    if not problems:
        try:
            rows = json.loads((build / "data/events.json").read_text())
            if not isinstance(rows, list) or not rows:
                raise ValueError("Empty or invalid event index")
            seen = set()
            for row in rows:
                key = row["event_id"]
                source = row["source"]
                if not isinstance(key, str) or key in seen:
                    raise ValueError("Invalid or duplicate event identity")
                if not isinstance(source, str):
                    raise ValueError("Invalid source label")
                seen.add(key)
                counts[source] += 1
                providers = SOURCES.get(source, ["unknown-provenance"])
                if "entry_session_key" in row:
                    providers = sorted(set(providers) | {"jolpica", "openf1"})
                events.append(
                    {
                        "event_id": key,
                        "source": source,
                        "review_dependencies": providers,
                        "publication_status": "not-approved",
                    }
                )
        except (OSError, ValueError, KeyError, TypeError) as exc:
            problems.append(f"Event inventory: {exc}")
    details = [name for name in files if name.endswith(".pack")]
    assets = [
        name
        for name in files
        if name.startswith(("art/", "assets/"))
        or name.endswith((".svg", ".png", ".jpg", ".woff2"))
    ]
    return {
        "public_release_authorized": False,
        "source_counts": dict(sorted(counts.items())),
        "events": events,
        "detailed_partitions": details,
        "detailed_data_review": "OpenF1 and upstream rights; verify provenance",
        "derived_model_present": "research-model.json" in files,
        "derived_data_review": "Inherits unresolved input dependencies",
        "asset_review_paths": assets,
        "asset_status": "manual provenance and trademark review required",
        "problems": problems,
        "limitations": [
            "Inventory is not proof of rights, file integrity or complete lineage.",
            "All real datasets remain blocked pending documented review.",
        ],
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--build", type=Path, default=Path("frontend/dist"))
    parser.add_argument("--report-only", action="store_true")
    args = parser.parse_args()
    report = inventory(args.build)
    print(json.dumps(report, indent=2))
    return 0 if args.report_only and not report["problems"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
