"""Race source adapter, legacy import, and bounded incremental refresh."""

import argparse
import sys
from functools import partial
from pathlib import Path

import duckdb
import pandas as pd

from pipeline.v2.warehouse import DEFAULT_DB, inventory, open_warehouse, replace_race


class SourceUnavailableError(RuntimeError):
    """Required race timing data could not be obtained."""


def fetch_fastf1(season, round_number):
    # Lazy imports keep the legacy-import and inventory paths independent of FastF1.
    from fastf1.core import DataNotLoadedError

    from pipeline.extract.fetch_session import load_race
    from pipeline.transform.transform_laps import transform_laps
    from pipeline.transform.transform_results import transform_results

    try:
        raw_results, raw_laps, metadata = load_race(season, round_number)
    except DataNotLoadedError as exc:
        raise SourceUnavailableError(
            f"Required FastF1 timing unavailable for {season} round {round_number}"
        ) from exc
    except ValueError as exc:
        if str(exc).startswith("FastF1 returned no "):
            raise SourceUnavailableError(str(exc)) from exc
        raise
    if (metadata["season"], metadata["round_number"]) != (season, round_number):
        raise ValueError("Source returned a different race than requested")
    # Existing FastF1 session.date is not documented as UTC in the adapter.
    # Omit a naive timestamp rather than label local time as UTC.
    date = metadata.get("session_date")
    if date is not None and pd.Timestamp(date).tzinfo is None:
        metadata = {**metadata, "session_date": None}
    return (
        transform_results(raw_results, metadata),
        transform_laps(raw_laps, metadata),
        metadata,
    )


def fetch_race(season, round_number, *, provider="auto"):
    from pipeline.v2.providers import ProviderUnavailable, load_combined, load_jolpica

    if provider in {"auto", "fastf1"}:
        try:
            return fetch_fastf1(season, round_number)
        except SourceUnavailableError:
            if provider == "fastf1":
                raise
            print(
                "FastF1 unavailable; trying free historical providers", file=sys.stderr
            )
    loader = load_jolpica if provider == "jolpica" else load_combined
    try:
        return loader(season, round_number)
    except ProviderUnavailable as exc:
        raise SourceUnavailableError(str(exc)) from exc


def ingest_one(db, season, round_number, *, fetch=fetch_race, allow_shrink=False):
    results, laps, metadata = fetch(season, round_number)
    if (metadata["season"], metadata["round_number"]) != (season, round_number):
        raise ValueError("Source returned a different race than requested")
    status = replace_race(
        db,
        results,
        laps,
        metadata,
        source=metadata.get("source", "fastf1"),
        allow_shrink=allow_shrink,
    )
    return "results-only" if laps.empty and status != "preserved-existing" else status


def refresh(db, season, rounds, *, correction_window=2, fetch=fetch_race):
    if correction_window < 0:
        raise ValueError("Correction window must be nonnegative")
    rounds = sorted(set(rounds))
    if any(round_number < 1 for round_number in rounds):
        raise ValueError("Invalid round number")
    existing = {
        row[0]
        for row in db.execute(
            "SELECT round_number FROM race_session WHERE season = ? "
            "AND lap_count > 0",
            [season],
        ).fetchall()
    }
    recent = set(rounds[-correction_window:]) if correction_window else set()
    report = {}
    for round_number in rounds:
        if round_number in existing and round_number not in recent:
            report[round_number] = "skipped"
            continue
        # Fail closed; successfully committed earlier sessions remain valid locally.
        try:
            report[round_number] = ingest_one(db, season, round_number, fetch=fetch)
        except SourceUnavailableError as exc:
            print(f"Round {round_number}: {exc}", file=sys.stderr)
            report[round_number] = "source-unavailable"
    return report


def import_legacy(db, path):
    """Import only Race sessions from a private, read-only legacy archive."""
    report = {}
    with duckdb.connect(str(path), read_only=True) as old:
        old.execute("SET TimeZone = 'UTC'")
        sessions = old.execute(
            "SELECT event_id, season, round_number, event_name, session_name, "
            "session_date FROM dim_event ORDER BY season, round_number, event_id"
        ).fetchall()
        for event_id, season, round_number, name, session, date in sessions:
            if session != "Race":
                report[event_id] = "unsupported-session"
                continue
            present = db.execute(
                "SELECT 1 FROM race_session WHERE season = ? AND round_number = ? "
                "AND session_name = ?",
                (season, round_number, session),
            ).fetchone()
            if present:
                report[event_id] = "skipped-existing"
                continue
            metadata = dict(
                season=season,
                round_number=round_number,
                event_name=name,
                session_name=session,
                session_date=date,
            )
            results = old.execute(
                """
                -- Shared dim_driver numbers are not race entry evidence.
                SELECT d.driver_code, NULL::INTEGER AS driver_number,
                       d.first_name, d.last_name,
                       d.full_name, c.constructor_name, r.grid_position,
                       r.finish_position, r.points, r.status
                FROM fact_result r JOIN dim_driver d USING (driver_id)
                LEFT JOIN dim_constructor c USING (constructor_id)
                WHERE r.event_id = ?
                """,
                [event_id],
            ).fetchdf()
            laps = old.execute(
                """
                SELECT d.driver_code, l.lap_number, l.stint_number, l.compound,
                       l.tire_life, l.position, l.lap_time_ms, l.sector_1_ms,
                       l.sector_2_ms, l.sector_3_ms, l.is_personal_best, l.pit_in,
                       l.pit_out
                FROM fact_lap l JOIN dim_driver d USING (driver_id)
                WHERE l.event_id = ?
                """,
                [event_id],
            ).fetchdf()
            expected = old.execute(
                "SELECT (SELECT count(*) FROM fact_result WHERE event_id = ?), "
                "(SELECT count(*) FROM fact_lap WHERE event_id = ?)",
                [event_id, event_id],
            ).fetchone()
            if (len(results), len(laps)) != expected:
                raise ValueError(f"Legacy join lost rows for event {event_id}")
            for frame in (results, laps):
                for field in ("season", "round_number", "event_name", "session_name"):
                    frame[field] = metadata[field]
            report[event_id] = replace_race(
                db, results, laps, metadata, source="legacy-postgresql"
            )
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", type=Path, default=DEFAULT_DB)
    sub = parser.add_subparsers(dest="command", required=True)
    legacy = sub.add_parser("import-legacy")
    legacy.add_argument("--source", type=Path, default=Path("local-data/legacy.duckdb"))
    one = sub.add_parser("race")
    one.add_argument("--season", type=int, required=True)
    one.add_argument("--round", type=int, required=True)
    one.add_argument("--allow-shrink", action="store_true")
    season = sub.add_parser("refresh")
    season.add_argument("--season", type=int, required=True)
    season.add_argument("--correction-window", type=int, default=2)
    for command in (one, season):
        command.add_argument(
            "--provider",
            choices=("auto", "fastf1", "jolpica", "combined"),
            default="auto",
        )
    sub.add_parser("inventory")
    args = parser.parse_args()
    with open_warehouse(args.db) as db:
        if args.command == "import-legacy":
            print(import_legacy(db, args.source))
        elif args.command == "race":
            fetch = partial(fetch_race, provider=args.provider)
            status = ingest_one(
                db, args.season, args.round, fetch=fetch, allow_shrink=args.allow_shrink
            )
            print(status)
            if status in {"results-only", "preserved-existing"}:
                raise SystemExit(2)
        elif args.command == "refresh":
            from pipeline.v2.providers import ProviderUnavailable, completed_rounds

            if args.provider == "fastf1":
                from scripts.race_schedule import get_completed_races

                rounds = [r["round_number"] for r in get_completed_races(args.season)]
            else:
                try:
                    rounds = completed_rounds(args.season)
                except ProviderUnavailable:
                    if args.provider != "auto":
                        raise
                    from scripts.race_schedule import get_completed_races

                    rounds = [
                        r["round_number"] for r in get_completed_races(args.season)
                    ]
            report = refresh(
                db,
                args.season,
                rounds,
                correction_window=args.correction_window,
                fetch=partial(fetch_race, provider=args.provider),
            )
            print(report)
            if "source-unavailable" in report.values():
                raise SystemExit(1)
            if any(
                v in {"results-only", "preserved-existing"} for v in report.values()
            ):
                raise SystemExit(2)
        else:
            print(inventory(db).to_string(index=False))


if __name__ == "__main__":
    main()
