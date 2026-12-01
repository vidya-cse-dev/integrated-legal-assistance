from __future__ import annotations

from pathlib import Path
from typing import Any

import joblib
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.dummy import DummyRegressor
from sklearn.ensemble import GradientBoostingRegressor, RandomForestRegressor
from sklearn.impute import SimpleImputer
from sklearn.model_selection import KFold, cross_val_score, train_test_split
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder

from app.lawyer.ml.model_evaluation import feature_importances, regression_metrics
from app.lawyer.ml.preprocessing import MODEL_DIR

DURATION_TARGET = "duration_days"
DURATION_CATEGORICAL_FEATURES = (
    "case_category",
    "case_sub_category",
    "court_level",
    "jurisdiction",
    "court_type",
)
DURATION_NUMERIC_FEATURES = ("filing_year", "filing_month")
DURATION_FEATURES = (
    *DURATION_CATEGORICAL_FEATURES,
    *DURATION_NUMERIC_FEATURES,
)
RANDOM_STATE = 42


def _pipeline(estimator: Any | None = None) -> Pipeline:
    preprocessor = ColumnTransformer(
        transformers=[
            (
                "categorical",
                Pipeline(
                    steps=[
                        ("imputer", SimpleImputer(strategy="most_frequent")),
                        (
                            "encoder",
                            OneHotEncoder(
                                handle_unknown="ignore",
                                min_frequency=2,
                            ),
                        ),
                    ]
                ),
                list(DURATION_CATEGORICAL_FEATURES),
            ),
            (
                "numeric",
                Pipeline(steps=[("imputer", SimpleImputer(strategy="median"))]),
                list(DURATION_NUMERIC_FEATURES),
            ),
        ],
        remainder="drop",
    )
    return Pipeline(
        steps=[
            ("preprocessor", preprocessor),
            (
                "model",
                estimator
                if estimator is not None
                else RandomForestRegressor(
                    n_estimators=300,
                    min_samples_leaf=3,
                    max_features=1.0,
                    n_jobs=-1,
                    random_state=RANDOM_STATE,
                ),
            ),
        ]
    )


def select_duration_pipeline(
    features: pd.DataFrame,
    target: pd.Series,
) -> tuple[Pipeline, dict[str, Any]]:
    candidates = {
        "RandomForestRegressor": RandomForestRegressor(
            n_estimators=300,
            min_samples_leaf=3,
            max_features=1.0,
            n_jobs=-1,
            random_state=RANDOM_STATE,
        ),
        "GradientBoostingRegressor": GradientBoostingRegressor(
            loss="huber",
            n_estimators=200,
            max_depth=2,
            learning_rate=0.05,
            random_state=RANDOM_STATE,
        ),
        "DummyRegressor": DummyRegressor(strategy="median"),
    }
    splitter = KFold(
        n_splits=min(3, len(target)),
        shuffle=True,
        random_state=RANDOM_STATE,
    )
    cv_mae = {
        name: float(
            -cross_val_score(
                _pipeline(estimator),
                features,
                target,
                cv=splitter,
                scoring="neg_mean_absolute_error",
                n_jobs=1,
            ).mean()
        )
        for name, estimator in candidates.items()
    }
    selected_name = min(cv_mae, key=cv_mae.get)
    return _pipeline(candidates[selected_name]), {
        "selected_model": selected_name,
        "selection_metric": "training-only cross-validated MAE",
        "selection_cv_mae_days": cv_mae,
    }


def train_duration_model(
    cases: pd.DataFrame,
    model_path: Path | None = None,
) -> tuple[dict[str, Any], Path]:
    eligible = cases.loc[
        cases["duration_training_eligible"].fillna(False)
    ].copy()
    eligible = eligible.dropna(subset=[DURATION_TARGET])
    if len(eligible) < 10:
        raise ValueError(
            "At least 10 eligible disposed cases are required for a duration model."
        )
    if eligible[DURATION_TARGET].nunique() < 2:
        raise ValueError("Duration labels must contain at least two distinct values.")

    x = eligible.loc[:, list(DURATION_FEATURES)].copy()
    y = eligible[DURATION_TARGET].astype(float)
    x_train, x_test, y_train, y_test = train_test_split(
        x,
        y,
        test_size=0.2,
        random_state=RANDOM_STATE,
    )

    pipeline, selection = select_duration_pipeline(x_train, y_train)
    pipeline.fit(x_train, y_train)
    predictions = pipeline.predict(x_test)

    baseline_prediction = [float(y_train.median())] * len(y_test)
    metrics = regression_metrics(y_test, predictions)
    metrics["median_baseline"] = regression_metrics(y_test, baseline_prediction)
    metrics["beats_median_baseline"] = (
        metrics["mae_days"] < metrics["median_baseline"]["mae_days"]
    )
    metrics["test_rows"] = int(len(y_test))
    metrics["training_rows"] = int(len(y_train))
    metrics.update(selection)
    metrics["target_unit"] = "days"
    metrics["target_definition"] = (
        "decision/disposal date minus filing date; only resolved cases with "
        "nonnegative duration and decision dates on or before the training as-of date"
    )
    metrics["evaluation_note"] = (
        "Exploratory only: source provenance is unverified and held-out R-squared is "
        f"{metrics['r2']:.3f}. Do not treat this estimate as a reliable "
        "case-specific timeline."
    )
    metrics["features"] = list(DURATION_FEATURES)
    metrics["leakage_excluded_features"] = [
        "decision_date",
        "disposal_date",
        "duration_days",
        "case_status",
        "resolution_type",
        "actual_case_duration_months",
        "case_age_months",
        "number_of_hearings",
        "number_of_adjournments",
        "last_hearing_date",
        "next_hearing_date",
        "current_action_required",
        "pending_reason",
    ]
    metrics["feature_importance"] = feature_importances(pipeline)

    target_path = model_path or MODEL_DIR / "case_duration_random_forest.joblib"
    target_path.parent.mkdir(parents=True, exist_ok=True)
    joblib.dump(
        {
            "pipeline": pipeline,
            "features": list(DURATION_FEATURES),
            "target": DURATION_TARGET,
            "target_unit": "days",
            "random_state": RANDOM_STATE,
            "model_type": selection["selected_model"],
            "prediction_ready": metrics["beats_median_baseline"],
            "evaluation": {
                "mae_days": metrics["mae_days"],
                "rmse_days": metrics["rmse_days"],
                "r2": metrics["r2"],
                "beats_median_baseline": metrics["beats_median_baseline"],
                "evaluation_note": metrics["evaluation_note"],
            },
        },
        target_path,
    )
    return metrics, target_path
