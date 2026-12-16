"""Build immutable, validated race-data snapshots without a hosted database."""

import argparse
import hashlib
import json
import os
import shutil
import tempfile
from collections import defaultdict
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path

import duckdb

from pipeline.v2.cold_storage import materialized, restore_hot
from pipeline.v2.reviewed_sessions import expected_session
from pipeline.v2.warehouse import DEFAULT_DB

TARGET = 250_000_000
WARNING = 350_000_000
LIMIT = 500_000_000
KEY = ("season", "round_number", "session_name")


def encode(value):
    if isinstance(value, datetime):
        return value.astimezone(timezone.utc).isoformat()
    if isinstance(value, Decimal):
        return float(value)
    raise TypeError(type(value).__name__)


def json_bytes(value):
    return json.dumps(
        value,
        default=encode,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
        allow_nan=False,
    ).encode("utf-8")


def sha(data):
    return hashlib.sha256(data).hexdigest()


def query(db, sql, params=()):
    cursor = db.execute(sql, params)
    names = [column[0] for column in cursor.description]
    return [dict(zip(names, row, strict=True)) for row in cursor.fetchall()]


def analytics(results, laps):
    fastest = {}
    for lap in laps:
        code = lap["driver_code"]
        duration = lap["lap_time_ms"]
        if duration is not None and (
            code not in fastest or duration < fastest[code]["lap_time_ms"]
        ):
            fastest[code] = lap
    teams = defaultdict(lambda: Decimal("0"))
    gains = []
    for result in results:
        if result["constructor_name"] is not None:
            teams[result["constructor_name"]] += result["points"]
        grid, finish = result["grid_position"], result["finish_position"]
        if grid is not None and grid > 0 and finish is not None:
            gains.append(
                dict(
                    driver_code=result["driver_code"],
                    grid_position=grid,
                    finish_position=finish,
                    positions_gained=grid - finish,
                )
            )
    groups = defaultdict(list)
    for lap in laps:
        if lap["stint_number"] is not None and lap["compound"]:
            key = (lap["driver_code"], lap["stint_number"], lap["compound"])
            groups[key].append(lap["lap_number"])
    stints = [
        dict(
            driver_code=k[0],
            stint_number=k[1],
            compound=k[2],
            start_lap=min(v),
            end_lap=max(v),
            observed_laps=len(v),
        )
        for k, v in sorted(groups.items())
    ]
    return dict(
        fastest_laps=sorted(
            fastest.values(), key=lambda x: (x["lap_time_ms"], x["driver_code"])
        ),
        position_gains=sorted(
            gains, key=lambda x: (-x["positions_gained"], x["driver_code"])
        ),
        constructors=[
            dict(constructor_name=k, points=v)
            for k, v in sorted(teams.items(), key=lambda x: (-x[1], x[0]))
        ],
        stints=stints,
    )


def coverage(laps):
    fields = (
        "lap_time_ms",
        "position",
        "compound",
        "stint_number",
        "sector_1_ms",
        "sector_2_ms",
        "sector_3_ms",
        "pit_in",
        "pit_out",
    )
    return {field: sum(row[field] is not None for row in laps) for field in fields}


def verify(path, limit=LIMIT):
    with materialized(path) as source:
        return _verify_hot(source, limit)


def _verify_hot(path, limit=LIMIT):
    path = Path(path)
    manifest = json.loads((path / "manifest.json").read_text())
    files = manifest["files"]
    actual = {p.relative_to(path).as_posix() for p in path.rglob("*") if p.is_file()}
    if actual != set(files) | {"manifest.json"}:
        raise ValueError("Snapshot file inventory mismatch")
    total = (path / "manifest.json").stat().st_size
    for name, meta in files.items():
        file = path / name
        if file.is_symlink() or not file.resolve().is_relative_to(path.resolve()):
            raise ValueError("Unsafe snapshot path")
        data = file.read_bytes()
        if len(data) != meta["bytes"] or sha(data) != meta["sha256"]:
            raise ValueError(f"Integrity check failed: {name}")
        total += len(data)
        if total > limit:
            raise ValueError("Snapshot exceeds hard storage budget")
    if sha(json_bytes(files)) != manifest["snapshot_id"]:
        raise ValueError("Manifest identity mismatch")
    return total


def build(db_path, output, *, limit=LIMIT):
    """Local-only candidate. No publication authorization is implied."""
    output = Path(output).resolve()
    output.mkdir(parents=True, exist_ok=True)
    stage = Path(tempfile.mkdtemp(prefix=".candidate-", dir=output))
    files = {}

    def write(name, value):
        data = json_bytes(value)
        file = stage / name
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_bytes(data)
        files[name] = {"bytes": len(data), "sha256": sha(data)}
        if sum(item["bytes"] for item in files.values()) > limit:
            raise ValueError("Snapshot exceeds hard storage budget")

    try:
        with duckdb.connect(str(db_path), read_only=True) as db:
            db.execute("SET TimeZone = 'UTC'")
            db.execute("BEGIN TRANSACTION")
            if db.execute("SELECT version FROM warehouse_version").fetchall() != [(2,)]:
                raise ValueError("Expected warehouse schema 2 (WP 2.1B)")
            sessions = query(
                db, "SELECT * FROM race_session ORDER BY season, round_number"
            )
            if not sessions:
                raise ValueError("Refusing empty snapshot")
            for table in ("race_result", "race_lap"):
                orphan = db.execute(
                    f"SELECT count(*) FROM {table} t "
                    "ANTI JOIN race_session s USING "
                    "(season, round_number, session_name)"
                ).fetchone()[0]
                if orphan:
                    raise ValueError(f"Orphan rows in {table}")
            events = []
            for session in sessions:
                key = tuple(session[k] for k in KEY)
                if (
                    key[2] != "Race"
                    or not 1950 <= key[0] <= 2200
                    or not 1 <= key[1] <= 100
                ):
                    raise ValueError("Invalid session key")
                event_id = f"{key[0]}-{key[1]:02d}-race"
                where = " WHERE season=? AND round_number=? AND session_name=?"
                results = query(
                    db,
                    "SELECT * FROM race_result" + where + " ORDER BY driver_code",
                    key,
                )
                laps = query(
                    db,
                    "SELECT * FROM race_lap"
                    + where
                    + " ORDER BY driver_code, lap_number",
                    key,
                )
                if (len(results), len(laps)) != (
                    session["result_count"],
                    session["lap_count"],
                ):
                    raise ValueError(f"Row count mismatch: {event_id}")
                if not results or not {r["driver_code"] for r in laps}.issubset(
                    {r["driver_code"] for r in results}
                ):
                    raise ValueError(f"Invalid race relationships: {event_id}")
                # Source detail can contain internal diagnostics. Keep it local.
                event = {
                    k: session[k]
                    for k in (
                        *KEY,
                        "event_name",
                        "session_date",
                        "source",
                        "fetched_at",
                        "digest",
                        "result_count",
                        "lap_count",
                    )
                }
                event.update(
                    event_id=event_id,
                    coverage=coverage(laps),
                    timing_status="lap-timing" if laps else "results-only",
                )
                if (
                    session["source"] == "legacy-postgresql"
                    and session["source_detail"]
                ):
                    detail = json.loads(session["source_detail"])
                    if "entry_review" in detail:
                        from pipeline.v2.reconciliation_preview import (
                            apply_entry_numbers,
                        )

                        event["session_date"] = encode(event["session_date"])
                        apply_entry_numbers(event, results, detail["entry_review"])
                if session_key := expected_session(event):
                    event["entry_session_key"] = session_key
                events.append(event)
                prefix = f"races/{event_id}"
                write(
                    f"{prefix}/summary.json",
                    dict(
                        event=event, results=results, analytics=analytics(results, laps)
                    ),
                )
                write(f"{prefix}/laps.json", laps)
            db.execute("COMMIT")
        write("events.json", events)
        manifest = dict(
            schema_version=1,
            snapshot_id=sha(json_bytes(files)),
            public_release_authorized=False,
            files=files,
            race_count=len(events),
            generated_at=datetime.now(timezone.utc),
        )
        (stage / "manifest.json").write_bytes(json_bytes(manifest))
        total = verify(stage, limit)
        target = output / manifest["snapshot_id"]
        if target.exists():
            total = verify(target, limit)
            restore_hot(target, validate=lambda path: verify(path, limit))
            shutil.rmtree(stage)
        else:
            os.rename(stage, target)
        # Pointer is replaced only after a complete candidate passes validation.
        fd, tmp = tempfile.mkstemp(prefix=".latest-", dir=output)
        try:
            with os.fdopen(fd, "wb") as handle:
                handle.write(json_bytes({"snapshot_id": manifest["snapshot_id"]}))
            os.replace(tmp, output / "latest.json")
        finally:
            if os.path.exists(tmp):
                os.unlink(tmp)
        return dict(
            path=str(target),
            bytes=total,
            races=len(events),
            budget_status=(
                "warning"
                if total >= WARNING
                else "above-target" if total > TARGET else "within-target"
            ),
        )
    finally:
        if stage.exists():
            shutil.rmtree(stage)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    export = sub.add_parser("build")
    export.add_argument("--db", type=Path, default=DEFAULT_DB)
    export.add_argument("--output", type=Path, default=Path("local-data/snapshots"))
    check = sub.add_parser("verify")
    check.add_argument("path", type=Path)
    args = parser.parse_args()
    if args.command == "build":
        print(json.dumps(build(args.db, args.output), indent=2))
    else:
        print(f"Validated {verify(args.path):,} bytes")


if __name__ == "__main__":
    main()
