"""Offline warehouse qualification with synthetic race data."""

from datetime import datetime, timezone
from pathlib import Path

import duckdb
import pandas as pd
import pytest

from pipeline.v2.ingest import SourceUnavailableError, import_legacy, refresh
from pipeline.v2.warehouse import inventory, open_warehouse, replace_race


def fixture(season=2025, round_number=1):
    metadata = dict(
        season=season,
        round_number=round_number,
        event_name=f"Fixture {round_number}",
        session_name="Race",
        session_date=datetime(2025, 1, 1, tzinfo=timezone.utc),
    )
    result = dict(
        **metadata,
        driver_code="ABC",
        driver_number=44,
        first_name=None,
        last_name=None,
        full_name=None,
        constructor_name="Fixture Team",
        grid_position=2,
        finish_position=1,
        points=25.0,
        status="Finished",
    )
    lap = dict(
        **metadata,
        driver_code="ABC",
        lap_number=1,
        stint_number=1,
        compound="SOFT",
        tire_life=1,
        position=1,
        lap_time_ms=90000,
        sector_1_ms=None,
        sector_2_ms=None,
        sector_3_ms=None,
        is_personal_best=True,
        pit_in=False,
        pit_out=False,
    )
    return (
        pd.DataFrame([result]),
        pd.DataFrame([lap, {**lap, "lap_number": 2}]),
        metadata,
    )


@pytest.fixture
def db(tmp_path):
    with open_warehouse(tmp_path / "warehouse.duckdb") as conn:
        yield conn


def test_insert_repeat_and_correction(db):
    result, laps, meta = fixture()
    assert replace_race(db, result, laps, meta, source="fixture") == "inserted"
    assert replace_race(db, result, laps, meta, source="fixture") == "unchanged"
    laps.loc[0, "lap_time_ms"] = 91000
    assert replace_race(db, result, laps, meta, source="fixture") == "updated"
    assert db.execute("SELECT count(*) FROM race_lap").fetchone() == (2,)
    assert db.execute(
        "SELECT lap_time_ms FROM race_lap WHERE lap_number=1"
    ).fetchone() == (91000,)


def test_shrink_requires_override(db):
    result, laps, meta = fixture()
    replace_race(db, result, laps, meta, source="fixture")
    with pytest.raises(ValueError, match="loses rows"):
        replace_race(db, result, laps.iloc[:1], meta, source="fixture")
    assert len(inventory(db)) == 1
    assert db.execute("SELECT count(*) FROM race_lap").fetchone() == (2,)
    replace_race(db, result, laps.iloc[:1], meta, source="fixture", allow_shrink=True)
    assert db.execute("SELECT count(*) FROM race_lap").fetchone() == (1,)


def test_bad_relationship_preserves_previous(db):
    result, laps, meta = fixture()
    replace_race(db, result, laps, meta, source="fixture")
    laps.loc[0, "driver_code"] = "XYZ"
    with pytest.raises(ValueError, match="Lap driver"):
        replace_race(db, result, laps, meta, source="fixture")
    assert db.execute("SELECT DISTINCT driver_code FROM race_lap").fetchall() == [
        ("ABC",)
    ]


def test_constraint_failure_rolls_back(db):
    result, laps, meta = fixture()
    replace_race(db, result, laps, meta, source="fixture")
    laps.loc[0, "sector_1_ms"] = -1
    with pytest.raises(duckdb.ConstraintException):
        replace_race(db, result, laps, meta, source="fixture")
    assert db.execute("SELECT count(*) FROM race_lap").fetchone() == (2,)
    assert db.execute("SELECT count(*) FROM race_session").fetchone() == (1,)


def test_incremental_refresh(db):
    assert refresh(db, 2025, [1, 2], fetch=fixture) == {1: "inserted", 2: "inserted"}
    called = []

    def fetch(season, round_number):
        called.append(round_number)
        return fixture(season, round_number)

    assert refresh(db, 2025, [1, 2, 3], correction_window=2, fetch=fetch) == {
        1: "skipped",
        2: "unchanged",
        3: "inserted",
    }
    assert called == [2, 3]


def test_mixed_identity_rejected(db):
    result, laps, meta = fixture()
    laps.loc[0, "round_number"] = 2
    with pytest.raises(ValueError, match="Mixed or missing"):
        replace_race(db, result, laps, meta, source="fixture")
    assert inventory(db).empty


def test_refuses_legacy_database(tmp_path):
    path = tmp_path / "legacy.duckdb"
    with duckdb.connect(str(path)) as conn:
        conn.execute("CREATE TABLE dim_event (id INTEGER)")
    with pytest.raises(ValueError, match="Not a V2 warehouse"), open_warehouse(path):
        pass
    with duckdb.connect(str(path), read_only=True) as conn:
        assert conn.execute("SHOW TABLES").fetchall() == [("dim_event",)]


def test_legacy_import_is_repeatable(db, tmp_path):
    path = tmp_path / "legacy.duckdb"
    schema = Path(__file__).resolve().parents[1] / "database/legacy_duckdb.sql"
    with duckdb.connect(str(path)) as conn:
        conn.execute(schema.read_text())
        conn.execute("""
            INSERT INTO dim_event
                (event_id, season, round_number, event_name, session_name)
                VALUES (17, 2025, 1, 'Fixture', 'Race');
            INSERT INTO dim_driver (driver_id, driver_code, driver_number)
                VALUES (5, 'ABC', 44);
            INSERT INTO fact_result (result_id, event_id, driver_id, points)
                VALUES (9, 17, 5, 25);
            INSERT INTO fact_lap (lap_id, event_id, driver_id, lap_number)
                VALUES (12, 17, 5, 1);
        """)
    assert import_legacy(db, path) == {17: "inserted"}
    assert db.execute("SELECT driver_number FROM race_result").fetchone() == (None,)
    assert import_legacy(db, path) == {17: "skipped-existing"}
    assert db.execute("SELECT source FROM race_session").fetchone() == (
        "legacy-postgresql",
    )
    assert db.execute("SELECT count(*) FROM race_lap").fetchone() == (1,)


def test_fractional_sector_rejected(db):
    result, laps, meta = fixture()
    laps["sector_1_ms"] = 1000.5
    with pytest.raises(ValueError, match="Non-integral"):
        replace_race(db, result, laps, meta, source="fixture")
    assert inventory(db).empty


def test_unavailable_source_preserves_existing_and_continues(db):
    result, laps, meta = fixture()
    replace_race(db, result, laps, meta, source="fixture")

    def fetch(season, round_number):
        if round_number in (1, 2):
            raise SourceUnavailableError("Fixture unavailable")
        return fixture(season, round_number)

    report = refresh(db, 2025, [1, 2, 3], correction_window=3, fetch=fetch)
    assert report == {1: "source-unavailable", 2: "source-unavailable", 3: "inserted"}
    assert db.execute(
        "SELECT round_number, source FROM race_session ORDER BY round_number"
    ).fetchall() == [(1, "fixture"), (3, "fastf1")]
    assert db.execute(
        "SELECT count(*) FROM race_lap WHERE round_number = 1"
    ).fetchone() == (2,)


def test_results_only_then_laps(db):
    result, laps, meta = fixture()
    meta["source_detail"] = {"results": "jolpica", "laps": None}
    assert replace_race(db, result, laps.iloc[:0], meta, source="jolpica") == "inserted"
    assert db.execute("SELECT lap_count FROM race_session").fetchone() == (0,)
    assert db.execute("SELECT count(*) FROM race_result").fetchone() == (1,)

    # Older incomplete rounds must remain eligible for refresh.
    def fetch(season, round_number):
        return result, laps, {**meta, "source": "jolpica"}

    assert refresh(db, 2025, [1], correction_window=0, fetch=fetch) == {1: "updated"}
    assert db.execute("SELECT lap_count FROM race_session").fetchone() == (2,)


def test_alternate_does_not_replace_richer_data(db):
    result, laps, meta = fixture()
    replace_race(db, result, laps, meta, source="fixture")
    candidate = laps.copy()
    candidate["compound"] = None
    assert replace_race(db, result, candidate, meta, source="jolpica") == (
        "preserved-existing"
    )
    assert db.execute("SELECT DISTINCT compound FROM race_lap").fetchall() == [
        ("SOFT",)
    ]


def test_nullable_unknown_flags_and_enrichment_protection(db):
    result, laps, meta = fixture()
    laps["pit_in"] = None
    laps["is_personal_best"] = None
    assert replace_race(db, result, laps, meta, source="jolpica+openf1") == "inserted"
    assert db.execute(
        "SELECT pit_in, is_personal_best FROM race_lap LIMIT 1"
    ).fetchone() == (None, None)
    reduced = laps.copy()
    reduced["compound"] = None
    assert (
        replace_race(db, result, reduced, meta, source="jolpica")
        == "preserved-existing"
    )


def test_v1_migration_preserves_rows(tmp_path):
    path = tmp_path / "v1.duckdb"
    schema_path = Path(__file__).resolve().parents[1] / "database/warehouse.sql"
    old_schema = schema_path.read_text().replace(
        "warehouse_version VALUES (2)", "warehouse_version VALUES (1)"
    )
    old_schema = old_schema.replace(
        "lap_count >= 0),\n    source_detail VARCHAR,", "lap_count > 0),"
    )
    for field in ("is_personal_best", "pit_in", "pit_out"):
        old_schema = old_schema.replace(
            f"{field} BOOLEAN,", f"{field} BOOLEAN NOT NULL,"
        )
    with duckdb.connect(str(path)) as conn:
        conn.execute(old_schema)
        conn.execute("""
            INSERT INTO race_session VALUES (2025, 1, 'Race', 'Fixture', NULL,
                'fixture', CURRENT_TIMESTAMP, 'digest', 1, 1);
            INSERT INTO race_result VALUES (2025, 1, 'Race', 'ABC', 44,
                NULL, NULL, NULL, 'Fixture Team', 2, 1, 25, 'Finished');
            INSERT INTO race_lap VALUES (2025, 1, 'Race', 'ABC', 1, 1, 'SOFT', 1,
                1, 90000, NULL, NULL, NULL, TRUE, FALSE, FALSE);
        """)
        expected = conn.execute("SELECT * FROM race_lap").fetchall()
    with open_warehouse(path) as conn:
        assert conn.execute("SELECT version FROM warehouse_version").fetchall() == [
            (2,)
        ]
        assert conn.execute("SELECT * FROM race_lap").fetchall() == expected
        assert conn.execute(
            "SELECT digest, source_detail FROM race_session"
        ).fetchone() == ("digest", None)
        assert conn.execute("SELECT count(*) FROM race_result").fetchone() == (1,)


def test_race_numbers_change_across_seasons_and_rounds(db):
    for season, rnd, number in [(2025, 1, 4), (2026, 1, 1), (2026, 2, 4)]:
        results, laps, meta = fixture(season, rnd)
        results["driver_number"] = number
        laps["driver_number"] = number
        assert replace_race(db, results, laps, meta, source="fixture") == "inserted"
    assert db.execute(
        "SELECT season, round_number, driver_number FROM race_result "
        "ORDER BY season, round_number"
    ).fetchall() == [(2025, 1, 4), (2026, 1, 1), (2026, 2, 4)]


def test_conflicting_lap_number_preserves_existing_race(db):
    results, laps, meta = fixture()
    replace_race(db, results, laps, meta, source="fixture")
    before = db.execute("SELECT digest FROM race_session").fetchone()
    laps["driver_number"] = 1
    with pytest.raises(ValueError, match="does not match"):
        replace_race(db, results, laps, meta, source="fixture")
    assert db.execute("SELECT digest FROM race_session").fetchone() == before
