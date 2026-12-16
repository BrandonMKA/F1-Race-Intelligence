"""Build and package exact reviewed production bytes, with separate owner approvals."""

import argparse
import hashlib
import json
import re
import shutil
import stat
import tempfile
import zipfile
from pathlib import Path, PurePosixPath

from pipeline.v2 import compact_release_audit as compact
from pipeline.v2.capabilities import delivery_bytes
from pipeline.v2.deployment_plan import fingerprint
from pipeline.v2.pages_gate import production_review
from pipeline.v2.release_policy import production_omissions

LIMIT = 500_000_000
HEX = re.compile(r"[a-f0-9]{64}")


def require(condition, message):
    if not condition:
        raise ValueError(message)


def sha(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def pinned_json(path, pin):
    require(HEX.fullmatch(pin or ""), "An independent SHA-256 pin is required")
    require(not path.is_symlink(), "Unsafe approval file")
    raw = path.read_bytes()
    require(hashlib.sha256(raw).hexdigest() == pin, "Approval pin mismatch")
    return json.loads(raw)


def vacant(path, *inputs):
    path = path.absolute()
    require(not path.exists() and not path.is_symlink(), "Output already exists")
    require(path.parent.is_dir(), "Output parent must exist")
    require(not any(p.is_symlink() for p in path.parents), "Unsafe output parent")
    require(
        not any(path.resolve().is_relative_to(p.resolve()) for p in inputs),
        "Output overlaps input",
    )
    return path


def write_json(path, obj):
    path.write_text(json.dumps(obj, indent=2, sort_keys=True) + "\n")


def source_rights(path, pin, candidate, tree):
    """Owner must separately attest website rights for these exact source bytes."""
    record = pinned_json(path, pin)
    require(
        record.get("schema") == 1
        and record.get("scope") == "website-distribution"
        and record.get("approved") is True
        and record.get("candidate_id") == candidate
        and record.get("candidate_sha256") == tree
        and HEX.fullmatch(record.get("rights_evidence_sha256", ""))
        and bool(record.get("reviewed_by")),
        "Website rights unresolved or not bound to reviewed candidate",
    )
    return record


def stage(site, report_path, expected, rights, rights_pin, output, *, apply=False):
    """Promote an audited private compact tree into a NEW local production candidate.

    A rights decision enables staging only. A separate final dossier and explicit
    deployment authorization are still required; no original file is changed.
    """
    report = compact.load_report(report_path)
    omissions = production_omissions(report.get("omitted_replay", []))
    events = json.loads((site / "data/events.json").read_bytes())
    production_omissions(omissions, events)
    proof = compact.audit(
        site, report, report["candidate_id"], allow_replay_omissions=omissions
    )
    tree, files = fingerprint(site)
    require(tree == expected == proof["candidate_sha256"], "Private tree pin mismatch")
    require(
        not rights.resolve().is_relative_to(site.resolve()),
        "Website rights record must be outside the private site",
    )
    source_rights(rights, rights_pin, report["candidate_id"], tree)
    if "full_snapshot" in report:
        model = json.loads((site / "research-model.json").read_bytes())
        require(
            model.get("training_snapshot") == report["full_snapshot"],
            "Projected model lacks full-history binding",
        )
    output = vacant(output, site, report_path, rights)
    source_path = site / "data/manifest.json"
    raw = source_path.read_bytes()
    manifest = json.loads(raw)
    require(
        manifest.get("public_release_authorized") is False, "Expected private source"
    )
    delivery = manifest.pop("delivery")
    extension = delivery_bytes(
        report["snapshot_id"],
        "public",
        report["seasons"],
        delivery["replay"],
        delivery["telemetry"],
        True,
    )
    trimmed = raw.rstrip()
    require(trimmed.endswith(extension + b"}"), "Unexpected private manifest encoding")
    # Only this explicit, owner-reviewed flag changes; the snapshot ID and all
    # measurement partitions are immutable. Preserve the delivery encoding.
    manifest["public_release_authorized"] = True
    base = json.dumps(
        manifest, ensure_ascii=False, sort_keys=True, separators=(",", ":")
    ).encode()
    served = base[:-1] + extension + b"}"
    updated = dict(
        report,
        private_review_only=False,
        source_candidate_id=report["candidate_id"],
        source_candidate_sha256=tree,
        website_rights_sha256=rights_pin,
    )
    base_hashes = {k: v for k, v in files.items() if k not in report["files"]}
    base_hashes["data/manifest.json"] = compact.sha(base)
    updated["base_sha256"] = compact.sha(
        json.dumps(base_hashes, sort_keys=True).encode()
    )
    updated["bytes"] += len(served) - len(raw)
    updated["candidate_id"] = compact.report_id(updated)
    final_files = dict(files, **{"data/manifest.json": compact.sha(served)})
    final_tree = compact.sha(
        json.dumps(final_files, sort_keys=True, separators=(",", ":")).encode()
    )
    summary = dict(
        candidate_id=updated["candidate_id"],
        candidate_sha256=final_tree,
        bytes=updated["bytes"],
        missing_features=omissions,
        publication_authorized=False,
        deployment_enabled=False,
    )
    if not apply:
        return summary
    with tempfile.TemporaryDirectory(dir=output.parent, prefix=".p5-stage-") as temp:
        work = Path(temp) / "release"
        work.mkdir()
        target = work / "site"
        shutil.copytree(site, target)
        require(fingerprint(target)[0] == tree, "Private tree changed during copy")
        (target / "data/manifest.json").write_bytes(served)
        verification = compact.audit(
            target,
            updated,
            updated["candidate_id"],
            production=True,
            allow_replay_omissions=omissions,
        )
        require(
            verification["candidate_sha256"] == final_tree, "Production tree mismatch"
        )
        require(fingerprint(site)[0] == tree, "Source changed during staging")
        source_rights(rights, rights_pin, report["candidate_id"], tree)
        write_json(work / "delivery.json", updated)
        write_json(work / "audit.json", verification)
        shutil.copyfile(rights, work / "website-rights.json")
        write_json(work / "summary.json", summary)
        require(not output.exists(), "Output appeared")
        work.rename(output)
    return summary


def package(site, expected, dossier, dossier_pin, output, *, apply=False):
    """Make one local ZIP for an explicitly approved artifact producer or rollback."""
    proof = production_review(site, expected, dossier, dossier_pin)
    output = vacant(output, site, dossier)
    result = dict(
        candidate_sha256=expected,
        dossier_sha256=dossier_pin,
        bytes=proof["bytes"],
        publication_performed=False,
    )
    if not apply:
        return result
    with tempfile.TemporaryDirectory(dir=output.parent, prefix=".p5-package-") as temp:
        work = Path(temp)
        asset = work / "candidate.zip"
        with zipfile.ZipFile(asset, "w", compression=zipfile.ZIP_STORED) as z:
            for name in sorted(fingerprint(site)[1]):
                z.write(site / name, "site/" + name)
            z.write(dossier, "approval.json")
        checksum = sha(asset)
        unpack(asset, checksum, expected, dossier_pin, work / "verified")
        require(not output.exists(), "Output appeared")
        asset.rename(output)
    return dict(result, asset_sha256=checksum, asset_bytes=output.stat().st_size)


def unpack(asset, asset_pin, expected, dossier_pin, output):
    """Verify and extract a reviewed transport. Reject traversal and expansion."""
    require(asset.stat().st_size <= LIMIT + 50_000_000, "Transport exceeds budget")
    require(
        HEX.fullmatch(asset_pin or "") and sha(asset) == asset_pin,
        "Transport pin mismatch",
    )
    output = vacant(output, asset)
    with tempfile.TemporaryDirectory(dir=output.parent, prefix=".p5-unpack-") as temp:
        work = Path(temp) / "verified"
        work.mkdir()
        with zipfile.ZipFile(asset) as z:
            rows = z.infolist()
            require(
                len(rows) <= 200_000
                and sum(r.file_size for r in rows) < LIMIT + 20_000_000,
                "Expanded transport exceeds budget",
            )
            names = set()
            for row in rows:
                name = row.filename
                parts = PurePosixPath(name).parts
                require(
                    name not in names
                    and not row.is_dir()
                    and "\\" not in name
                    and not name.startswith("/")
                    and all(p not in ("", ".", "..") for p in name.split("/"))
                    and (
                        name == "approval.json"
                        or (len(parts) > 1 and parts[0] == "site")
                    )
                    and stat.S_IFMT(row.external_attr >> 16) in (0, stat.S_IFREG),
                    "Unsafe archive member",
                )
                names.add(name)
                target = work.joinpath(*parts)
                target.parent.mkdir(parents=True, exist_ok=True)
                with z.open(row) as src, target.open("xb") as dst:
                    shutil.copyfileobj(src, dst)
        proof = production_review(
            work / "site", expected, work / "approval.json", dossier_pin
        )
        require(sha(asset) == asset_pin, "Transport changed")
        require(not output.exists(), "Output appeared")
        work.rename(output)
    return proof


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("action", choices=("stage", "package", "unpack"))
    p.add_argument("--site", type=Path)
    p.add_argument("--report", type=Path)
    p.add_argument("--expected", required=True)
    p.add_argument("--rights", type=Path)
    p.add_argument("--rights-sha256")
    p.add_argument("--dossier", type=Path)
    p.add_argument("--dossier-sha256")
    p.add_argument("--asset", type=Path)
    p.add_argument("--asset-sha256")
    p.add_argument("--output", type=Path, required=True)
    p.add_argument("--apply", action="store_true")
    a = p.parse_args()
    if a.action == "stage":
        result = stage(
            a.site,
            a.report,
            a.expected,
            a.rights,
            a.rights_sha256,
            a.output,
            apply=a.apply,
        )
    elif a.action == "package":
        result = package(
            a.site, a.expected, a.dossier, a.dossier_sha256, a.output, apply=a.apply
        )
    elif not a.apply:
        print("Preview only; use --apply for isolated extraction.")
        return
    else:
        result = unpack(a.asset, a.asset_sha256, a.expected, a.dossier_sha256, a.output)
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
