import gzip
import json
import unittest
from pathlib import Path

from pipeline.v2 import react_demo as d


class DemoTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.files = d.fixture()

    def test_source_overlay(self):
        root = Path(__file__).resolve().parents[1]
        files = d.overlay(d.source_files(root))
        self.assertIn("FICTIONAL DEMO", files["App.jsx"])
        self.assertIn("synthetic-demo", files["utils/lapClock.mjs"])
        self.assertNotIn("garage.jpg", files["pages/HomePage.jsx"])
        self.assertIn("ri-synthetic-research-v1", files["utils/notebook.mjs"])
        self.assertNotIn("research-model.json", files["components/Backtest.jsx"])

    def test_manifest_and_results(self):
        manifest = json.loads(self.files["data/manifest.json"])
        self.assertFalse(manifest["public_release_authorized"])
        self.assertEqual(d.sha(d.encode(manifest["files"])), manifest["snapshot_id"])
        events = json.loads(self.files["data/events.json"])
        self.assertEqual(len(events), 8)
        for event in events:
            key = event["event_id"]
            self.assertEqual(event["source"], "synthetic-demo")
            summary = json.loads(self.files[f"data/races/{key}/summary.json"])
            laps = json.loads(self.files[f"data/races/{key}/laps.json"])
            self.assertEqual(summary["event"], event)
            self.assertEqual(len(laps), event["lap_count"])
            for row in laps:
                self.assertEqual(
                    sum(row[f"sector_{i}_ms"] for i in (1, 2, 3)),
                    row["lap_time_ms"],
                )
        for key, meta in manifest["files"].items():
            raw = self.files["data/" + key]
            self.assertEqual(d.sha(raw), meta["sha256"])
            self.assertEqual(len(raw), meta["bytes"])

    def test_no_real_archive_or_model(self):
        self.assertNotIn("research-model.json", self.files)
        self.assertTrue(
            all(
                name.startswith(("data/", "telemetry-packed/"))
                or name in ("track-index.json", "telemetry-index.json")
                for name in self.files
            )
        )
        for name, raw in self.files.items():
            if name.endswith(".pack"):
                row = json.loads(gzip.decompress(raw))
                self.assertTrue(row["event_id"].startswith(("2098-", "2099-")))

    def test_telemetry_alignment(self):
        key = "2099-04-race"
        lap = json.loads(self.files[f"data/races/{key}/laps.json"])[0]
        trace = json.loads(
            gzip.decompress(
                self.files[f"telemetry-packed/{key}/{lap['driver_code']}-1.pack"]
            )
        )
        self.assertEqual(trace["duration"] * 1000, lap["lap_time_ms"])
        self.assertEqual(trace["source"], "synthetic-demo")


if __name__ == "__main__":
    unittest.main()
