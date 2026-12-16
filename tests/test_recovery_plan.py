import json
import sqlite3

import pytest

from pipeline.v2.recovery_plan import cached_results, reconcile


def test_season_number_requires_consistent_results_and_session():
    summary = dict(
        event=dict(
            season=2025, round_number=2, session_date="2025-03-23T07:00:00+00:00"
        ),
        results=[dict(driver_code="NOR", driver_number=1, finish_position=2)],
    )
    race = dict(
        season="2025",
        round="2",
        date="2025-03-23",
        time="07:00:00Z",
        Results=[
            dict(Driver=dict(code="NOR", permanentNumber="1"), number="4", position="2")
        ],
    )
    roster = [dict(session_key=9998, driver_number=4, name_acronym="NOR")]
    assert reconcile(summary, race, 9998, roster) == {"NOR": {"snapshot": 1, "race": 4}}
    assert summary["results"][0]["driver_number"] == 1
    with pytest.raises(ValueError, match="identity mismatch"):
        reconcile(summary, race, 1, roster)
    with pytest.raises(ValueError, match="UTC"):
        reconcile(summary, dict(race, time="10:00:00Z"))
    with pytest.raises(ValueError, match="ambiguous"):
        reconcile(summary, dict(race, Results=race["Results"] * 2))


def test_cached_results_read_only(tmp_path):
    import pickle

    file = tmp_path / "cache.sqlite"
    body = json.dumps(
        {"MRData": {"RaceTable": {"Races": [{"season": "2025", "round": "2"}]}}}
    ).encode()
    db = sqlite3.connect(file)
    db.execute("create table responses(value blob)")
    db.execute(
        "insert into responses values(?)",
        (
            pickle.dumps(
                dict(
                    url="https://api.jolpi.ca/ergast/f1/2025/2/results.json",
                    _content=body,
                )
            ),
        ),
    )
    db.commit()
    db.close()
    before = file.read_bytes()
    assert cached_results(file)["2025-02-race"] == [{"season": "2025", "round": "2"}]
    assert file.read_bytes() == before
