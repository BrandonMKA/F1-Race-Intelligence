import duckdb
import pytest

from pipeline.v2.legacy_parity import FIELDS, compare


def test_null_safe_parity_and_ambiguous_keys(tmp_path):
    base = tmp_path / "local-data"
    base.mkdir()
    with (
        duckdb.connect(str(base / "legacy.duckdb")) as old,
        duckdb.connect(str(base / "warehouse.duckdb")) as current,
    ):
        old.execute(
            "CREATE TABLE dim_event AS SELECT 1 event_id, 2026 season,"
            " 2 round_number, 'Race' session_name"
        )
        old.execute("CREATE TABLE dim_driver AS SELECT 3 driver_id,'ABC' driver_code")
        for kind, fields in FIELDS.items():
            cols = ", ".join(f"null::integer AS {field}" for field in fields)
            lap = ", 1 lap_number" if kind == "lap" else ""
            old.execute(
                f"CREATE TABLE fact_{kind} AS SELECT 1 event_id,"
                f"3 driver_id{lap},{cols}"
            )
            current.execute(
                f"CREATE TABLE race_{kind} AS SELECT 2026 season,"
                f"2 round_number,'Race' session_name,'ABC' driver_code{lap},{cols}"
            )
    assert compare(tmp_path)["matched"]
    with duckdb.connect(str(base / "warehouse.duckdb")) as db:
        db.execute("UPDATE race_lap SET sector_1_ms=0")
    assert not compare(tmp_path)["matched"]
    with duckdb.connect(str(base / "legacy.duckdb")) as db:
        db.execute("INSERT INTO fact_lap SELECT * FROM fact_lap")
    with pytest.raises(ValueError, match="ambiguous"):
        compare(tmp_path)
