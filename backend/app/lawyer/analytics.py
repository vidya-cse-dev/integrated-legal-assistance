from __future__ import annotations

import json
from datetime import date
from pathlib import Path
from typing import Any

import pandas as pd

from app.lawyer.ml.preprocessing import DATASETS_DIR, PROCESSED_DIR

CASE_DATASET_PATH = (
    DATASETS_DIR / "court" / "court_admin_historical_case_dataset.csv"
)
MODEL_EVALUATION_PATH = PROCESSED_DIR / "model_evaluation_report.json"

RESOLVED_STATUSES = {
    "closed",
    "completed",
    "decided",
    "disposed",
    "settled",
    "withdrawn",
}
PENDING_STATUSES = {"awaiting filing", "filed", "new", "pending"}
ONGOING_STATUSES = {
    "active",
    "in progress",
    "ongoing",
    "under hearing",
    "under trial",
}


def _read_case_data(
    path: Path = CASE_DATASET_PATH,
) -> tuple[pd.DataFrame, dict[str, Any]]:
    if not path.is_file():
        raise FileNotFoundError(f"Historical case dataset was not found: {path}")

    frame = pd.read_csv(path, low_memory=False)
    required = {"case_id", "case_category", "case_status", "filing_date"}
    missing_columns = sorted(required.difference(frame.columns))
    if missing_columns:
        raise ValueError(
            "Historical case dataset is missing required columns: "
            + ", ".join(missing_columns)
        )

    source_rows = len(frame)
    exact_duplicates = int(frame.duplicated().sum())
    frame = frame.drop_duplicates(keep="first").copy()
    frame["case_id"] = frame["case_id"].astype("string").str.strip()
    missing_ids = int(frame["case_id"].isna().sum() + frame["case_id"].eq("").sum())
    frame = frame.loc[frame["case_id"].notna() & frame["case_id"].ne("")].copy()

    duplicate_ids = frame["case_id"].duplicated(keep=False)
    conflicting_ids = int(frame.loc[duplicate_ids, "case_id"].nunique())
    frame = frame.loc[~duplicate_ids].copy()

    invalid_dates: dict[str, int] = {}
    for column in ("filing_date", "disposal_date", "last_hearing_date"):
        if column in frame.columns:
            raw_dates = frame[column].copy()
            frame[column] = pd.to_datetime(
                frame[column],
                errors="coerce",
                format="mixed",
            )
            invalid_dates[column] = int(
                (raw_dates.notna() & frame[column].isna()).sum()
            )
    for column in ("number_of_hearings",):
        if column in frame.columns:
            frame[column] = pd.to_numeric(frame[column], errors="coerce")

    metadata = {
        "source": path.name,
        "source_rows": int(source_rows),
        "rows_after_deduplication": int(len(frame)),
        "exact_duplicate_rows_removed": exact_duplicates,
        "rows_missing_case_id_removed": missing_ids,
        "conflicting_case_ids_removed": conflicting_ids,
        "invalid_dates": invalid_dates,
        "rows_with_lawyer_attribution": (
            int(frame["lawyer_id"].notna().sum())
            if "lawyer_id" in frame.columns
            else 0
        ),
    }
    return frame.reset_index(drop=True), metadata


def _status_group(status: Any) -> str:
    value = "" if pd.isna(status) else str(status).strip().casefold()
    if value in RESOLVED_STATUSES:
        return "completed"
    if value in PENDING_STATUSES:
        return "pending"
    if value in ONGOING_STATUSES:
        return "ongoing"
    return "unknown"


def _counts(items: pd.Series) -> list[dict[str, Any]]:
    counts = items.fillna("Unspecified").astype(str).value_counts()
    return [
        {"label": str(label), "count": int(count)}
        for label, count in counts.items()
    ]


def _valid_resolved_durations(
    frame: pd.DataFrame,
    as_of_date: date,
) -> tuple[pd.Series, int]:
    if "disposal_date" not in frame.columns:
        return pd.Series(dtype="int64"), 0
    status = frame["case_status"].fillna("").astype(str).str.strip().str.casefold()
    filed = frame["filing_date"]
    disposed = frame["disposal_date"]
    duration = (disposed - filed).dt.days
    eligible = (
        status.isin(RESOLVED_STATUSES)
        & filed.notna()
        & disposed.notna()
        & duration.ge(0)
        & disposed.le(pd.Timestamp(as_of_date))
    )
    available_pairs = (
        status.isin(RESOLVED_STATUSES)
        & filed.notna()
        & disposed.notna()
    )
    return duration.loc[eligible].astype("int64"), int(available_pairs.sum() - eligible.sum())


def get_overview(
    path: Path = CASE_DATASET_PATH,
    as_of_date: date | None = None,
) -> dict[str, Any]:
    frame, metadata = _read_case_data(path)
    status_groups = frame["case_status"].map(_status_group)
    grouped_counts = status_groups.value_counts()
    today = as_of_date or date.today()
    durations, excluded_duration_rows = _valid_resolved_durations(frame, today)
    court_column = "court_type" if "court_type" in frame.columns else None
    court_level_column = "court_level" if "court_level" in frame.columns else None
    categories = _counts(frame["case_category"])
    status_distribution = _counts(frame["case_status"])
    limitations = [
        "No lawyer-case relationships are present; these statistics are not attributable to individual lawyers.",
        "No named court column is present; court distribution uses court_type and court_level.",
        "The source provenance is not independently verified; metrics are exploratory.",
    ]
    return {
        "total_cases": int(len(frame)),
        "pending_cases": int(grouped_counts.get("pending", 0)),
        "ongoing_cases": int(grouped_counts.get("ongoing", 0)),
        "completed_cases": int(grouped_counts.get("completed", 0)),
        "unclassified_status_cases": int(grouped_counts.get("unknown", 0)),
        "status_distribution": status_distribution,
        "category_distribution": categories,
        "average_duration_days": (
            round(float(durations.mean()), 2) if not durations.empty else None
        ),
        "duration_case_count": int(len(durations)),
        "duration_rows_excluded_as_invalid_or_future": excluded_duration_rows,
        "court_type_distribution": (
            _counts(frame[court_column]) if court_column else []
        ),
        "court_level_distribution": (
            _counts(frame[court_level_column]) if court_level_column else []
        ),
        "source": metadata,
        "limitations": limitations,
    }


def _monthly_counts(dates: pd.Series) -> dict[str, int]:
    valid = dates.dropna()
    if valid.empty:
        return {}
    months = valid.dt.to_period("M").astype(str)
    return {str(month): int(count) for month, count in months.value_counts().items()}


def get_case_trends(
    path: Path = CASE_DATASET_PATH,
    as_of_date: date | None = None,
) -> dict[str, Any]:
    frame, _ = _read_case_data(path)
    today = pd.Timestamp(as_of_date or date.today())
    valid_filings = frame["filing_date"].notna() & frame["filing_date"].le(today)
    filed_counts = _monthly_counts(frame.loc[valid_filings, "filing_date"])
    future_filings_excluded = int(
        (frame["filing_date"].notna() & frame["filing_date"].gt(today)).sum()
    )

    if "disposal_date" in frame.columns:
        statuses = (
            frame["case_status"].fillna("").astype(str).str.strip().str.casefold()
        )
        valid_disposals = (
            statuses.isin(RESOLVED_STATUSES)
            & frame["filing_date"].notna()
            & frame["disposal_date"].notna()
            & frame["disposal_date"].ge(frame["filing_date"])
            & frame["disposal_date"].le(today)
        )
        disposed_counts = _monthly_counts(
            frame.loc[valid_disposals, "disposal_date"]
        )
        future_disposals_excluded = int(
            (statuses.isin(RESOLVED_STATUSES) & frame["disposal_date"].gt(today)).sum()
        )
    else:
        disposed_counts = {}
        future_disposals_excluded = 0

    all_months = sorted(set(filed_counts) | set(disposed_counts))
    return {
        "trends": [
            {
                "month": month,
                "filed": filed_counts.get(month, 0),
                "disposed": disposed_counts.get(month, 0),
            }
            for month in all_months
        ],
        "future_disposal_dates_excluded": future_disposals_excluded,
        "future_filing_dates_excluded": future_filings_excluded,
        "note": (
            "Disposals are counted from resolved records with valid disposal dates "
            "on or after filing and not later than the current reporting date."
        ),
    }


def get_case_categories(path: Path = CASE_DATASET_PATH) -> dict[str, Any]:
    frame, _ = _read_case_data(path)
    return {
        "categories": _counts(frame["case_category"]),
        "total_cases": int(len(frame)),
    }


def get_hearing_trends(
    path: Path = CASE_DATASET_PATH,
    as_of_date: date | None = None,
) -> dict[str, Any]:
    frame, _ = _read_case_data(path)
    if "last_hearing_date" not in frame.columns or "number_of_hearings" not in frame.columns:
        return {
            "total_reported_hearings": None,
            "average_reported_hearings_per_case": None,
            "cases_with_hearing_date": 0,
            "monthly_trends": [],
            "available": False,
            "note": "The dataset does not include case-level hearing summaries.",
        }

    today = pd.Timestamp(as_of_date or date.today())
    valid_date = frame["last_hearing_date"].notna() & frame["last_hearing_date"].le(today)
    hearing_frame = frame.loc[valid_date].copy()
    hearing_frame["hearing_month"] = (
        hearing_frame["last_hearing_date"].dt.to_period("M").astype(str)
    )
    hearing_frame["number_of_hearings"] = hearing_frame[
        "number_of_hearings"
    ].fillna(0)
    monthly = (
        hearing_frame.groupby("hearing_month", as_index=False)
        .agg(
            cases_with_last_hearing=("case_id", "count"),
            reported_hearings=("number_of_hearings", "sum"),
        )
        .sort_values("hearing_month")
    )
    return {
        "total_reported_hearings": int(
            hearing_frame["number_of_hearings"].sum()
        ),
        "average_reported_hearings_per_case": (
            round(float(hearing_frame["number_of_hearings"].mean()), 2)
            if not hearing_frame["number_of_hearings"].dropna().empty
            else None
        ),
        "cases_with_hearing_date": int(len(hearing_frame)),
        "future_last_hearing_dates_excluded": int(
            (frame["last_hearing_date"].notna() & frame["last_hearing_date"].gt(today)).sum()
        ),
        "monthly_trends": [
            {
                "month": str(row.hearing_month),
                "cases_with_last_hearing": int(row.cases_with_last_hearing),
                "reported_hearings": int(row.reported_hearings),
            }
            for row in monthly.itertuples(index=False)
        ],
        "available": True,
        "note": (
            "The source contains one last_hearing_date and a cumulative "
            "number_of_hearings per case, not individual hearing-event rows. "
            "Monthly reported_hearings groups each case's cumulative count by "
            "its last recorded hearing month; it is not an event-level hearing count."
        ),
    }


def _historical_examples_frame(cases: list[dict[str, Any]]) -> pd.DataFrame:
    frame = pd.DataFrame(
        cases,
        columns=[
            "case_number",
            "case_type",
            "status",
            "filing_date",
            "disposal_date",
            "last_hearing_date",
            "number_of_hearings",
            "court_type",
            "court_level",
            "resolution_type",
        ],
    ).rename(
        columns={
            "case_number": "case_id",
            "case_type": "case_category",
            "status": "case_status",
        }
    )
    for column in ("filing_date", "disposal_date", "last_hearing_date"):
        frame[column] = pd.to_datetime(frame[column], errors="coerce", format="mixed")
    frame["number_of_hearings"] = pd.to_numeric(
        frame["number_of_hearings"],
        errors="coerce",
    )
    return frame


def get_historical_examples_overview(
    cases: list[dict[str, Any]],
    source: dict[str, Any],
    as_of_date: date | None = None,
) -> dict[str, Any]:
    frame = _historical_examples_frame(cases)
    groups = frame["case_status"].map(_status_group).value_counts()
    durations, excluded_durations = _valid_resolved_durations(
        frame,
        as_of_date or date.today(),
    )
    return {
        "total_cases": int(len(frame)),
        "pending_cases": int(groups.get("pending", 0)),
        "ongoing_cases": int(groups.get("ongoing", 0)),
        "completed_cases": int(groups.get("completed", 0)),
        "unclassified_status_cases": int(groups.get("unknown", 0)),
        "status_distribution": _counts(frame["case_status"]),
        "category_distribution": _counts(frame["case_category"]),
        "average_duration_days": (
            round(float(durations.mean()), 2) if not durations.empty else None
        ),
        "duration_case_count": int(len(durations)),
        "duration_rows_excluded_as_invalid_or_future": excluded_durations,
        "court_distribution": _counts(frame["court_type"]),
        "court_type_distribution": _counts(frame["court_type"]),
        "court_level_distribution": _counts(frame["court_level"]),
        "source": source,
        "limitations": [
            "These are shared historical sample examples matched to your profile specialization, not cases verified as handled by you.",
            "Only the same up-to-10 examples shown in My Cases are included in these dashboard statistics.",
        ],
    }


def get_historical_examples_trends(
    cases: list[dict[str, Any]],
    as_of_date: date | None = None,
) -> dict[str, Any]:
    frame = _historical_examples_frame(cases)
    today = pd.Timestamp(as_of_date or date.today())
    valid_filings = frame["filing_date"].notna() & frame["filing_date"].le(today)
    filings = _monthly_counts(frame.loc[valid_filings, "filing_date"])
    resolved = frame["case_status"].fillna("").astype(str).str.strip().str.casefold()
    valid_disposals = (
        resolved.isin(RESOLVED_STATUSES)
        & frame["filing_date"].notna()
        & frame["disposal_date"].notna()
        & frame["disposal_date"].ge(frame["filing_date"])
        & frame["disposal_date"].le(today)
    )
    disposals = _monthly_counts(frame.loc[valid_disposals, "disposal_date"])
    months = sorted(set(filings) | set(disposals))
    return {
        "trends": [
            {
                "month": month,
                "filed": filings.get(month, 0),
                "disposed": disposals.get(month, 0),
            }
            for month in months
        ],
        "future_filing_dates_excluded": int(
            (frame["filing_date"].notna() & frame["filing_date"].gt(today)).sum()
        ),
        "future_disposal_dates_excluded": int(
            (
                resolved.isin(RESOLVED_STATUSES)
                & frame["disposal_date"].notna()
                & frame["disposal_date"].gt(today)
            ).sum()
        ),
        "source": "my_cases_historical_examples",
    }


def get_historical_examples_categories(
    cases: list[dict[str, Any]],
) -> dict[str, Any]:
    frame = _historical_examples_frame(cases)
    return {
        "categories": _counts(frame["case_category"]),
        "total_cases": int(len(frame)),
        "source": "my_cases_historical_examples",
    }


def get_historical_examples_hearing_trends(
    cases: list[dict[str, Any]],
    as_of_date: date | None = None,
) -> dict[str, Any]:
    frame = _historical_examples_frame(cases)
    today = pd.Timestamp(as_of_date or date.today())
    valid_dates = (
        frame["last_hearing_date"].notna()
        & frame["last_hearing_date"].le(today)
    )
    hearing_frame = frame.loc[valid_dates].copy()
    hearing_frame["hearing_month"] = (
        hearing_frame["last_hearing_date"].dt.to_period("M").astype(str)
    )
    monthly = (
        hearing_frame.groupby("hearing_month", as_index=False)
        .agg(
            cases_with_last_hearing=("case_id", "count"),
            reported_hearings=("number_of_hearings", "sum"),
        )
        .sort_values("hearing_month")
    )
    counts = hearing_frame["number_of_hearings"].dropna()
    return {
        "total_reported_hearings": (
            int(counts.sum()) if not counts.empty else None
        ),
        "average_reported_hearings_per_case": (
            round(float(counts.mean()), 2) if not counts.empty else None
        ),
        "cases_with_hearing_date": int(len(hearing_frame)),
        "monthly_trends": [
            {
                "month": str(row.hearing_month),
                "cases_with_last_hearing": int(row.cases_with_last_hearing),
                "reported_hearings": (
                    int(row.reported_hearings)
                    if pd.notna(row.reported_hearings)
                    else 0
                ),
            }
            for row in monthly.itertuples(index=False)
        ],
        "available": bool(not hearing_frame.empty and not counts.empty),
        "source": "my_cases_historical_examples",
        "note": (
            "Uses the cumulative hearing counts and last-hearing dates from the "
            "same historical examples shown in My Cases. This is not an event-level hearing history."
        ),
    }


def get_model_evaluation(path: Path | None = None) -> dict[str, Any]:
    path = path or MODEL_EVALUATION_PATH
    if not path.is_file():
        raise FileNotFoundError(
            "Model evaluation report is missing. Train models with "
            "`python -m app.lawyer.ml.train_models` from the backend directory."
        )
    report = json.loads(path.read_text(encoding="utf-8"))
    duration_model = report.get("duration_model") or {}
    category_model = report.get("category_model") or {}
    training_metadata = report.get("training_metadata") or {}
    return {
        "training_status": report.get("training_status"),
        "provenance_warning": report.get("provenance_warning"),
        "duration_model": {"metrics": duration_model.get("metrics")},
        "category_model": {
            "metrics": category_model.get("metrics"),
            "supported": category_model.get("supported"),
        },
        "outcome_analysis": report.get("outcome_analysis"),
        "training_metadata": {
            key: training_metadata[key]
            for key in (
                "trained_at",
                "python_numpy_version",
                "scikit_learn_version",
                "random_state",
            )
            if key in training_metadata
        },
    }
