"""Build a private two-season website shell from a verified full-history build."""

import argparse
import hashlib
import json
import shutil
import tempfile
from pathlib import Path

from pipeline.v2.capabilities import public_events, verify_model, window
from pipeline.v2.release_audit import inspect_build


def encode(value):
    return json.dumps(
        value,
        sort_keys=True,
        ensure_ascii=False,
        separators=(",", ":"),
        allow_nan=False,
    ).encode()


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def checked(root):
    report = inspect_build(root)
    required = {
        "build_inventory",
        "build_budget",
        "entrypoint",
        "relative_entry_assets",
        "snapshot_integrity",
    }
    if not required <= {c["check"] for c in report["checks"] if c["status"] == "pass"}:
        raise ValueError("Base build failed technical checks")
    return report


def projection(source):
    """Plan exact bytes without copying the full historical tree."""
    checked(source)
    data = source / "data"
    manifest = json.loads((data / "manifest.json").read_bytes())
    events = json.loads((data / "events.json").read_bytes())
    eligible = set(public_events(events))
    selected = [e for e in events if e["event_id"] in eligible]
    files = {
        name: meta
        for name, meta in manifest["files"].items()
        if name != "events.json" and name.split("/")[1] in eligible
    }
    event_bytes = encode(selected)
    files["events.json"] = {"bytes": len(event_bytes), "sha256": sha(event_bytes)}
    identity = sha(encode(files))
    projected = dict(
        manifest,
        files=files,
        snapshot_id=identity,
        race_count=len(selected),
        public_release_authorized=False,
    )
    model_path = source / "research-model.json"
    if not model_path.is_file():
        raise ValueError("Full-history research model required")
    verify_model(model_path, manifest["snapshot_id"])
    model = json.loads(model_path.read_bytes())
    if (
        model.get("version") != 1
        or "training_snapshot" in model
        or not isinstance(model.get("reports"), dict)
    ):
        raise ValueError("Unsupported research model")
    digests = {e["event_id"]: e["digest"] for e in selected}
    reports = {key: value for key, value in model["reports"].items() if key in eligible}
    if any(value.get("digest") != digests[key] for key, value in reports.items()):
        raise ValueError("Research report digest mismatch")
    model = dict(
        model,
        snapshot=identity,
        training_snapshot=manifest["snapshot_id"],
        reports=reports,
    )
    generated = {
        "data/events.json": event_bytes,
        "data/manifest.json": encode(projected),
        "research-model.json": encode(model),
    }
    copies = {}
    for p in source.rglob("*"):
        if p.is_file():
            name = p.relative_to(source).as_posix()
            if name in generated:
                continue
            if name.startswith("data/") and name[5:] not in files:
                continue
            raw = p.read_bytes()
            copies[name] = {"bytes": len(raw), "sha256": sha(raw)}
    inventory = copies | {
        name: {"bytes": len(raw), "sha256": sha(raw)} for name, raw in generated.items()
    }
    report = {
        "source_snapshot": manifest["snapshot_id"],
        "snapshot_id": identity,
        "seasons": window(events),
        "races": len(selected),
        "excluded_races": len(events) - len(selected),
        "bytes": sum(v["bytes"] for v in inventory.values()),
        "files": inventory,
        "publication_authorized": False,
    }
    report["candidate_id"] = sha(encode(report))
    return report, copies, generated


def stage(source, output, approved=None):
    """Preview by default; apply only an exact plan into a new directory."""
    source, output = Path(source), Path(output)
    if any(p.is_symlink() for p in (source, *source.parents, output, *output.parents)):
        raise ValueError("Unsafe path")
    if output.resolve().is_relative_to(
        source.resolve()
    ) or source.resolve().is_relative_to(output.resolve()):
        raise ValueError("Output overlaps source")
    report, copies, generated = projection(source)
    if approved is None:
        return report
    if approved != report["candidate_id"] or output.exists():
        raise ValueError("Changed plan or existing output")
    # Full analytical validation, not merely file hashes, is required for staging.
    from pipeline.v2.archive_audit import check_snapshot

    check_snapshot(source / "data")
    with tempfile.TemporaryDirectory(dir=output.parent) as temp:
        target = Path(temp) / "site"
        target.mkdir()
        for name in copies:
            path = target / name
            path.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source / name, path)
        for name, raw in generated.items():
            path = target / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(raw)
        actual = {
            p.relative_to(target).as_posix(): {
                "bytes": p.stat().st_size,
                "sha256": sha(p.read_bytes()),
            }
            for p in target.rglob("*")
            if p.is_file()
        }
        if actual != report["files"] or projection(source)[0] != report:
            raise ValueError("Source changed during staging")
        checked(target)
        check_snapshot(target / "data")
        verify_model(target / "research-model.json", report["snapshot_id"])
        if output.exists() or output.is_symlink():
            raise ValueError("Output appeared during staging")
        target.rename(output)
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--build", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--approved")
    args = parser.parse_args()
    if args.apply != bool(args.approved):
        parser.error("Apply requires exact --approved candidate ID")
    result = stage(args.build, args.output, args.approved)
    print(json.dumps({k: v for k, v in result.items() if k != "files"}, indent=2))


if __name__ == "__main__":
    main()
