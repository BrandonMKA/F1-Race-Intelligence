"""Read-only legacy snapshot migration. No remote writes."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import tempfile
from contextlib import closing
from pathlib import Path

TABLES = {
    "dim_event": (
        "event_id season round_number event_name session_name "
        "session_date created_at"
    ),
    "dim_driver": (
        "driver_id driver_number driver_code first_name last_name "
        "full_name created_at"
    ),
    "dim_constructor": "constructor_id constructor_name created_at",
    "fact_result": (
        "result_id event_id driver_id constructor_id grid_position "
        "finish_position points status created_at"
    ),
    "fact_lap": (
        "lap_id event_id driver_id lap_number stint_number compound "
        "tire_life position lap_time_ms sector_1_ms sector_2_ms "
        "sector_3_ms is_personal_best pit_in pit_out created_at"
    ),
    "pipeline_run": (
        "pipeline_run_id season round_number event_name session_name "
        "status started_at completed_at result_rows_loaded "
        "lap_rows_loaded error_message"
    ),
}


def digest_rows(rows):
    digest = hashlib.sha256()
    count = 0
    for row in rows:
        digest.update(json.dumps(list(row), default=str, ensure_ascii=False).encode())
        digest.update(b"\n")
        count += 1
    return {"rows": count, "sha256": digest.hexdigest()}


def query(table):
    columns = TABLES[table].split()
    return f"SELECT {', '.join(columns)} FROM {table} ORDER BY {columns[0]}"


def migrate(source, target: Path, schema: str):
    import duckdb

    target = target.resolve()
    if target.exists():
        raise FileExistsError(target)
    target.parent.mkdir(parents=True, exist_ok=True)
    report = {}
    with tempfile.TemporaryDirectory(dir=target.parent) as directory:
        candidate = Path(directory) / "candidate.duckdb"
        with closing(duckdb.connect(str(candidate))) as db:
            db.execute("SET TimeZone = 'UTC'")
            db.execute(schema)
            db.execute("BEGIN TRANSACTION")
            for table, names in TABLES.items():
                columns = names.split()
                placeholders = ", ".join("?" for _ in columns)
                with source.cursor() as cursor:
                    cursor.execute(query(table))
                    rows = cursor.fetchall()
                report[table] = digest_rows(rows)
                if rows:
                    db.executemany(
                        f"INSERT INTO {table} ({', '.join(columns)}) "
                        f"VALUES ({placeholders})",
                        rows,
                    )
                if digest_rows(db.execute(query(table)).fetchall()) != report[table]:
                    raise ValueError(f"Reconciliation failed: {table}")
            db.execute("COMMIT")
            db.execute("CHECKPOINT")
        # Hard link is atomic and refuses to overwrite an existing destination.
        os.link(candidate, target)
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--target", type=Path, default=Path("local-data/legacy.duckdb"))
    args = parser.parse_args()
    import psycopg
    from dotenv import load_dotenv

    load_dotenv()
    url = os.environ.get("DATABASE_URL")
    if not url:
        parser.error("DATABASE_URL is not configured; offline tests require no URL")
    root = Path(__file__).resolve().parents[1]
    schema = (root / "database/legacy_duckdb.sql").read_text()
    with psycopg.connect(url, connect_timeout=15) as source:
        source.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
        source.execute("SET LOCAL TIME ZONE 'UTC'")
        report = migrate(source, args.target, schema)
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
