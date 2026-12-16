"""Offline production integration tests: synthetic bytes and fake GitHub only."""

import gzip
import hashlib
import json
import os
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from pipeline.v2 import compact_release_audit as compact
from pipeline.v2 import hosted_recovery as hosted
from pipeline.v2 import (
    legacy_retirement,
    production_release,
    production_rollback,
    recovery_retention,
)
from pipeline.v2.capabilities import delivery_bytes
from pipeline.v2.deployment_plan import fingerprint
from pipeline.v2.pages_gate import CLEARANCES, production_review
from pipeline.v2.release_policy import (
    MONACO,
    MONACO_DIGEST,
    production_omissions,
    rotation,
)


def event(year, round_number=1, completed=True):
    return dict(
        event_id=f"{year}-{round_number:02d}-race",
        season=year,
        round_number=round_number,
        session_name="Race",
        result_count=int(completed),
        lap_count=int(completed),
        coverage={},
        digest=MONACO_DIGEST if (year, round_number) == (2026, 6) else "a" * 64,
    )


def fixture(root, missing=MONACO, bad_digest=False):
    root.mkdir()
    rows = [event(2025), event(2026, 6)]
    if bad_digest:
        rows[-1]["digest"] = "f" * 64
    parts = {"events.json": json.dumps(rows).encode()}
    ids = sorted(e["event_id"] for e in rows)
    for key in ids:
        parts[f"races/{key}/summary.json"] = b"{}"
        parts[f"races/{key}/laps.json"] = b"[]"
    declared = {k: dict(bytes=len(v), sha256=compact.sha(v)) for k, v in parts.items()}
    snapshot = compact.sha(
        json.dumps(declared, sort_keys=True, separators=(",", ":")).encode()
    )
    generated, base = {}, {}

    def write(name, raw, gen=False):
        target = root / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(raw)
        if gen:
            generated[name] = dict(bytes=len(raw), sha256=compact.sha(raw))
        else:
            base[name] = compact.sha(raw)

    for name, raw in parts.items():
        if name.endswith("/laps.json"):
            write("data/" + name.replace(".json", ".bin"), gzip.compress(raw), True)
        else:
            write("data/" + name, raw)
    write("index.html", b'<script src="./assets/app.js"></script>')
    write("assets/app.js", b"export {};")
    write("research-model.json", json.dumps({"snapshot": snapshot}).encode())
    manifest = json.dumps(
        dict(
            schema_version=1,
            snapshot_id=snapshot,
            files=declared,
            race_count=len(ids),
            public_release_authorized=False,
        )
    ).encode()
    tracks = [i for i in ids if i != missing]
    extra = delivery_bytes(snapshot, "public", [2025, 2026], tracks, ids, True)
    write("data/manifest.json", manifest[:-1] + extra + b"}")
    base["data/manifest.json"] = compact.sha(manifest)
    write("track-index.json", json.dumps(tracks).encode(), True)
    write("telemetry-index.json", json.dumps(ids).encode(), True)
    for key in ids:
        prefix = f"telemetry-packed/{key}/"
        write(prefix + "NOR-1.pack", gzip.compress(b"{}"), True)
        write(
            prefix + "NOR-availability.json",
            json.dumps(dict(event_id=key, driver_code="NOR", eligible=[1])).encode(),
            True,
        )
        if key in tracks:
            for name in ("circuit-0-NOR.pack", "circuit-manifest.pack"):
                write(prefix + name, gzip.compress(b"{}"), True)
    gaps = [missing] if missing else []
    report = dict(
        profile="public",
        compact=True,
        private_review_only=True,
        publication_authorized=False,
        snapshot_id=snapshot,
        previous_snapshot="a" * 64,
        seasons=[2025, 2026],
        roster_gaps={},
        missing_features=gaps,
        omitted_replay=gaps,
        files=generated,
        events={
            key: dict(telemetry_laps=1, coordinate_partitions=int(key in tracks))
            for key in ids
        },
        bytes=sum(p.stat().st_size for p in root.rglob("*") if p.is_file()),
        base_sha256=compact.sha(json.dumps(base, sort_keys=True).encode()),
    )
    report["candidate_id"] = compact.report_id(report)
    return report


def write(path, obj):
    path.write_text(json.dumps(obj))
    return hashlib.sha256(path.read_bytes()).hexdigest()


class ProductionTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name).resolve(strict=True)
        self.site = self.root / "private"
        self.report = fixture(self.site)
        self.report_path = self.root / "delivery.json"
        write(self.report_path, self.report)
        self.rights = self.root / "rights.json"
        self.tree = fingerprint(self.site)[0]
        self.clearance = dict(
            schema=1,
            scope="website-distribution",
            approved=True,
            candidate_id=self.report["candidate_id"],
            candidate_sha256=self.tree,
            rights_evidence_sha256="1" * 64,
            reviewed_by="synthetic reviewer",
        )
        self.rights_pin = write(self.rights, self.clearance)
        self.out = self.root / "production"

    def stage(self, apply=False):
        return production_release.stage(
            self.site,
            self.report_path,
            self.tree,
            self.rights,
            self.rights_pin,
            self.out,
            apply=apply,
        )

    def approved(self):
        result = self.stage(True)
        report = json.loads((self.out / "delivery.json").read_bytes())
        approvals = {
            k: dict(approved=True, evidence_sha256="2" * 64) for k in CLEARANCES
        }
        approvals["rights_and_attribution"]["evidence_sha256"] = self.rights_pin
        dossier = self.root / "approval.json"
        pin = write(
            dossier,
            dict(
                candidate_id=report["candidate_id"],
                candidate_sha256=result["candidate_sha256"],
                delivery=report,
                approvals=approvals,
            ),
        )
        return result, dossier, pin

    def test_reject_symlink_output_parent(self):
        alias = self.root / "alias"
        alias.symlink_to(self.site, target_is_directory=True)
        with self.assertRaisesRegex(ValueError, "Unsafe output parent"):
            production_release.vacant(alias / "new-output")

    def test_preview_and_staging(self):
        plan = self.stage()
        self.assertFalse(self.out.exists())
        self.assertEqual(plan, self.stage(True))
        self.assertEqual(self.tree, fingerprint(self.site)[0])
        manifest = json.loads((self.out / "site/data/manifest.json").read_bytes())
        self.assertTrue(manifest["public_release_authorized"])
        self.assertEqual(manifest["delivery"]["replay"], ["2025-01-race"])
        self.assertEqual(manifest["delivery"]["telemetry"], ["2025-01-race", MONACO])
        self.assertFalse(plan["publication_authorized"])

    def test_unresolved_rights(self):
        self.clearance["approved"] = False
        self.rights_pin = write(self.rights, self.clearance)
        with self.assertRaisesRegex(ValueError, "rights unresolved"):
            self.stage(True)
        self.assertFalse(self.out.exists())

    def test_wrong_rights_pin(self):
        self.rights_pin = "f" * 64
        with self.assertRaisesRegex(ValueError, "pin mismatch"):
            self.stage(True)

    def test_wrong_candidate_pin(self):
        self.tree = "f" * 64
        with self.assertRaisesRegex(ValueError, "tree pin"):
            self.stage(True)

    def test_bad_digest(self):
        with self.assertRaisesRegex(ValueError, "Monaco identity"):
            production_omissions([MONACO], [event(2026, 6) | {"digest": "f" * 64}])

    def test_other_and_duplicate_omissions(self):
        for values in ([MONACO, MONACO], ["2026-07-race"], [MONACO, "2025-01-race"]):
            with self.subTest(values=values), self.assertRaises(ValueError):
                production_omissions(values)

    def test_gate_rejects_private(self):
        with self.assertRaises(ValueError):
            compact.audit(
                self.site,
                self.report,
                self.report["candidate_id"],
                production=True,
                allow_replay_omissions=[MONACO],
            )

    def test_valid_dossier_and_roundtrip(self):
        result, dossier, pin = self.approved()
        expected = result["candidate_sha256"]
        self.assertTrue(
            production_review(self.out / "site", expected, dossier, pin)["ready"]
        )
        asset = self.root / "candidate.zip"
        transport = production_release.package(
            self.out / "site", expected, dossier, pin, asset, apply=True
        )
        recovered = self.root / "recovered"
        production_release.unpack(
            asset, transport["asset_sha256"], expected, pin, recovered
        )
        self.assertEqual(fingerprint(recovered / "site")[0], expected)
        self.assertEqual(
            dossier.read_bytes(), (recovered / "approval.json").read_bytes()
        )

    def test_rollback_pair(self):
        result, dossier, pin = self.approved()
        expected = result["candidate_sha256"]
        asset = self.root / "candidate.zip"
        transport = production_release.package(
            self.out / "site", expected, dossier, pin, asset, apply=True
        )
        recovered = self.root / "recovery.zip"
        recovered.write_bytes(b"synthetic recovery")
        record = hosted.entry(
            dict(
                asset_sha256=production_release.sha(recovered),
                bundle_id="b" * 64,
                bytes=recovered.stat().st_size,
            ),
            dict(snapshot=self.report["snapshot_id"], candidate_seasons=[2025, 2026]),
        )

        def restore(_asset, _record, destination):
            destination.mkdir()

        def rebuild(_source, output):
            return output / record["snapshot"]

        work = self.root / "rollback-work"
        work.mkdir()
        with (
            patch.object(hosted, "restored_entry", restore),
            patch.dict(
                sys.modules,
                {
                    "pipeline.v2.weekly_cycle": SimpleNamespace(
                        baseline_snapshot=rebuild
                    )
                },
            ),
        ):
            proof = production_rollback.verify_pair(
                asset, transport["asset_sha256"], expected, pin, recovered, record, work
            )
        self.assertTrue(proof["independent_restore"])
        self.assertFalse(proof["deployment_performed"])
        other = self.root / "wrong-rollback"
        other.mkdir()
        record["snapshot"] = "f" * 64
        with self.assertRaisesRegex(ValueError, "snapshot disagree"):
            production_rollback.verify_pair(
                asset,
                transport["asset_sha256"],
                expected,
                pin,
                recovered,
                record,
                other,
            )

    def test_staging_rejects_resealed_non_monaco(self):
        site = self.root / "other-private"
        report = fixture(site, missing="2025-01-race")
        path = self.root / "other-report.json"
        write(path, report)
        with self.assertRaisesRegex(ValueError, "Production replay omission"):
            production_release.stage(
                site, path, fingerprint(site)[0], self.rights, self.rights_pin, self.out
            )

    def test_staging_rejects_changed_monaco_digest(self):
        site = self.root / "changed-monaco"
        report = fixture(site, bad_digest=True)
        path = self.root / "changed-report.json"
        write(path, report)
        with self.assertRaisesRegex(ValueError, "Monaco identity"):
            production_release.stage(
                site, path, fingerprint(site)[0], self.rights, self.rights_pin, self.out
            )

    def test_dossier_rights_binding(self):
        result, dossier, _ = self.approved()
        doc = json.loads(dossier.read_bytes())
        doc["approvals"]["rights_and_attribution"]["evidence_sha256"] = "9" * 64
        pin = write(dossier, doc)
        with self.assertRaisesRegex(ValueError, "rights decision"):
            production_review(
                self.out / "site", result["candidate_sha256"], dossier, pin
            )

    def test_missing_clearance(self):
        result, dossier, _ = self.approved()
        doc = json.loads(dossier.read_bytes())
        doc["approvals"].pop("security_review")
        pin = write(dossier, doc)
        with self.assertRaisesRegex(ValueError, "clearance"):
            production_review(
                self.out / "site", result["candidate_sha256"], dossier, pin
            )

    def test_modified_production_tree(self):
        result, dossier, pin = self.approved()
        (self.out / "site/index.html").write_text("tampered")
        with self.assertRaisesRegex(ValueError, "tree differs"):
            production_review(
                self.out / "site", result["candidate_sha256"], dossier, pin
            )

    def test_transport_traversal(self):
        asset = self.root / "bad.zip"
        with zipfile.ZipFile(asset, "w") as archive:
            archive.writestr("site/../escape", "bad")
        with self.assertRaisesRegex(ValueError, "Unsafe archive"):
            production_release.unpack(
                asset,
                production_release.sha(asset),
                self.tree,
                self.rights_pin,
                self.out,
            )
        self.assertFalse(self.out.exists())

    def test_corrupt_laps_not_excused(self):
        (self.site / f"data/races/{MONACO}/laps.bin").write_bytes(b"bad")
        with self.assertRaises(ValueError):
            self.stage(True)


def row(key, snapshot):
    return hosted.entry(
        dict(asset_sha256=key * 64, bundle_id="b" * 64, bytes=7),
        dict(snapshot=snapshot * 64, candidate_seasons=[2025, 2026]),
    )


class Remote:
    def __init__(self, pointer, changed=False):
        self.pointer = pointer
        self.downloads = []
        self.changed = changed

    def head(self):
        return "f" * 40 if self.changed and self.downloads else "a" * 40

    def read(self, _head):
        return self.pointer

    def download(self, record, output):
        self.downloads.append(record["tag"])
        output.write_text("fixture")

    def releases(self):
        return [
            dict(
                tag_name=r["tag"],
                draft=False,
                prerelease=True,
                assets=[dict(name="recovery.zip", size=r["bytes"], state="uploaded")],
            )
            for r in self.pointer["history"]
        ]


class RecoveryTests(unittest.TestCase):
    @staticmethod
    def restore(_asset, record, destination):
        destination.mkdir()
        (destination / "snapshot").write_text(record["snapshot"])
        return record

    @staticmethod
    def rebuild(source, output):
        return output / (source / "snapshot").read_text()

    def retention(self, remote):
        with tempfile.TemporaryDirectory() as temp:
            return recovery_retention.verify_protected(
                remote,
                Path(temp).resolve(strict=True),
                restore=self.restore,
                rebuild=self.rebuild,
            )

    def test_distinct_generations(self):
        pointer = None
        for key, snapshot in (
            ("1", "a"),
            ("2", "a"),
            ("3", "b"),
            ("4", "b"),
            ("5", "c"),
        ):
            pointer = hosted.append(pointer, row(key, snapshot))
        remote = Remote(pointer)
        report = self.retention(remote)
        self.assertEqual(len(report["verified"]), 4)
        self.assertEqual(
            [x["asset_sha256"] for x in report["eligible_for_review"]], ["3" * 64]
        )
        self.assertFalse(report["deletion_authorized"])
        self.assertEqual(len(remote.downloads), 4)

    def test_two_distinct_block(self):
        report = self.retention(
            Remote(hosted.append(hosted.append(None, row("1", "a")), row("2", "a")))
        )
        self.assertTrue(report["blocked"])
        self.assertFalse(report["eligible_for_review"])

    def test_pointer_changed(self):
        with self.assertRaisesRegex(ValueError, "pointer changed"):
            self.retention(Remote(hosted.append(None, row("1", "a")), changed=True))

    def test_recovery_rights_separate(self):
        env = dict.fromkeys(hosted.GATES, "true")
        env["V2_REMOTE_RECOVERY_MAX_BYTES"] = "100"
        with patch.dict(os.environ, env, clear=True):
            self.assertEqual(hosted.approved_budget(), 100)
            os.environ.pop("V2_RECOVERY_DISTRIBUTION_APPROVED")
            with self.assertRaises(ValueError):
                hosted.approved_budget()

    def test_rotation_only_after_completed_race(self):
        old = [event(2025), event(2026)]
        scheduled = old + [event(2027, completed=False)]
        self.assertFalse(rotation(old, scheduled, [])["rotated"])
        new = old + [event(2027)]
        self.assertTrue(rotation(old, new, ["2025-01-race"])["rotated"])
        with self.assertRaises(ValueError):
            rotation(old, new, ["2026-01-race"])

    def test_rotation_regression(self):
        with self.assertRaises(ValueError):
            rotation([event(2025), event(2026)], [event(2026), event(2027)], [])

    def test_retirement_service_specific(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp).resolve(strict=True) / "retirement.json"
            candidate = "a" * 64
            approvals = {
                name: dict(
                    approved=True, evidence_sha256="1" * 64, reviewed_by="fixture"
                )
                for name in legacy_retirement.REQUIRED["Neon"]
            }
            pin = write(
                path,
                dict(
                    schema=1,
                    service="Neon",
                    candidate_sha256=candidate,
                    approvals=approvals,
                ),
            )
            self.assertFalse(
                legacy_retirement.gate("Neon", candidate, path, pin)[
                    "retirement_performed"
                ]
            )
            with self.assertRaises(ValueError):
                legacy_retirement.gate("Render", candidate, path, pin)
            approvals.pop("independent_database_export_restore")
            pin = write(
                path,
                dict(
                    schema=1,
                    service="Neon",
                    candidate_sha256=candidate,
                    approvals=approvals,
                ),
            )
            with self.assertRaises(ValueError):
                legacy_retirement.gate("Neon", candidate, path, pin)


if __name__ == "__main__":
    unittest.main()
