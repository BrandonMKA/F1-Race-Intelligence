import numpy as np
import pandas as pd


class DataValidationError(ValueError):
    """Raised when transformed data fails quality checks."""


def _validate_number(
    frame: pd.DataFrame,
    column: str,
    errors: list[str],
    *,
    minimum: int,
    integer: bool = False,
    nullable: bool = True,
) -> None:
    values = frame[column]
    present = values.dropna()
    numeric = pd.to_numeric(present, errors="coerce")
    invalid = numeric.isna() | ~np.isfinite(numeric) | (numeric < minimum)
    if integer:
        invalid |= numeric.mod(1).ne(0)
    if invalid.any() or (not nullable and values.isna().any()):
        errors.append(f"Invalid values in {column}.")


def _validate_identity(frame: pd.DataFrame, label: str, errors: list[str]) -> None:
    for column in ("event_name", "session_name", "driver_code"):
        values = frame[column].astype("string").str.strip()
        if values.isna().any() or values.eq("").fillna(False).any():
            errors.append(f"{label} contain missing {column} values.")
    _validate_number(
        frame, "season", errors, minimum=1950, integer=True, nullable=False
    )
    _validate_number(
        frame, "round_number", errors, minimum=1, integer=True, nullable=False
    )


def validate_results(
    results: pd.DataFrame,
) -> list[str]:
    """Return a list of validation errors for race results."""

    errors: list[str] = []

    if results.empty:
        errors.append("Results table is empty.")
        return errors

    required_columns = [
        "season",
        "round_number",
        "event_name",
        "session_name",
        "driver_code",
        "finish_position",
        "points",
    ]

    missing_columns = [
        column for column in required_columns if column not in results.columns
    ]

    if missing_columns:
        errors.append(f"Results table is missing columns: {missing_columns}")

        return errors

    _validate_identity(results, "Results", errors)

    duplicate_count = results.duplicated(
        subset=[
            "season",
            "round_number",
            "session_name",
            "driver_code",
        ]
    ).sum()

    if duplicate_count > 0:
        errors.append(f"Results contain {duplicate_count} duplicate driver records.")

    _validate_number(results, "finish_position", errors, minimum=1, integer=True)
    _validate_number(results, "points", errors, minimum=0, nullable=False)

    return errors


def validate_laps(
    laps: pd.DataFrame,
) -> list[str]:
    """Return a list of validation errors for lap data."""

    errors: list[str] = []

    if laps.empty:
        errors.append("Laps table is empty.")
        return errors

    required_columns = [
        "season",
        "round_number",
        "event_name",
        "session_name",
        "driver_code",
        "lap_number",
        "lap_time_ms",
    ]

    missing_columns = [
        column for column in required_columns if column not in laps.columns
    ]

    if missing_columns:
        errors.append(f"Laps table is missing columns: {missing_columns}")

        return errors

    _validate_identity(laps, "Laps", errors)

    _validate_number(
        laps, "lap_number", errors, minimum=1, integer=True, nullable=False
    )
    _validate_number(laps, "lap_time_ms", errors, minimum=1, integer=True)

    duplicate_count = laps.duplicated(
        subset=[
            "season",
            "round_number",
            "session_name",
            "driver_code",
            "lap_number",
        ]
    ).sum()

    if duplicate_count > 0:
        errors.append(f"Laps contain {duplicate_count} duplicate driver-lap records.")

    return errors


def raise_for_validation_errors(
    dataset_name: str,
    errors: list[str],
) -> None:
    """Raise an exception if any validation errors exist."""

    if not errors:
        return

    formatted_errors = "\n".join(f"- {error}" for error in errors)

    raise DataValidationError(f"{dataset_name} failed validation:\n{formatted_errors}")
