"""Synthetic fixtures: no network, no database, no redistribution concerns."""

import pandas as pd
import pytest

from pipeline.transform.validate import (
    DataValidationError,
    raise_for_validation_errors,
    validate_laps,
    validate_results,
)


@pytest.fixture
def result():
    return pd.DataFrame(
        [
            {
                "season": 2025,
                "round_number": 1,
                "event_name": "Fixture GP",
                "session_name": "Race",
                "driver_code": "TST",
                "finish_position": 1,
                "points": 25.0,
            }
        ]
    )


@pytest.fixture
def lap():
    return pd.DataFrame(
        [
            {
                "season": 2025,
                "round_number": 1,
                "event_name": "Fixture GP",
                "session_name": "Race",
                "driver_code": "TST",
                "lap_number": 1,
                "lap_time_ms": 90000,
            }
        ]
    )


def test_valid_rows(result, lap):
    assert validate_results(result) == []
    assert validate_laps(lap) == []


@pytest.mark.parametrize("column", ["session_name", "points"])
def test_missing_result_columns(result, column):
    assert validate_results(result.drop(columns=column))


def test_missing_lap_session(lap):
    assert validate_laps(lap.drop(columns="session_name"))


def test_duplicates(result, lap):
    assert validate_results(pd.concat([result, result], ignore_index=True))
    assert validate_laps(pd.concat([lap, lap], ignore_index=True))


@pytest.mark.parametrize(
    "column,value",
    [
        ("points", -1),
        ("points", float("inf")),
        ("points", None),
        ("finish_position", 1.5),
        ("driver_code", " "),
        ("season", 1900),
    ],
)
def test_invalid_results(result, column, value):
    result[column] = value
    assert validate_results(result)


@pytest.mark.parametrize(
    "column,value",
    [
        ("lap_number", 0),
        ("lap_number", "bad"),
        ("lap_number", None),
        ("lap_time_ms", -1),
        ("round_number", 0),
        ("session_name", ""),
    ],
)
def test_invalid_laps(lap, column, value):
    lap[column] = value
    assert validate_laps(lap)


def test_nullable_measurements(result, lap):
    result["finish_position"] = None
    lap["lap_time_ms"] = None
    assert validate_results(result) == []
    assert validate_laps(lap) == []


def test_validation_failure(lap):
    with pytest.raises(DataValidationError):
        raise_for_validation_errors("Laps", validate_laps(lap.iloc[:0]))
