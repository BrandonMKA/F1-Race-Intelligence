from contextlib import contextmanager
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path

import duckdb
import pytest

from pipeline.migration import TABLES, migrate


class FixtureSource:
    def __init__(self):
        now = datetime(2025, 1, 1, tzinfo=timezone.utc)
        self.rows = {name: [] for name in TABLES}
        self.rows["dim_event"] = [(1, 2025, 1, "Example", "Race", now, now)]
        self.rows["dim_driver"] = [(1, 44, "ABC", None, None, None, now)]
        self.rows["dim_constructor"] = [(1, "Example Team", now)]
        self.rows["fact_result"] = [
            (1, 1, 1, 1, 2, 1, Decimal("25.00"), "Finished", now)
        ]
        self.rows["fact_lap"] = [
            (
                1,
                1,
                1,
                1,
                1,
                "SOFT",
                1,
                1,
                90000,
                None,
                None,
                None,
                True,
                False,
                False,
                now,
            )
        ]

    @contextmanager
    def cursor(self):
        yield self

    def execute(self, sql):
        self.table = sql.split(" FROM ")[1].split()[0]

    def fetchall(self):
        return self.rows[self.table]


def schema():
    return Path("database/legacy_duckdb.sql").read_text()


def test_migration_preserves_rows_and_refuses_overwrite(tmp_path):
    target = tmp_path / "snapshot.duckdb"
    report = migrate(FixtureSource(), target, schema())
    assert report["fact_lap"]["rows"] == 1
    assert len(report["fact_result"]["sha256"]) == 64
    with duckdb.connect(str(target), read_only=True) as db:
        assert db.execute("SELECT points FROM fact_result").fetchone() == (
            Decimal("25.00"),
        )
    with pytest.raises(FileExistsError):
        migrate(FixtureSource(), target, schema())


def test_invalid_foreign_key_leaves_no_snapshot(tmp_path):
    source = FixtureSource()
    source.rows["dim_driver"] = []
    target = tmp_path / "snapshot.duckdb"
    with pytest.raises(duckdb.ConstraintException):
        migrate(source, target, schema())
    assert not target.exists()
