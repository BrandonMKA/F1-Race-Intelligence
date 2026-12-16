"""Owner-triggered historical refresh and bounded, resumable enrichment."""

import argparse
import json
import subprocess
import sys
from datetime import datetime, timezone
from functools import partial
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def select_batch(events, start, end, offset, limit):
    eligible = sorted(
        (
            e
            for e in events
            if max(2023, start) <= e["season"] <= end and e["lap_count"] > 0
        ),
        key=lambda e: (e["season"], e["round_number"]),
        reverse=True,
    )
    return eligible[offset : offset + limit]


def invoke(*args):
    return subprocess.run(
        [sys.executable, "-m", *args], cwd=ROOT, check=False
    ).returncode


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--start", type=int, default=2018)
    parser.add_argument("--end", type=int, default=datetime.now(timezone.utc).year)
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--details-only", action="store_true")
    parser.add_argument("--offset", type=int, default=0)
    parser.add_argument(
        "--snapshot-id", help="Expected snapshot ID for a resumed detail batch"
    )
    parser.add_argument("--batch", type=int, choices=range(1, 4), default=3)
    parser.add_argument("--max-requests", type=int, choices=range(1, 61), default=60)
    parser.add_argument("--details", action="store_true")
    args = parser.parse_args()
    if (
        not 1950 <= args.start <= args.end <= datetime.now(timezone.utc).year
        or args.offset < 0
    ):
        parser.error("Invalid season range or offset")
    print(
        f"Historical seasons: {args.start}–{args.end}; "
        f"details offset {args.offset}, batch {args.batch}"
    )
    if not args.apply:
        print("Preview only. No network requests or writes. Add --apply.")
        return
    from pipeline.v2.enrich import BoundedHTTP, atomic_report, run

    report = {"seasons": {}, "details": [], "next_offset": args.offset}
    if not args.details_only:
        from pipeline.v2.ingest import fetch_race, refresh
        from pipeline.v2.providers import ProviderUnavailable, completed_rounds
        from pipeline.v2.warehouse import DEFAULT_DB, open_warehouse

        with open_warehouse(DEFAULT_DB) as db:
            for season in range(args.start, args.end + 1):
                print(f"Refreshing {season}", flush=True)
                try:
                    rounds = completed_rounds(season)
                    outcomes = refresh(
                        db,
                        season,
                        rounds,
                        correction_window=0,
                        fetch=partial(fetch_race, provider="combined"),
                    )
                    report["seasons"][str(season)] = {
                        "rounds": outcomes,
                        "complete": bool(rounds)
                        and all(
                            status in {"inserted", "updated", "unchanged", "skipped"}
                            for status in outcomes.values()
                        ),
                    }
                except ProviderUnavailable as exc:
                    report["seasons"][str(season)] = {
                        "complete": False,
                        "error": str(exc),
                    }
                atomic_report(ROOT / "local-data/backfill.json", report)
        # Local candidate only; incomplete coverage
        # is recorded rather than called complete.
        if invoke("pipeline.v2.publish", "build") or invoke(
            "pipeline.v2.prepare_frontend"
        ):
            raise SystemExit("Local snapshot preparation failed; inspect output")
    if args.details or args.details_only:
        from pipeline.v2.providers import get_json
        from pipeline.v2.publish import verify

        data = ROOT / "frontend/public/data"
        verify(data)
        events = json.loads((data / "events.json").read_text())
        report["snapshot_id"] = json.loads((data / "manifest.json").read_text())[
            "snapshot_id"
        ]
        if args.offset and args.snapshot_id != report["snapshot_id"]:
            parser.error(
                "Resumed batches require --snapshot-id matching the report; "
                "restart at offset 0 if changed"
            )
        batch = select_batch(events, args.start, args.end, args.offset, args.batch)
        http = BoundedHTTP(get_json, args.max_requests)
        root = ROOT / "frontend/telemetry-local"
        report["details"] = run(batch, data, root, http, with_circuit=True)
        # Advance only past consecutive completed entries; retry first incomplete race.
        for row in report["details"]:
            if row["status"] != "complete":
                break
            report["next_offset"] += 1
        report["logical_requests"] = http.calls
        report["selected"] = [e["event_id"] for e in batch]
        report["detail_batch_complete"] = len(report["details"]) == len(batch) and all(
            r["status"] == "complete" for r in report["details"]
        )
    atomic_report(ROOT / "local-data/backfill.json", report)
    print(json.dumps(report, indent=2))
    if (
        any(not row["complete"] for row in report["seasons"].values())
        or report.get("detail_batch_complete") is False
    ):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
