"""Preview session evidence or bind reviewed entries to a new warehouse copy."""

import argparse
import hashlib
import json
import re
from pathlib import Path

from pipeline.v2.providers import normalize_country
from pipeline.v2.session_evidence import fingerprint
from pipeline.v2.telemetry import timestamp


def preview(summary, row):
    event = summary["event"]
    if row.get("status") != "corroborated":
        raise ValueError("Provider evidence not corroborated")
    if (row.get("event"), row.get("race_digest")) != (
        event["event_id"],
        event["digest"],
    ):
        raise ValueError("Evidence belongs to a different race revision")
    if timestamp(row["snapshot_start"]) != timestamp(event["session_date"]) or (
        timestamp(row["classification_start"]) != timestamp(event["session_date"])
    ):
        raise ValueError("Snapshot start conflict")
    key = row["session_key"]
    candidates = [c for c in row["candidates"] if c.get("strict_match") is True]
    if type(key) is not int or key <= 0 or len(candidates) != 1:
        raise ValueError("Ambiguous session")
    candidate = candidates[0]
    country = normalize_country(row["classification_country"])
    if (
        candidate["session_key"] != key
        or not country
        or normalize_country(candidate["country"]) != country
        or abs(
            (
                timestamp(candidate["date_start"]) - timestamp(event["session_date"])
            ).total_seconds()
        )
        > 7200
    ):
        raise ValueError("Session date or country conflict")
    for field in ("classification_sha256", "roster_sha256"):
        if not re.fullmatch(r"[a-f0-9]{64}", row[field]):
            raise ValueError("Missing provider evidence fingerprint")
    results = {r["driver_code"]: r for r in summary["results"]}
    entries = row["classification_entries"]
    roster = row["roster_entries"]
    numbers = row["session_numbers"]
    if (
        len(results) != len(summary["results"])
        or not results
        or len(entries) != len(results)
        or len(roster) != len(results)
        or set(numbers) != set(results)
        or {r["code"] for r in entries} != set(results)
        or {r["name_acronym"] for r in roster} != set(results)
        or any(type(n) is not int or n <= 0 for n in numbers.values())
        or len(set(numbers.values())) != len(numbers)
    ):
        raise ValueError("Incomplete or ambiguous roster")
    for r in entries:
        original = results[r["code"]]
        if type(r["number"]) is not int or r["number"] != numbers[r["code"]]:
            raise ValueError("Classification number conflict")
        if original["finish_position"] is not None and (
            original["finish_position"] != r["position"]
        ):
            raise ValueError("Classification position conflict")
    for r in roster:
        if (
            r["session_key"] != key
            or type(r["driver_number"]) is not int
            or r["driver_number"] != numbers[r["name_acronym"]]
        ):
            raise ValueError("Provider roster conflict")
    corrections = {
        code: {"snapshot": r["driver_number"], "race": numbers[code]}
        for code, r in results.items()
        if r["driver_number"] != numbers[code]
    }
    if corrections != row["corrections"]:
        raise ValueError("Correction list differs from verified roster")
    return dict(
        event=event["event_id"],
        race_digest=event["digest"],
        session_key=key,
        corrections=corrections,
        evidence_sha256=fingerprint(row),
        status="consistent-preview",
        acquisition_authorized=False,
    )


def apply_entry_numbers(event, results, review):
    """Resolve a single legacy race in the export, leaving source rows intact."""
    row = review["row"]
    if event["source"] != "legacy-postgresql" or fingerprint(row) != review["sha256"]:
        raise ValueError("Unreviewed race entry evidence")
    verified = preview(dict(event=event, results=results), row)
    event["entry_session_key"] = verified["session_key"]
    event["entry_evidence_sha256"] = verified["evidence_sha256"]
    for result in results:
        result["driver_number"] = row["session_numbers"][result["driver_code"]]


def reviewed_copy(source, destination, rows, approvals):
    """Attach reviewed evidence only to a new, isolated warehouse copy."""
    import os
    import shutil
    import tempfile

    import duckdb

    selected = [row for row in rows if fingerprint(row) in approvals]
    if (
        not approvals
        or len(selected) != len(approvals)
        or len(set(approvals)) != len(approvals)
    ):
        raise ValueError("Expected distinct reviewed evidence fingerprints")
    if source.is_symlink() or Path(str(source) + ".wal").exists():
        raise ValueError("Expected a checkpointed warehouse")
    if destination.exists() or Path(str(destination) + ".wal").exists():
        raise FileExistsError("Choose a vacant warehouse copy name")
    with tempfile.TemporaryDirectory(dir=destination.parent) as temp:
        candidate = Path(temp) / "review.duckdb"
        # DuckDB's shared read lock prevents a concurrent writer during copy.
        with duckdb.connect(str(source), read_only=True):
            shutil.copyfile(source, candidate)
        with duckdb.connect(str(candidate)) as db:
            _bind_reviews(db, selected)
        os.link(candidate, destination)


def _bind_reviews(db, selected):
    from pipeline.v2.publish import query

    db.execute("BEGIN TRANSACTION")
    for row in selected:
        key = [row["race_digest"]]
        (session,) = query(db, "SELECT * FROM race_session WHERE digest=?", key)
        event_id = f"{session['season']}-{session['round_number']:02d}-race"
        results = query(
            db,
            "SELECT r.* FROM race_result r JOIN race_session s "
            "USING (season, round_number, session_name) WHERE s.digest=?",
            key,
        )
        review = dict(row=row, sha256=fingerprint(row))
        event = dict(
            session,
            event_id=event_id,
            session_date=session["session_date"].isoformat(),
        )
        apply_entry_numbers(event, results, review)
        detail = json.loads(session["source_detail"] or "{}")
        detail["entry_review"] = review
        db.execute(
            "UPDATE race_session SET source_detail=? WHERE digest=?",
            [json.dumps(detail), *key],
        )
    db.execute("COMMIT")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--evidence", type=Path, required=True)
    parser.add_argument("--reviewed-sha256", action="append")
    parser.add_argument("--copy-name")
    args = parser.parse_args()
    if bool(args.reviewed_sha256) != bool(args.copy_name) or (
        args.copy_name and not re.fullmatch(r"[a-zA-Z0-9_-]+", args.copy_name)
    ):
        parser.error(
            "Specify reviewed fingerprints and a new simple copy name together"
        )
    from pipeline.v2.archive_audit import check_snapshot
    from pipeline.v2.capabilities import public_events
    from pipeline.v2.static_delivery import safe_read

    root = Path(__file__).resolve().parents[2] / "frontend/public/data"
    manifest, events, *_ = check_snapshot(root)
    evidence = json.loads(args.evidence.read_bytes())
    if (
        evidence.get("live") is not True
        or evidence.get("snapshot") != manifest["snapshot_id"]
    ):
        parser.error("Live evidence must belong to the current snapshot")
    selected = set(public_events(events))
    rows = evidence["events"]
    ids = [r["event"] for r in rows]
    if not ids or len(set(ids)) != len(ids) or not set(ids) <= selected:
        parser.error("Invalid or duplicate event selection")
    output = []
    for row in rows:
        event = row["event"]
        try:
            name = f"races/{event}/summary.json"
            data = safe_read(root / name, root)
            if hashlib.sha256(data).hexdigest() != manifest["files"][name]["sha256"]:
                raise ValueError("Snapshot changed during inspection")
            output.append(preview(json.loads(data), row))
        except (ValueError, KeyError, TypeError, OSError) as exc:
            output.append(dict(event=event, status="blocked", reason=str(exc)))
    if args.copy_name:
        output = [r for r in output if r.get("evidence_sha256") in args.reviewed_sha256]
        project = root.parents[2]
        folder = project / ".review"
        approved = {
            r["evidence_sha256"] for r in output if r["status"] == "consistent-preview"
        }
        if folder.is_symlink() or not set(args.reviewed_sha256) <= approved:
            parser.error("Unsafe output or unresolved evidence")
        reviewed_copy(
            project / "local-data/warehouse.duckdb",
            folder / (args.copy_name + ".duckdb"),
            rows,
            args.reviewed_sha256,
        )
    print(
        json.dumps(
            dict(
                snapshot=manifest["snapshot_id"],
                events=output,
                acquisition_authorized=False,
                note="Consistency only; not independent proof of provider origin.",
            ),
            indent=2,
        )
    )
    return int(any(r["status"] == "blocked" for r in output))


if __name__ == "__main__":
    raise SystemExit(main())
