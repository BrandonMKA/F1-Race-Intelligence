import pandas as pd
import pytest

from pipeline.transform.validate import DataValidationError, validate_race_entries


def entries(*pairs):
    return pd.DataFrame(pairs, columns=["driver_code", "driver_number"])


def test_numbers_can_change_and_be_reassigned_across_sessions():
    for roster in [entries(("NOR", 4), ("VER", 1)), entries(("NOR", 1), ("VER", 3))]:
        validate_race_entries(roster, roster.copy())


def test_unknown_legacy_numbers_are_preserved():
    validate_race_entries(entries(("NOR", None), ("VER", None)), pd.DataFrame())


@pytest.mark.parametrize(
    "roster,laps,message",
    [
        (entries(("NOR", 1), ("VER", 1)), entries(), "Duplicate race driver number"),
        (entries(("NOR", 1), ("NOR", 4)), entries(), "Duplicate race driver code"),
        (entries(("NOR", 4)), entries(("NOR", 1)), "does not match"),
        (entries(("NOR", 4)), entries(("NOR", 4), ("NOR", 1)), "Conflicting numbers"),
        (entries(("NOR", None)), entries(("NOR", 4)), "does not match"),
        (entries(("NOR", "invalid")), entries(), "Invalid race driver number"),
        (entries(("NOR", 4.5)), entries(), "Invalid race driver number"),
        (entries(("NOR", -1)), entries(), "Invalid race driver number"),
    ],
)
def test_ambiguous_entries_fail_closed(roster, laps, message):
    with pytest.raises(DataValidationError, match=message):
        validate_race_entries(roster, laps)


def test_repeated_consistent_laps_and_unknown_numbers():
    validate_race_entries(
        entries(("NOR", "4")), entries(("NOR", 4), ("NOR", 4), ("NOR", None))
    )


def test_fastf1_result_conflict_rejected_before_deduplication():
    from pipeline.transform.transform_results import (
        RESULT_COLUMN_MAP,
        transform_results,
    )

    row = dict.fromkeys(RESULT_COLUMN_MAP)
    row.update(DriverNumber="4", Abbreviation="NOR", Points=25)
    other = dict(row, DriverNumber="1")
    meta = dict(season=2026, round_number=1, event_name="Fixture", session_name="Race")
    with pytest.raises(DataValidationError, match="Duplicate race driver code"):
        transform_results(pd.DataFrame([row, other]), meta)


def test_fastf1_lap_conflict_rejected_before_deduplication():
    from pipeline.transform.transform_laps import LAP_COLUMN_MAP, transform_laps

    row = dict.fromkeys(LAP_COLUMN_MAP)
    row.update(DriverNumber="4", Driver="NOR", LapNumber=1)
    other = dict(row, DriverNumber="1")
    meta = dict(season=2026, round_number=1, event_name="Fixture", session_name="Race")
    with pytest.raises(DataValidationError, match="Conflicting numbers"):
        transform_laps(pd.DataFrame([row, other]), meta)
