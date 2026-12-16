"""Read-only field comparison of retained local migration inputs and v2 rows."""

import json
from pathlib import Path

import duckdb

ROOT = Path(__file__).resolve().parents[2]
FIELDS = {
    "result": ("grid_position", "finish_position", "points", "status"),
    "lap": (
        "lap_time_ms",
        "stint_number",
        "compound",
        "position",
        "sector_1_ms",
        "sector_2_ms",
        "sector_3_ms",
        "pit_in",
        "pit_out",
    ),
}


def compare(root=ROOT):
    report = {"retirement_authorized": False, "fields": {}}
    with duckdb.connect(":memory:") as db:
        for alias, filename in [
            ("legacy", "legacy.duckdb"),
            ("candidate", "warehouse.duckdb"),
        ]:
            path = root / "local-data" / filename
            if path.is_symlink() or path.parent.is_symlink() or not path.is_file():
                raise ValueError("Missing or unsafe local input")
            escaped = path.as_posix().replace("'", "''")
            db.execute(f"ATTACH '{escaped}' AS {alias} (READ_ONLY)")
        for kind, fields in FIELDS.items():
            keys = "season,round_number,session_name,driver_code"
            if kind == "lap":
                keys += ",lap_number"
            source = f"""SELECT {keys},{','.join(fields)}
                FROM legacy.fact_{kind}
                JOIN legacy.dim_event USING(event_id)
                JOIN legacy.dim_driver USING(driver_id)"""
            total = db.execute(f"SELECT count(*) FROM legacy.fact_{kind}").fetchone()[0]
            distinct = db.execute(
                f"SELECT count(*) FROM (SELECT DISTINCT {keys} FROM ({source}))"
            ).fetchone()[0]
            if not total or distinct != total:
                raise ValueError(f"Missing or ambiguous legacy {kind} identity")
            tests = ", ".join(
                f"count(*) FILTER(WHERE w.{f} IS DISTINCT FROM l.{f})" for f in fields
            )
            rows, missing, *diffs = db.execute(f"""
                WITH l AS ({source}) SELECT count(*),
                    count(*) FILTER(WHERE w.driver_code IS NULL),{tests}
                FROM l LEFT JOIN candidate.race_{kind} w USING({keys})
            """).fetchone()
            if rows != total:
                raise ValueError("Ambiguous warehouse identity")
            report["fields"][kind] = dict(
                rows=rows,
                missing=missing,
                mismatches=dict(zip(fields, diffs, strict=True)),
            )
    report["matched"] = all(
        not row["missing"] and not any(row["mismatches"].values())
        for row in report["fields"].values()
    )
    return report


if __name__ == "__main__":
    result = compare()
    print(json.dumps(result, indent=2))
    raise SystemExit(0 if result["matched"] else 1)
