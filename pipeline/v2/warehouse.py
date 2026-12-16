"""Transactional, local race warehouse with stable session identity."""

import hashlib
import json
from contextlib import contextmanager
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path

import duckdb
import pandas as pd

from pipeline.transform.validate import (
    raise_for_validation_errors,
    validate_laps,
    validate_race_entries,
    validate_results,
)

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_DB = ROOT / "local-data/warehouse.duckdb"
KEY = ("season", "round_number", "session_name")
RESULT_FIELDS = (
    "driver_code",
    "driver_number",
    "first_name",
    "last_name",
    "full_name",
    "constructor_name",
    "grid_position",
    "finish_position",
    "points",
    "status",
)
LAP_FIELDS = (
    "driver_code",
    "lap_number",
    "stint_number",
    "compound",
    "tire_life",
    "position",
    "lap_time_ms",
    "sector_1_ms",
    "sector_2_ms",
    "sector_3_ms",
    "is_personal_best",
    "pit_in",
    "pit_out",
)
PREDICATE = "season = ? AND round_number = ? AND session_name = ?"


def now():
    return datetime.now(timezone.utc)


def migrate_v1(db):
    """Preserve all v1 rows while permitting explicit unknown measurements."""
    tables = ("race_session", "race_result", "race_lap")
    db.execute("BEGIN TRANSACTION")
    try:
        before = [db.execute(f"SELECT count(*) FROM {t}").fetchone() for t in tables]
        db.execute((ROOT / "database/warehouse_v2_migration.sql").read_text())
        after = [db.execute(f"SELECT count(*) FROM {t}").fetchone() for t in tables]
        if before != after:
            raise ValueError("Warehouse migration changed row counts")
        db.execute("COMMIT")
    except BaseException:
        db.execute("ROLLBACK")
        raise


@contextmanager
def open_warehouse(path=DEFAULT_DB):
    path = Path(path).resolve()
    path.parent.mkdir(parents=True, exist_ok=True)
    with duckdb.connect(str(path)) as db:
        db.execute("SET TimeZone = 'UTC'")
        tables = {row[0] for row in db.execute("SHOW TABLES").fetchall()}
        if tables and "warehouse_version" not in tables:
            raise ValueError("Not a V2 warehouse; refusing to modify existing database")
        if not tables:
            db.execute("BEGIN TRANSACTION")
            try:
                db.execute((ROOT / "database/warehouse.sql").read_text())
                db.execute("COMMIT")
            except BaseException:
                db.execute("ROLLBACK")
                raise
        version = db.execute("SELECT version FROM warehouse_version").fetchall()
        if version == [(1,)]:
            migrate_v1(db)
            version = db.execute("SELECT version FROM warehouse_version").fetchall()
        if version != [(2,)]:
            raise ValueError("Unsupported warehouse schema version")
        yield db


def scalar(value):
    if pd.isna(value):
        return None
    return value.item() if hasattr(value, "item") else value


INTEGER_FIELDS = {
    "driver_number",
    "grid_position",
    "finish_position",
    "lap_number",
    "stint_number",
    "tire_life",
    "position",
    "lap_time_ms",
    "sector_1_ms",
    "sector_2_ms",
    "sector_3_ms",
}
BOOLEAN_FIELDS = {"is_personal_best", "pit_in", "pit_out"}


def normalize(field, value):
    value = scalar(value)
    if value is None:
        return None
    if field in INTEGER_FIELDS:
        number = Decimal(str(value))
        if not number.is_finite() or number != number.to_integral_value():
            raise ValueError(f"Non-integral value in {field}")
        return int(number)
    if field == "points":
        number = Decimal(str(value))
        if not number.is_finite() or number != number.quantize(Decimal("0.01")):
            raise ValueError("Points must be finite with at most two decimal places")
        return number.quantize(Decimal("0.01"))
    if field in BOOLEAN_FIELDS:
        if not isinstance(value, bool):
            raise ValueError(f"Expected boolean in {field}")
        return value
    if not isinstance(value, str):
        raise ValueError(f"Expected text in {field}")
    return value


def rows(frame, fields):
    missing = set(fields) - set(frame.columns)
    if missing:
        raise ValueError(f"Missing warehouse columns: {sorted(missing)}")
    return [
        tuple(normalize(field, value) for field, value in zip(fields, row, strict=True))
        for row in frame[list(fields)].itertuples(index=False, name=None)
    ]


def utc_date(value):
    if value is None or pd.isna(value):
        return None
    timestamp = pd.Timestamp(value)
    if timestamp.tzinfo is None:
        raise ValueError("Session date must be timezone-aware or explicitly unknown")
    return timestamp.tz_convert("UTC").to_pydatetime()


def prepare(results, laps, metadata, *, allow_results_only=False):
    season = metadata["season"]
    round_number = metadata["round_number"]
    if isinstance(season, bool) or isinstance(round_number, bool):
        raise ValueError("Invalid session identity")
    if season != int(season) or round_number != int(round_number):
        raise ValueError("Invalid session identity")
    key = (int(season), int(round_number), "Race")
    if metadata["session_name"] != "Race":
        raise ValueError("WP 2.1 supports Race sessions only")
    if not isinstance(metadata["event_name"], str):
        raise ValueError("Invalid event name")
    name = metadata["event_name"].strip()
    if not name:
        raise ValueError("Missing event name")
    raise_for_validation_errors("Results", validate_results(results))
    if not laps.empty or not allow_results_only:
        raise_for_validation_errors("Laps", validate_laps(laps))
    for frame in (results, laps):
        for field, value in zip(KEY, key, strict=True):
            if not frame[field].eq(value).fillna(False).all():
                raise ValueError(f"Mixed or missing session identity: {field}")
        if not frame["event_name"].eq(name).fillna(False).all():
            raise ValueError("Mixed event names")
    if not set(laps["driver_code"]).issubset(set(results["driver_code"])):
        raise ValueError("Lap driver missing from results")
    if not results["driver_code"].str.fullmatch(r"[A-Z0-9]{3}").fillna(False).all():
        raise ValueError("Invalid driver code")
    validate_race_entries(results, laps)
    # Deterministic order. These are normalized source rows, not raw telemetry.
    result_rows = sorted(rows(results, RESULT_FIELDS), key=lambda row: row[0])
    lap_rows = sorted(rows(laps, LAP_FIELDS), key=lambda row: row[:2])
    date = utc_date(metadata.get("session_date"))
    data = [key, name, date, result_rows, lap_rows]
    digest = hashlib.sha256(
        json.dumps(data, default=str, allow_nan=False).encode()
    ).hexdigest()
    return key, name, date, result_rows, lap_rows, digest


def insert_rows(db, table, fields, key, records):
    if not records:
        return
    columns = ", ".join((*KEY, *fields))
    placeholders = ", ".join("?" for _ in (*KEY, *fields))
    db.executemany(
        f"INSERT INTO {table} ({columns}) VALUES ({placeholders})",
        [(*key, *record) for record in records],
    )


def replace_race(db, results, laps, metadata, *, source, allow_shrink=False):
    """Validate first, then replace a complete session atomically.

    A smaller correction is rejected by default; review before explicit override.
    Identical normalized inputs from the same source are a no-op.
    """
    alternate = source in {"jolpica", "jolpica+openf1"}
    if source not in {
        "fastf1",
        "legacy-postgresql",
        "fixture",
        "jolpica",
        "jolpica+openf1",
    }:
        raise ValueError("Unknown source")
    key, name, date, result_rows, lap_rows, digest = prepare(
        results, laps, metadata, allow_results_only=alternate
    )
    detail = metadata.get("source_detail")
    detail = json.dumps(detail, sort_keys=True, allow_nan=False) if detail else None
    db.execute("BEGIN TRANSACTION")
    try:
        previous = db.execute(
            "SELECT digest, source, result_count, lap_count, source_detail "
            "FROM race_session WHERE " + PREDICATE,
            key,
        ).fetchone()
        if previous and previous[:2] == (digest, source) and previous[4] == detail:
            db.execute("COMMIT")
            return "unchanged"
        if previous and alternate and not allow_shrink and previous[3] > 0:
            # Do not replace archived/FastF1 detail with a different provider.
            # Also preserve individual known measurements on alternate corrections.
            if previous[1] not in {"jolpica", "jolpica+openf1"}:
                db.execute("COMMIT")
                return "preserved-existing"
            columns = ", ".join(LAP_FIELDS)
            old_laps = db.execute(
                f"SELECT {columns} FROM race_lap WHERE " + PREDICATE, key
            ).fetchall()
            candidates = {record[:2]: record for record in lap_rows}
            for record in old_laps:
                candidate = candidates.get(record[:2])
                if candidate is None or any(
                    old is not None and new is None
                    for old, new in zip(record, candidate, strict=True)
                ):
                    db.execute("COMMIT")
                    return "preserved-existing"
        if (
            previous
            and not allow_shrink
            and (len(result_rows) < previous[2] or len(lap_rows) < previous[3])
        ):
            raise ValueError(
                "Candidate loses rows; explicit reviewed override required"
            )
        for table in ("race_lap", "race_result", "race_session"):
            db.execute(f"DELETE FROM {table} WHERE " + PREDICATE, key)
        db.execute(
            "INSERT INTO race_session VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                *key,
                name,
                date,
                source,
                now(),
                digest,
                len(result_rows),
                len(lap_rows),
                detail,
            ),
        )
        insert_rows(db, "race_result", RESULT_FIELDS, key, result_rows)
        insert_rows(db, "race_lap", LAP_FIELDS, key, lap_rows)
        db.execute("COMMIT")
    except BaseException:
        db.execute("ROLLBACK")
        raise
    return "updated" if previous else "inserted"


def inventory(db):
    return db.execute(
        "SELECT season, round_number, session_name, event_name, source, "
        "result_count, lap_count, fetched_at, "
        "CASE WHEN lap_count = 0 THEN 'results-only' "
        "ELSE 'lap-timing' END AS coverage, "
        "source_detail FROM race_session "
        "ORDER BY season, round_number, session_name"
    ).fetchdf()
