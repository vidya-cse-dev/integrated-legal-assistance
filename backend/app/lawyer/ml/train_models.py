from __future__ import annotations

import argparse
import json
from datetime import date
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import sklearn

from app.lawyer.ml.category_model import train_category_model
from app.lawyer.ml.duration_model import train_duration_model
from app.lawyer.ml.outcome_model import analyze_outcomes
from app.lawyer.ml.preprocessing import (
    DEFAULT_CASE_DATASET,
    PROCESSED_DIR,
    prepare_case_data,
    save_preprocessed_data,
)


def _json_safe(value: Any) -> Any:
    if isinstance(value, dict):
        return {str(key): _json_safe(item) for key, item in value.items()}
    if isinstance(value, list):
        return [_json_safe(item) for item in value]
    if isinstance(value, (np.integer,)):
        return int(value)
    if isinstance(value, (np.floating,)):
        return float(value)
    if isinstance(value, (np.bool_,)):
        return bool(value)
    if isinstance(value, (date, pd.Timestamp)):
        return value.isoformat()
    return value


def train_all(
    dataset_paths: list[Path] | None = None,
    as_of_date: date | None = None,
) -> dict[str, Any]:
    cases, preprocessing_report = prepare_case_data(
        dataset_paths,
        as_of_date=as_of_date,
    )
    cleaned_path, preprocessing_path = save_preprocessed_data(
        cases,
        preprocessing_report,
    )
    duration_metrics, duration_model_path = train_duration_model(cases)
    category_result = train_category_model(cases)
    category_metrics: dict[str, Any] | None
    category_model_path: Path | None
    if category_result is None:
        category_metrics = None
        category_model_path = None
    else:
        category_metrics, category_model_path = category_result

    report = {
        "training_status": "completed",
        "provenance_warning": preprocessing_report["provenance"],
        "preprocessing": preprocessing_report,
        "duration_model": {
            "model_path": str(duration_model_path),
            "metrics": duration_metrics,
        },
        "category_model": (
            {
                "model_path": str(category_model_path)
                if category_model_path is not None
                else None,
                "metrics": category_metrics,
            }
            if category_metrics is not None
            else {
                "supported": False,
                "reason": "No category labels were provided.",
            }
        ),
        "outcome_analysis": analyze_outcomes(cases),
        "training_metadata": {
            "trained_at": pd.Timestamp.now(tz="UTC").isoformat(),
            "python_numpy_version": np.__version__,
            "scikit_learn_version": sklearn.__version__,
            "random_state": 42,
            "cleaned_dataset": str(cleaned_path),
            "preprocessing_report": str(preprocessing_path),
        },
    }
    report_path = PROCESSED_DIR / "model_evaluation_report.json"
    report_path.write_text(
        json.dumps(_json_safe(report), indent=2, ensure_ascii=True) + "\n",
        encoding="utf-8",
    )
    return report


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Preprocess available case CSVs and train Lawyer ML models."
    )
    parser.add_argument(
        "--input",
        action="append",
        type=Path,
        help=(
            "Compatible case CSV path. Repeat to combine files. "
            f"Defaults to {DEFAULT_CASE_DATASET}."
        ),
    )
    parser.add_argument(
        "--as-of-date",
        type=date.fromisoformat,
        default=date.today(),
        help="Exclude later decision dates from training (YYYY-MM-DD).",
    )
    args = parser.parse_args()
    report = train_all(args.input, as_of_date=args.as_of_date)
    print(json.dumps(_json_safe(report), indent=2))


if __name__ == "__main__":
    main()
