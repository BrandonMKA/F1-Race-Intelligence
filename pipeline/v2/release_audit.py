"""Read-only release inventory. Never authorizes or performs publication."""

import argparse
import hashlib
import json
import re
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PRIVATE = {"local-data", "telemetry-local", "telemetry-packed", ".review", "cache"}
STATIC = {"index.html", "favicon.svg", "icons.svg", "research-model.json"}


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def allowed(name):
    if name in STATIC:
        return True
    if re.fullmatch(
        r"(?:assets|art)/[\w./-]+\.(?:js|css|svg|png|jpg|jpeg|webp|woff2)", name
    ):
        return True
    return bool(
        re.fullmatch(
            r"data/(?:manifest\.json|events\.json|"
            r"races/\d{4}-\d{2,3}-race/(?:summary|laps)\.json)",
            name,
        )
    )


def inspect_build(root):
    checks = []
    files = {}

    def check(name, passed, detail):
        checks.append(
            {"check": name, "status": "pass" if passed else "blocked", "detail": detail}
        )

    root = Path(root)
    unsafe = []
    if root.is_dir() and not root.is_symlink():
        for path in sorted(root.rglob("*")):
            name = path.relative_to(root).as_posix()
            if path.is_symlink() or PRIVATE.intersection(path.relative_to(root).parts):
                unsafe.append(name)
            elif path.is_file():
                files[name] = path.stat().st_size
    unexpected = sorted(name for name in files if not allowed(name))
    check(
        "build_inventory",
        bool(files) and not unsafe and not unexpected,
        {"unsafe": unsafe, "unexpected": unexpected, "files": len(files)},
    )
    total = sum(files.values())
    check(
        "build_budget",
        bool(files) and total < 500_000_000,
        {
            "bytes": total,
            "band": (
                "stop"
                if total >= 500_000_000
                else (
                    "warning"
                    if total >= 350_000_000
                    else "above target" if total > 250_000_000 else "within target"
                )
            ),
        },
    )
    html = root / "index.html"
    check(
        "entrypoint",
        "index.html" in files and bool(files["index.html"]),
        "Static entrypoint required; browser routing is not verified by this check.",
    )
    if "index.html" in files and not unsafe:
        content = html.read_text(encoding="utf-8", errors="replace")
        refs = re.findall(r"(?:src|href)=[\"\']([^\"\']+)[\"\']", content)
        local = [ref[2:] for ref in refs if ref.startswith("./")]
        bad = [ref for ref in refs if not ref.startswith("./")]
        missing = [ref for ref in local if ref not in files]
        check(
            "relative_entry_assets",
            bool(local) and not bad and not missing,
            {"non_relative": bad, "missing": missing},
        )
    else:
        check("relative_entry_assets", False, "Entrypoint unavailable or unsafe.")
    manifest = {}
    try:
        if unsafe:
            raise ValueError("Unsafe inventory; snapshot reads skipped")
        if "data/manifest.json" not in files:
            raise ValueError("Missing manifest")
        manifest = json.loads((root / "data/manifest.json").read_text())
        if not isinstance(manifest, dict):
            manifest = {}
            raise ValueError("Invalid manifest")
        if "delivery" in manifest:
            raise ValueError("Unexpected detail index in base build")
        declared = manifest["files"]
        if not isinstance(declared, dict) or not declared:
            raise ValueError("Missing snapshot file map")
        actual = {name[5:] for name in files if name.startswith("data/")}
        if actual != set(declared) | {"manifest.json"}:
            raise ValueError("Snapshot inventory mismatch")
        if "events.json" not in declared:
            raise ValueError("Missing events index")
        for name, meta in declared.items():
            if not allowed("data/" + name) or name == "manifest.json":
                raise ValueError("Unexpected snapshot path: " + name)
            if files["data/" + name] != meta["bytes"]:
                raise ValueError("Size mismatch: " + name)
            if digest(root / "data" / name) != meta["sha256"]:
                raise ValueError("Checksum mismatch: " + name)
        encoded = json.dumps(
            declared,
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
            allow_nan=False,
        ).encode()
        if hashlib.sha256(encoded).hexdigest() != manifest["snapshot_id"]:
            raise ValueError("Snapshot identity mismatch")
        if manifest["schema_version"] != 1:
            raise ValueError("Unsupported snapshot schema")
        events = json.loads((root / "data/events.json").read_text())
        if (
            not isinstance(events, list)
            or not events
            or len(events) != manifest["race_count"]
        ):
            raise ValueError("Race count mismatch or empty events")
        ids = [event["event_id"] for event in events]
        if len(set(ids)) != len(ids) or any(
            not isinstance(i, str) or not re.fullmatch(r"\d{4}-\d{2,3}-race", i)
            for i in ids
        ):
            raise ValueError("Invalid or duplicate event identity")
        expected = {"events.json"} | {
            f"races/{event_id}/{part}.json"
            for event_id in ids
            for part in ("summary", "laps")
        }
        if set(declared) != expected:
            raise ValueError("Race partition inventory mismatch")
        check("snapshot_integrity", True, manifest["snapshot_id"])
    except (OSError, ValueError, KeyError, TypeError) as exc:
        check("snapshot_integrity", False, str(exc))
    check(
        "snapshot_authorization_flag",
        manifest.get("public_release_authorized") is True,
        "Flag is necessary but cannot establish rights or owner approval.",
    )
    # These gates cannot be cleared by this inventory or by a self-asserted flag.
    for name, detail in {
        "production_detail_delivery": (
            "Packed telemetry, track index and replay delivery need "
            "an approved production implementation."
        ),
        "rights_and_attribution": (
            "Source-specific redistribution and asset rights "
            "require documented review."
        ),
        "security_review": (
            "Inventory is not a secret scanner, dependency audit " "or workflow review."
        ),
        "browser_accessibility_performance": (
            "Production Chrome, Safari, Firefox, mobile and "
            "accessibility evidence required."
        ),
        "hosted_cost_and_rollback": (
            "Owner billing review, hosted refresh and "
            "independent restore evidence required."
        ),
        "owner_release_approval": (
            "Explicit owner authorization required; " "this command never deploys."
        ),
    }.items():
        check(name, False, detail)
    return {"release_ready": False, "build_bytes": total, "checks": checks}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--build", type=Path, default=ROOT / "frontend/dist")
    parser.add_argument(
        "--report-only",
        action="store_true",
        help="Print findings without a blocked exit code",
    )
    parser.add_argument("--delivery-report", type=Path)
    parser.add_argument("--candidate-id", help="Independently retained staging ID")
    args = parser.parse_args()
    if args.delivery_report or args.candidate_id:
        if not args.delivery_report or not args.candidate_id:
            parser.error("Compact audit requires both delivery report and candidate ID")
        from pipeline.v2.compact_release_audit import audit, load_report

        try:
            report = audit(
                args.build, load_report(args.delivery_report), args.candidate_id
            )
        except (
            OSError,
            ValueError,
            KeyError,
            TypeError,
            EOFError,
            AttributeError,
            zlib.error,
        ) as exc:
            print(
                json.dumps(
                    {
                        "compact_integrity": "blocked",
                        "error": str(exc),
                        "release_ready": False,
                        "publication_authorized": False,
                    }
                )
            )
            return 1
        print(json.dumps(report, indent=2))
        return 0 if args.report_only else 1
    report = inspect_build(args.build)
    print(json.dumps(report, indent=2))
    return 0 if args.report_only else 1


if __name__ == "__main__":
    raise SystemExit(main())
