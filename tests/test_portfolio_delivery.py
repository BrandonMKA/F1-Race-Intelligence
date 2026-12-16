"""Offline tests use invented rows and mock rights decisions only."""

import json
import tempfile
import unittest
from pathlib import Path

from pipeline.v2 import portfolio_delivery as p


class PortfolioTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name).resolve()
        self.site = self.root / "private"
        self.event = {
            "event_id": "2099-01-race",
            "event_name": "Fictional race",
            "source": "fictional-test",
            "digest": "x",
        }
        folder = self.site / "data/races/2099-01-race"
        folder.mkdir(parents=True)
        self.event_file = self.site / "data/events.json"
        self.event_file.write_bytes(p.encoded([self.event]))
        self.summary = folder / "summary.json"
        self.summary.write_bytes(
            p.encoded(
                {
                    "event": self.event,
                    "results": [
                        {
                            "driver_code": "AAA",
                            "finish_position": 1,
                            "points": 10,
                            "private_column": "DO NOT COPY",
                        }
                    ],
                    "analytics": {"private_model": "DO NOT COPY"},
                }
            )
        )
        self.laps = folder / "laps.json"
        self.laps.write_bytes(
            p.encoded(
                [
                    {
                        "season": 2099,
                        "round_number": 1,
                        "session_name": "Race",
                        "driver_code": "AAA",
                        "lap_number": 1,
                        "lap_time_ms": 95000,
                        "coordinates": [1, 2],
                    }
                ]
            )
        )
        (self.site / "recovery.zip").write_bytes(b"PRIVATE")
        self.rights = self.root / "test-approval.json"
        self.review = self.root / ".review"
        self.review.mkdir()
        self.output = self.review / "portfolio-test"
        self.repo = Path(__file__).resolve().parents[1]

    def approval(self, features=("results",)):
        rows = [
            row
            | {
                "approved": True,
                "license": "fictional fixture only",
                "terms_url": "https://example.invalid/fixture",
                "evidence_reference": "unit-test only",
                "public_attribution": "Invented fixture",
                "conditions_reviewed": "fixture conditions",
                "career_portfolio_scope_confirmed": True,
                "static_redistribution_confirmed": True,
            }
            for row in p.plan(self.site)["features"]
            if row["feature"] in features
        ]
        record = {
            "schema": 1,
            "scope": "website-distribution",
            "reviewed_by": "test reviewer",
            "reviewed_date": "2099-01-01",
            "recovery_distribution_authorized": False,
            "features": rows,
        }
        self.rights.write_bytes(p.encoded(record))
        return p.digest(self.rights.read_bytes())

    def test_default_build_no_data_and_audit(self):
        preview = p.build(self.repo, self.repo / ".review/portfolio-test")
        self.assertEqual(preview["events"], 0)
        self.assertFalse(preview["publication_authorized"])

    def test_build_with_fictional_permissions_and_audit(self):
        for source, _ in p.STATIC.values():
            destination = self.root / source
            destination.parent.mkdir(parents=True, exist_ok=True)
            destination.write_bytes((self.repo / source).read_bytes())
        pin = self.approval(("results", "pace"))
        inputs = dict(site=self.site, record=self.rights, pin=pin)
        preview = p.build(self.root, self.output, **inputs)
        self.assertFalse(self.output.exists())
        staged = p.build(self.root, self.output, apply=True, **inputs)
        self.assertEqual(preview["candidate_sha256"], staged["candidate_sha256"])
        self.assertEqual(staged["events"], 1)
        self.assertEqual(
            p.build(self.root, self.output, audit=True, **inputs)["status"],
            "verified",
        )
        self.assertEqual(
            {f.name for f in self.output.iterdir()},
            set(p.STATIC) | {"research.json", "manifest.json"},
        )
        with self.assertRaisesRegex(ValueError, "Output already exists"):
            p.build(self.root, self.output, apply=True, **inputs)

    def test_approved_projection_excludes_private_columns(self):
        pin = self.approval(("results", "pace"))
        data = p.approved(self.site, self.rights, pin)
        self.assertEqual(len(data), 1)
        self.assertEqual(data[0]["pace"][0]["lap_time_ms"], 95000)
        raw = p.encoded(data)
        for value in (b"DO NOT COPY", b"coordinates", b"unit-test only", b"PRIVATE"):
            self.assertNotIn(value, raw)

    def test_results_alone(self):
        data = p.approved(self.site, self.rights, self.approval())
        self.assertEqual(data[0]["pace"], [])

    def test_pace_requires_results(self):
        with self.assertRaisesRegex(ValueError, "requires approved results"):
            p.approved(self.site, self.rights, self.approval(("pace",)))

    def test_changed_data_and_wrong_pin(self):
        pin = self.approval()
        with self.assertRaisesRegex(ValueError, "pin mismatch"):
            p.approved(self.site, self.rights, "0" * 64)
        self.summary.write_bytes(self.summary.read_bytes() + b" ")
        with self.assertRaisesRegex(ValueError, "bytes/source changed"):
            p.approved(self.site, self.rights, pin)

    def test_review_requires_scope(self):
        self.approval()
        value = json.loads(self.rights.read_bytes())
        value["features"][0]["static_redistribution_confirmed"] = False
        self.rights.write_bytes(p.encoded(value))
        with self.assertRaisesRegex(ValueError, "scope not confirmed"):
            p.approved(self.site, self.rights, p.digest(self.rights.read_bytes()))

    def test_verify_extra_and_mutated_file(self):
        self.output.mkdir()
        (self.output / "ok").write_bytes(b"ok")
        p.verify(self.output, {"ok": b"ok"})
        (self.output / "ok").write_bytes(b"changed")
        with self.assertRaisesRegex(ValueError, "Changed build"):
            p.verify(self.output, {"ok": b"ok"})
        (self.output / "extra").write_bytes(b"extra")
        with self.assertRaisesRegex(ValueError, "Unexpected"):
            p.verify(self.output, {"ok": b"ok"})

    def test_output_restricted(self):
        with self.assertRaisesRegex(ValueError, "Output must be"):
            p.target(self.root, self.site)

    def test_symlink_blocked(self):
        link = self.root / "link"
        link.symlink_to(self.summary)
        with self.assertRaisesRegex(ValueError, "Unsafe link"):
            p.read(link)

    def test_no_blanket_recovery_scope(self):
        self.approval()
        value = json.loads(self.rights.read_bytes())
        value["recovery_distribution_authorized"] = True
        self.rights.write_bytes(p.encoded(value))
        with self.assertRaisesRegex(ValueError, "Invalid scoped owner review"):
            p.approved(self.site, self.rights, p.digest(self.rights.read_bytes()))


if __name__ == "__main__":
    unittest.main()
