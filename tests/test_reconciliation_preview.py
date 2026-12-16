from copy import deepcopy

import pytest
from test_session_evidence import evidence  # noqa: F401

from pipeline.v2.reconciliation_preview import preview
from pipeline.v2.session_evidence import classify


def test_preview(evidence):  # noqa: F811
    summary, race, sessions, roster = evidence
    original = deepcopy(summary)
    row = classify(summary, race, sessions, lambda _: roster)
    result = preview(summary, row)
    assert result["corrections"]["NOR"]["race"] == 4
    assert result["acquisition_authorized"] is False
    assert summary == original


@pytest.mark.parametrize(
    "field",
    ["digest", "number", "roster", "position", "country", "status", "corrections"],
)
def test_rejects_conflicts(evidence, field):  # noqa: F811
    summary, race, sessions, roster = evidence
    row = classify(summary, race, sessions, lambda _: roster)
    if field == "digest":
        row["race_digest"] = "different"
    elif field == "number":
        row["session_numbers"]["NOR"] = 1
    elif field == "roster":
        row["roster_entries"][0]["session_key"] = 123
    elif field == "position":
        row["classification_entries"][0]["position"] = 8
    elif field == "country":
        row["candidates"][0]["country"] = "Bahrain"
    elif field == "status":
        row["status"] = "blocked"
    else:
        row["corrections"] = {}
    with pytest.raises(ValueError):
        preview(summary, row)


def test_reviewed_race_copy(tmp_path, evidence):  # noqa: F811
    import json
    from pathlib import Path

    from test_warehouse import fixture

    from pipeline.v2.archive_audit import check_snapshot
    from pipeline.v2.publish import build
    from pipeline.v2.reconciliation_preview import reviewed_copy
    from pipeline.v2.session_evidence import fingerprint
    from pipeline.v2.static_delivery import driver_identity, identity
    from pipeline.v2.telemetry import resolve_driver, timestamp
    from pipeline.v2.warehouse import open_warehouse, replace_race

    summary, race, sessions, roster = evidence
    original = tmp_path / "source.duckdb"
    with open_warehouse(original) as db:
        for rnd in [1, 2]:
            results, laps, meta = fixture(2025, rnd)
            meta["session_date"] = timestamp(summary["event"]["session_date"])
            results = results.loc[[0, 0]].reset_index(drop=True)
            for i, result in enumerate(summary["results"]):
                for name, value in result.items():
                    results.loc[i, name] = value
            laps["driver_code"] = "NOR"
            replace_race(db, results, laps, meta, source="legacy-postgresql")
    path = Path(build(original, tmp_path / "first")["path"])
    summary = json.loads((path / "races/2025-02-race/summary.json").read_text())
    row = classify(summary, race, sessions, lambda _: roster)
    target = tmp_path / "candidate.duckdb"
    with pytest.raises(ValueError):
        reviewed_copy(original, target, [row], ["wrong"])
    invalid = dict(row, session_key=123)
    with pytest.raises(ValueError):
        reviewed_copy(original, target, [invalid], [fingerprint(invalid)])
    assert not target.exists()
    before = original.read_bytes()
    reviewed_copy(original, target, [row], [fingerprint(row)])
    with pytest.raises(FileExistsError):
        reviewed_copy(original, target, [row], [fingerprint(row)])
    assert original.read_bytes() == before
    candidate = Path(build(target, tmp_path / "second")["path"])
    assert candidate.name != path.name
    assert Path(build(target, tmp_path / "third")["path"]).name == candidate.name
    _, events, _, numbers, _ = check_snapshot(candidate)
    assert numbers["2025-01-race"] == {"NOR": 1, "VER": 3}
    assert numbers["2025-02-race"] == {"NOR": 4, "VER": 1}
    event = events[1]
    assert event["digest"] == summary["event"]["digest"]
    resolved = json.loads((candidate / "races/2025-02-race/summary.json").read_text())
    drivers = {r["driver_code"]: r for r in resolved["results"]}
    assert resolve_driver(roster, 9998, drivers["NOR"]) == 4
    driver_identity({"driver_number": 4}, drivers, "NOR")
    with pytest.raises(ValueError):
        driver_identity({"driver_number": 4}, {"NOR": {"driver_number": None}}, "NOR")
    with pytest.raises(ValueError):
        driver_identity({"driver_number": 1}, drivers, "NOR")
    with pytest.raises(ValueError):
        identity(
            dict(
                schema_version=1,
                event_id=event["event_id"],
                race_digest=event["digest"],
                session_key=9999,
            ),
            event,
        )
