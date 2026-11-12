from __future__ import annotations

from datetime import date
from numbers import Number
from typing import Any

import pandas as pd

REQUIRED_COLUMNS = {
    "case_number",
    "title",
    "case_type",
    "court_name",
    "filing_date",
}
ALLOWED_STATUSES = {
    "pending",
    "ongoing",
    "in_progress",
    "closed",
    "disposed",
    "unverified",
}
OPTIONAL_DATE_COLUMNS = {"decision_date", "next_hearing_date"}


def _is_empty(value: Any) -> bool:
    if value is None or pd.isna(value):
        return True
    return isinstance(value, str) and not value.strip()


def _parse_date(value: Any) -> date | None:
    if _is_empty(value):
        return None
    if isinstance(value, Number) and not isinstance(value, bool):
        return None
    try:
        parsed = pd.to_datetime(value, errors="raise")
    except (TypeError, ValueError, OverflowError):
        return None
    if pd.isna(parsed):
        return None
    return parsed.date()


def validate_dataset(
    dataframe: pd.DataFrame,
    duplicate_headers: list[str] | None = None,
) -> dict[str, Any]:
    columns = [str(column).strip() for column in dataframe.columns]
    missing_columns = sorted(REQUIRED_COLUMNS - set(columns))
    duplicate_columns = sorted(
        {column for column in columns if columns.count(column) > 1}
        | set(duplicate_headers or [])
    )
    warnings: list[str] = []
    errors: list[str] = []
    total_rows = int(len(dataframe.index))

    if not total_rows:
        errors.append("The dataset contains no records.")
    if missing_columns:
        errors.append("Missing required columns: " + ", ".join(missing_columns))
    if duplicate_columns:
        errors.append(
            "Duplicate column names are not allowed: "
            + ", ".join(column[:100] for column in duplicate_columns[:25])
        )
    if len(columns) > 100:
        warnings.append("Column names in this report are limited to the first 100.")

    extra_columns = sorted(
        set(columns)
        - REQUIRED_COLUMNS
        - OPTIONAL_DATE_COLUMNS
        - {"status", "status_source", "description"}
    )
    if extra_columns:
        visible_extras = [column[:100] for column in extra_columns[:25]]
        if len(extra_columns) > 25:
            visible_extras.append(f"and {len(extra_columns) - 25} more")
        warnings.append(
            "Unexpected columns are retained for review: "
            + ", ".join(visible_extras)
        )

    if duplicate_columns:
        row_errors = [
            {
                "row": row_number,
                "errors": ["Duplicate column names make this row ambiguous."],
            }
            for row_number in range(2, min(total_rows, 25) + 2)
        ]
        if total_rows > 25:
            warnings.append("Row-level error details are limited to the first 25 rows.")
        return {
            "total_rows": total_rows,
            "row_count": total_rows,
            "valid_rows": 0,
            "invalid_rows": total_rows,
            "columns": [column[:100] for column in columns[:100]],
            "errors": errors,
            "row_errors": row_errors,
            "invalid_row_numbers": list(range(2, total_rows + 2)),
            "duplicate_row_numbers": [],
            "warnings": warnings,
            "missing_columns": missing_columns,
            "validation_status": "invalid",
        }

    dataframe = dataframe.copy()
    source_indices = [int(index) for index in dataframe.index]
    dataframe.columns = columns
    row_error_map: dict[int, list[str]] = {}
    normalized_case_numbers: dict[str, list[int]] = {}

    for position, (_, row) in enumerate(dataframe.iterrows()):
        row_number = source_indices[position] + 2
        current_errors: list[str] = []
        current_errors.extend(
            f"Required column '{column}' is missing from the header."
            for column in missing_columns
        )
        for column in sorted(REQUIRED_COLUMNS & set(columns)):
            if _is_empty(row[column]):
                current_errors.append(f"{column} is required.")

        parsed_dates: dict[str, date] = {}
        for column in ("filing_date", "decision_date", "next_hearing_date"):
            if column not in dataframe.columns:
                continue
            if column in OPTIONAL_DATE_COLUMNS and _is_empty(row[column]):
                continue
            parsed = _parse_date(row[column])
            if parsed is None:
                current_errors.append(f"{column} is not a valid date.")
            else:
                parsed_dates[column] = parsed

        if "case_number" in dataframe.columns and not _is_empty(row["case_number"]):
            case_number = str(row["case_number"]).strip().casefold()
            normalized_case_numbers.setdefault(case_number, []).append(row_number)

        if "status" in dataframe.columns and not _is_empty(row["status"]):
            case_status = str(row["status"]).strip().casefold()
            if case_status not in ALLOWED_STATUSES:
                current_errors.append(
                    "status must be Pending, Ongoing, Closed, or unverified."
                )
            elif (
                case_status in {"disposed", "closed"}
                and "decision_date" not in parsed_dates
            ):
                current_errors.append("A closed case requires a valid decision_date.")
            elif case_status in {"pending", "ongoing", "in_progress"} and "decision_date" in parsed_dates:
                current_errors.append(
                    "A pending or ongoing case cannot have a decision_date."
                )
            elif case_status in {"disposed", "closed"} and "next_hearing_date" in parsed_dates:
                current_errors.append("A disposed case cannot have a next_hearing_date.")

        if (
            "filing_date" in parsed_dates
            and "decision_date" in parsed_dates
            and parsed_dates["decision_date"] < parsed_dates["filing_date"]
        ):
            current_errors.append("decision_date cannot be earlier than filing_date.")
        if (
            "filing_date" in parsed_dates
            and "next_hearing_date" in parsed_dates
            and parsed_dates["next_hearing_date"] < parsed_dates["filing_date"]
        ):
            current_errors.append("next_hearing_date cannot be earlier than filing_date.")

        if current_errors:
            row_error_map[row_number] = current_errors

    duplicate_rows = sorted(
        row_number
        for row_numbers in normalized_case_numbers.values()
        if len(row_numbers) > 1
        for row_number in row_numbers
    )
    for row_number in duplicate_rows:
        row_error_map.setdefault(row_number, []).append(
            "case_number is duplicated within this file."
        )

    invalid_rows = len(row_error_map)
    valid_rows = max(0, total_rows - invalid_rows)
    sampled_row_errors = sorted(row_error_map.items())[:25]
    row_errors = [
        {"row": row_number, "errors": row_messages}
        for row_number, row_messages in sampled_row_errors
    ]
    if invalid_rows > len(row_errors):
        warnings.append(
            f"Row-level error details are limited to the first {len(row_errors)} invalid rows."
        )
    validation_errors = errors[:]
    if invalid_rows:
        validation_errors.append(
            f"{invalid_rows} of {total_rows} rows contain validation errors."
        )
    return {
        "total_rows": total_rows,
        "row_count": total_rows,
        "valid_rows": valid_rows,
        "invalid_rows": invalid_rows,
        "columns": [column[:100] for column in columns[:100]],
        "errors": validation_errors,
        "row_errors": row_errors,
        "invalid_row_numbers": sorted(row_error_map),
        "duplicate_row_numbers": duplicate_rows,
        "warnings": warnings,
        "missing_columns": missing_columns,
        "validation_status": "valid" if not errors and invalid_rows == 0 else "invalid",
    }
