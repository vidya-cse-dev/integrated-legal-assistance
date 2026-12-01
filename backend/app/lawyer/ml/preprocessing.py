from __future__ import annotations

from datetime import date
from pathlib import Path
from typing import Any, Sequence

import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parents[4]
DATASETS_DIR = PROJECT_ROOT / "datasets"
DEFAULT_CASE_DATASET = (
    DATASETS_DIR / "court" / "court_admin_historical_case_dataset.csv"
)
PROCESSED_DIR = DATASETS_DIR / "processed" / "lawyer_ml"
MODEL_DIR = Path(__file__).resolve().parent / "saved_models"

CASE_FIELDS = (
    "case_id",
    "filing_date",
    "decision_date",
    "case_status",
    "case_category",
    "case_sub_category",
    "case_stage",
    "case_complexity",
    "court_level",
    "jurisdiction",
    "court_type",
    "resolution_type",
)

FIELD_ALIASES = {
    "case_id": ("case_id", "cnr", "cino", "ddl_case_id", "case_number", "case_no"),
    "filing_date": ("filing_date", "date_of_filing", "date_filed"),
    "decision_date": (
        "disposal_date",
        "decision_date",
        "date_of_decision",
    ),
    "case_status": ("case_status", "status"),
    "case_category": ("case_category",),
    "case_sub_category": ("case_sub_category", "subcategory"),
    "case_stage": ("case_stage",),
    "case_complexity": ("case_complexity",),
    "court_level": ("court_level",),
    "jurisdiction": ("jurisdiction", "state_code"),
    "court_type": ("court_type",),
    "resolution_type": ("resolution_type", "disp_name_description"),
}
RESOLVED_STATUSES = {
    "closed",
    "completed",
    "decided",
    "disposed",
    "settled",
    "withdrawn",
}


def _column_map(columns: Sequence[object]) -> dict[str, object]:
    normalized = {str(column).strip().casefold(): column for column in columns}
    result: dict[str, object] = {}
    for canonical, aliases in FIELD_ALIASES.items():
        for alias in aliases:
            if alias in normalized:
                result[canonical] = normalized[alias]
                break
    return result


def canonicalize_case_frame(
    source: pd.DataFrame,
    source_name: str,
) -> pd.DataFrame:
    """Map known source column names without manufacturing missing values."""
    column_map = _column_map(source.columns)
    if "case_id" not in column_map:
        raise ValueError(f"{source_name} has no supported unique case identifier.")
    if "filing_date" not in column_map or "decision_date" not in column_map:
        raise ValueError(
            f"{source_name} must contain filing and decision/disposal dates."
        )

    canonical = pd.DataFrame(index=source.index)
    for field in CASE_FIELDS:
        source_column = column_map.get(field)
        canonical[field] = (
            source[source_column] if source_column is not None else None
        )
    canonical["source_file"] = source_name
    canonical["case_id"] = canonical["case_id"].astype("string").str.strip()
    canonical["case_id"] = canonical["case_id"].replace("", pd.NA)
    for field in CASE_FIELDS:
        if field not in {"case_id", "filing_date", "decision_date"}:
            canonical[field] = (
                canonical[field]
                .astype("string")
                .str.strip()
                .replace("", None)
                .astype("object")
            )
    for field in CASE_FIELDS:
        canonical[field] = canonical[field].where(
            canonical[field].notna(),
            None,
        )
    return canonical.reset_index(drop=True)


def _source_name(path: Path) -> str:
    try:
        return path.resolve().relative_to(PROJECT_ROOT).as_posix()
    except ValueError:
        return path.name


def _read_sources(paths: Sequence[Path]) -> tuple[pd.DataFrame, list[dict[str, Any]]]:
    frames: list[pd.DataFrame] = []
    source_reports: list[dict[str, Any]] = []
    for path in paths:
        if not path.is_file():
            raise FileNotFoundError(f"Case dataset was not found: {path}")
        frame = pd.read_csv(path, low_memory=False)
        source_name = _source_name(path)
        canonical = canonicalize_case_frame(frame, source_name)
        frames.append(canonical)
        source_reports.append(
            {
                "source": source_name,
                "rows": int(len(frame)),
                "columns": [str(column) for column in frame.columns],
            }
        )
    if not frames:
        raise ValueError("At least one case dataset is required.")
    return pd.concat(frames, ignore_index=True), source_reports


def prepare_case_data(
    paths: Sequence[Path] | None = None,
    as_of_date: date | None = None,
) -> tuple[pd.DataFrame, dict[str, Any]]:
    """Normalize supported case files and derive leakage-safe duration labels."""
    source_paths = list(paths) if paths is not None else [DEFAULT_CASE_DATASET]
    if not source_paths:
        raise ValueError("At least one case dataset is required.")

    frame, source_reports = _read_sources(source_paths)
    initial_rows = len(frame)
    exact_duplicate_subset = [
        field for field in CASE_FIELDS if field != "case_id"
    ]
    exact_duplicate_subset.insert(0, "case_id")
    exact_duplicates = int(frame.duplicated(exact_duplicate_subset).sum())
    frame = frame.drop_duplicates(exact_duplicate_subset, keep="first").copy()

    missing_ids = int(frame["case_id"].isna().sum())
    frame = frame.loc[frame["case_id"].notna()].copy()

    conflicting_ids = (
        frame.loc[frame["case_id"].duplicated(keep=False), "case_id"]
        .dropna()
        .unique()
    )
    conflicting_duplicate_rows = int(frame["case_id"].isin(conflicting_ids).sum())
    frame = frame.loc[~frame["case_id"].isin(conflicting_ids)].copy()

    raw_filing = frame["filing_date"].copy()
    raw_decision = frame["decision_date"].copy()
    frame["filing_date"] = pd.to_datetime(
        frame["filing_date"],
        errors="coerce",
        format="mixed",
    )
    frame["decision_date"] = pd.to_datetime(
        frame["decision_date"],
        errors="coerce",
        format="mixed",
    )
    invalid_filing_dates = int(
        (raw_filing.notna() & frame["filing_date"].isna()).sum()
    )
    invalid_decision_dates = int(
        (raw_decision.notna() & frame["decision_date"].isna()).sum()
    )
    missing_filing_dates = int(frame["filing_date"].isna().sum())
    missing_decision_dates = int(frame["decision_date"].isna().sum())

    today = as_of_date or date.today()
    as_of_timestamp = pd.Timestamp(today)
    frame["filing_year"] = frame["filing_date"].dt.year.astype("Int64")
    frame["filing_month"] = frame["filing_date"].dt.month.astype("Int64")
    frame["duration_days"] = (
        frame["decision_date"] - frame["filing_date"]
    ).dt.days.astype("Int64")

    status_present = frame["case_status"].notna()
    normalized_status = (
        frame["case_status"].fillna("").astype("string").str.casefold()
    )
    resolved = (
        normalized_status.isin(RESOLVED_STATUSES)
        if status_present.any()
        else frame["decision_date"].notna()
    )
    negative_duration = frame["duration_days"].lt(0).fillna(False)
    future_decision = frame["decision_date"].gt(as_of_timestamp).fillna(False)
    label_available = (
        resolved
        & frame["filing_date"].notna()
        & frame["decision_date"].notna()
        & ~negative_duration
    )
    frame["duration_training_eligible"] = label_available & ~future_decision

    reasons = pd.Series("eligible", index=frame.index, dtype="string")
    reasons.loc[frame["filing_date"].isna()] = "missing_or_invalid_filing_date"
    reasons.loc[
        frame["filing_date"].notna() & frame["decision_date"].isna()
    ] = "missing_or_invalid_decision_date"
    reasons.loc[
        frame["filing_date"].notna()
        & frame["decision_date"].notna()
        & ~resolved
    ] = "case_not_marked_resolved"
    reasons.loc[negative_duration] = "decision_before_filing"
    reasons.loc[future_decision & label_available] = "decision_after_as_of_date"
    frame["duration_exclusion_reason"] = reasons
    frame["duration_days"] = frame["duration_days"].where(label_available)

    eligible = frame.loc[frame["duration_training_eligible"]]
    report: dict[str, Any] = {
        "provenance": (
            "The supplied CSV provenance was not independently verified. "
            "Metrics are exploratory and must not be represented as validated "
            "real-world court performance."
        ),
        "as_of_date": today.isoformat(),
        "sources": source_reports,
        "input_rows": int(initial_rows),
        "exact_duplicate_rows_removed": exact_duplicates,
        "rows_missing_case_id_removed": missing_ids,
        "conflicting_duplicate_id_rows_removed": conflicting_duplicate_rows,
        "rows_after_deduplication": int(len(frame)),
        "invalid_filing_dates": invalid_filing_dates,
        "invalid_decision_dates": invalid_decision_dates,
        "missing_filing_dates": missing_filing_dates,
        "missing_decision_dates": missing_decision_dates,
        "future_decision_dates": int(future_decision.sum()),
        "negative_duration_rows": int(negative_duration.sum()),
        "resolved_cases_with_usable_dates": int(label_available.sum()),
        "duration_training_rows": int(len(eligible)),
        "duration_days": (
            {
                "min": int(eligible["duration_days"].min()),
                "median": float(eligible["duration_days"].median()),
                "max": int(eligible["duration_days"].max()),
            }
            if not eligible.empty
            else None
        ),
        "missing_values": {
            column: int(count)
            for column, count in frame.isna().sum().items()
            if count
        },
    }
    return frame.reset_index(drop=True), report


def save_preprocessed_data(
    frame: pd.DataFrame,
    report: dict[str, Any],
    output_dir: Path = PROCESSED_DIR,
) -> tuple[Path, Path]:
    output_dir.mkdir(parents=True, exist_ok=True)
    data_path = output_dir / "cleaned_cases.csv"
    report_path = output_dir / "preprocessing_report.json"
    frame.to_csv(data_path, index=False, date_format="%Y-%m-%d")
    import json

    report_path.write_text(
        json.dumps(report, indent=2, ensure_ascii=True) + "\n",
        encoding="utf-8",
    )
    return data_path, report_path
