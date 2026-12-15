from __future__ import annotations

from datetime import date
from typing import Any, Mapping

import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.dummy import DummyClassifier, DummyRegressor
from sklearn.ensemble import GradientBoostingRegressor, RandomForestClassifier, RandomForestRegressor
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.model_selection import KFold, StratifiedKFold, cross_val_score, train_test_split
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.lawyer.ml.model_evaluation import (
    classification_metrics,
    feature_importances,
    regression_metrics,
)
RANDOM_STATE = 42
MINIMUM_DURATION_CASES = 10
MINIMUM_CATEGORY_ROWS_PER_CLASS = 5
DURATION_CATEGORICAL_FEATURES = ("case_type", "court_type")
DURATION_NUMERIC_FEATURES = ("filing_year", "filing_month")
DURATION_FEATURES = (*DURATION_CATEGORICAL_FEATURES, *DURATION_NUMERIC_FEATURES)
CATEGORY_CATEGORICAL_FEATURES = ("court_type",)
CATEGORY_NUMERIC_FEATURES = ("filing_year", "filing_month")
CATEGORY_FEATURES = (*CATEGORY_CATEGORICAL_FEATURES, *CATEGORY_NUMERIC_FEATURES)
CATEGORY_TARGET = "case_sub_category"
RESOLVED_STATUS = "closed"


def _empty_case_frame() -> pd.DataFrame:
    return pd.DataFrame(
        columns=[
            "case_id",
            "case_type",
            "case_sub_category",
            "court_type",
            "filing_date",
            "case_status",
            "decision_date",
            "filing_year",
            "filing_month",
            "duration_days",
            "duration_training_eligible",
        ]
    )


def load_lawyer_historical_examples(
    db: Session,
    lawyer_user_id: int,
) -> tuple[pd.DataFrame, dict[str, Any]]:
    from app.lawyer.profile_routes import (
        get_historical_case_examples_for_specialization,
    )

    profile = db.execute(
        text("""
            SELECT specialization
            FROM lawyers
            WHERE auth_user_id = :lawyer_user_id
        """),
        {"lawyer_user_id": lawyer_user_id},
    ).mappings().first()
    if profile is None:
        return _empty_case_frame(), {
            "available": False,
            "source": "my_cases_historical_examples",
            "case_count": 0,
            "reason": "A linked lawyer profile is required to select historical examples.",
        }

    examples = get_historical_case_examples_for_specialization(
        profile["specialization"]
    )
    reason = None
    if not examples["cases"]:
        reason = examples.get("notice") or (
            "No historical cases are available for this specialization."
        )
    records: list[dict[str, Any]] = []
    for example in examples["cases"]:
        status = str(example.get("status") or "").strip().casefold()
        resolved = status in {
            "closed",
            "complete",
            "completed",
            "decided",
            "disposed",
            "settled",
            "withdrawn",
        }
        records.append(
            {
                "case_id": str(example["case_number"]),
                "case_type": str(example.get("case_type") or "").strip() or pd.NA,
                "case_sub_category": (
                    str(example.get("case_sub_category") or "").strip() or pd.NA
                ),
                "court_type": str(example.get("court_type") or "").strip() or pd.NA,
                "filing_date": example.get("filing_date"),
                "case_status": "closed" if resolved else status,
                "decision_date": example.get("disposal_date"),
            }
        )

    frame = pd.DataFrame(
        records,
        columns=[
            "case_id",
            "case_type",
            "case_sub_category",
            "court_type",
            "filing_date",
            "case_status",
            "decision_date",
        ],
    )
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
    frame["filing_year"] = frame["filing_date"].dt.year.astype("Int64")
    frame["filing_month"] = frame["filing_date"].dt.month.astype("Int64")
    frame["duration_days"] = (
        frame["decision_date"] - frame["filing_date"]
    ).dt.days.astype("Int64")
    frame["duration_training_eligible"] = (
        frame["case_status"].eq(RESOLVED_STATUS)
        & frame["filing_date"].notna()
        & frame["decision_date"].notna()
        & frame["duration_days"].ge(0).fillna(False)
        & frame["decision_date"].le(pd.Timestamp(date.today())).fillna(False)
    )
    scope = (
        "specialization_matched_my_cases_historical_examples"
        if examples["match_type"] == "specialization_matched"
        else f"{examples['match_type']}_historical_context"
    )
    source = {
        "available": bool(records),
        "source": "my_cases_historical_examples",
        "case_count": len(records),
        "matched_category": examples["matched_category"],
        "matched_categories": examples["matched_categories"],
        "match_type": examples["match_type"],
        "specialization": profile["specialization"],
        "scope": scope,
        "notice": examples["notice"],
        **({"reason": reason} if reason else {}),
    }
    return frame, source


def _categorical_pipeline(
    categorical_features: tuple[str, ...],
    numeric_features: tuple[str, ...],
    estimator: Any,
) -> Pipeline:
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
                list(categorical_features),
            ),
            (
                "numeric",
                Pipeline(steps=[("imputer", SimpleImputer(strategy="median"))]),
                list(numeric_features),
            ),
        ],
        remainder="drop",
    )
    return Pipeline(
        steps=[
            ("preprocessor", preprocessor),
            ("model", estimator),
        ]
    )


def _duration_pipeline(estimator: Any | None = None) -> Pipeline:
    return _categorical_pipeline(
        DURATION_CATEGORICAL_FEATURES,
        DURATION_NUMERIC_FEATURES,
        estimator if estimator is not None else RandomForestRegressor(
            n_estimators=300,
            min_samples_leaf=2,
            max_features=1.0,
            random_state=RANDOM_STATE,
            n_jobs=-1,
        ),
    )


def _category_pipeline(estimator: Any | None = None) -> Pipeline:
    return _categorical_pipeline(
        CATEGORY_CATEGORICAL_FEATURES,
        CATEGORY_NUMERIC_FEATURES,
        estimator if estimator is not None else RandomForestClassifier(
            n_estimators=300,
            min_samples_leaf=2,
            class_weight="balanced_subsample",
            random_state=RANDOM_STATE,
            n_jobs=-1,
        ),
    )


def _select_duration_pipeline(
    features: pd.DataFrame,
    target: pd.Series,
) -> tuple[Pipeline, dict[str, Any]]:
    candidates = {
        "RandomForestRegressor": RandomForestRegressor(
            n_estimators=300,
            min_samples_leaf=2,
            max_features=1.0,
            random_state=RANDOM_STATE,
            n_jobs=-1,
        ),
        "GradientBoostingRegressor": GradientBoostingRegressor(
            loss="huber",
            n_estimators=200,
            learning_rate=0.05,
            max_depth=2,
            random_state=RANDOM_STATE,
        ),
        "DummyRegressor": DummyRegressor(strategy="median"),
    }
    splitter = KFold(
        n_splits=min(3, len(target)),
        shuffle=True,
        random_state=RANDOM_STATE,
    )
    scores = {
        name: float(
            -cross_val_score(
                _duration_pipeline(estimator),
                features,
                target,
                cv=splitter,
                scoring="neg_mean_absolute_error",
                n_jobs=1,
            ).mean()
        )
        for name, estimator in candidates.items()
    }
    selected = min(scores, key=scores.get)
    return _duration_pipeline(candidates[selected]), {
        "selected_model": selected,
        "selection_metric": "training-only cross-validated MAE",
        "selection_cv_mae_days": scores,
    }


def _select_category_pipeline(
    features: pd.DataFrame,
    target: pd.Series,
) -> tuple[Pipeline, dict[str, Any]]:
    candidates = {
        "RandomForestClassifier": RandomForestClassifier(
            n_estimators=300,
            min_samples_leaf=2,
            class_weight="balanced_subsample",
            random_state=RANDOM_STATE,
            n_jobs=-1,
        ),
        "LogisticRegression": LogisticRegression(
            class_weight="balanced",
            max_iter=5000,
            random_state=RANDOM_STATE,
        ),
        "DummyClassifier": DummyClassifier(strategy="most_frequent"),
    }
    splitter = StratifiedKFold(
        n_splits=min(3, int(target.value_counts().min())),
        shuffle=True,
        random_state=RANDOM_STATE,
    )
    scores = {
        name: float(
            cross_val_score(
                _category_pipeline(estimator),
                features,
                target,
                cv=splitter,
                scoring="accuracy",
                n_jobs=1,
            ).mean()
        )
        for name, estimator in candidates.items()
    }
    selected = max(scores, key=scores.get)
    return _category_pipeline(candidates[selected]), {
        "selected_model": selected,
        "selection_metric": "training-only cross-validated accuracy",
        "selection_cv_accuracy": scores,
    }


def _duration_metrics(frame: pd.DataFrame) -> dict[str, Any]:
    eligible = frame.loc[
        frame["duration_training_eligible"].fillna(False)
    ].dropna(subset=["duration_days"])
    result: dict[str, Any] = {
        "model_type": "RandomForestRegressor",
        "supported": False,
        "case_count": int(len(eligible)),
        "minimum_cases": MINIMUM_DURATION_CASES,
        "features": list(DURATION_FEATURES),
        "target": "duration_days",
    }
    if len(eligible) < MINIMUM_DURATION_CASES:
        result["reason"] = (
            f"The specialization-matched historical examples contain {len(eligible)} "
            "eligible resolved cases; "
            f"at least {MINIMUM_DURATION_CASES} are required to evaluate a "
            "duration model."
        )
        return result
    if eligible["duration_days"].nunique() < 2:
        result["reason"] = (
            "The resolved historical examples do not contain at least two distinct "
            "duration values."
        )
        return result

    x = eligible.loc[:, list(DURATION_FEATURES)].copy()
    y = eligible["duration_days"].astype(float)
    x_train, x_test, y_train, y_test = train_test_split(
        x,
        y,
        test_size=0.2,
        random_state=RANDOM_STATE,
    )
    pipeline, selection = _select_duration_pipeline(x_train, y_train)
    pipeline.fit(x_train, y_train)
    predictions = pipeline.predict(x_test)
    metrics = regression_metrics(y_test, predictions)
    baseline = regression_metrics(
        y_test,
        [float(y_train.median())] * len(y_test),
    )
    beats_median_baseline = metrics["mae_days"] < baseline["mae_days"]
    pipeline.fit(x, y)
    return {
        **result,
        **selection,
        "supported": True,
        **metrics,
        "median_baseline": baseline,
        "training_rows": int(len(x_train)),
        "test_rows": int(len(x_test)),
        "beats_median_baseline": beats_median_baseline,
        "feature_importance": feature_importances(pipeline),
        "evaluation_note": (
            "The metrics use a held-out split; the final model uses all eligible "
            "specialization-matched examples. These are shared sample data, not "
            "verified cases handled by this lawyer, and are not a guaranteed timeline."
        ),
    }


def _category_metrics(frame: pd.DataFrame) -> dict[str, Any]:
    labeled = frame.dropna(subset=[CATEGORY_TARGET]).copy()
    labels = labeled[CATEGORY_TARGET].astype(str).str.strip()
    valid_labels = labels.ne("") & labels.ne("<NA>")
    labeled = labeled.loc[valid_labels].copy()
    labels = labels.loc[valid_labels]
    counts = labels.value_counts()
    result: dict[str, Any] = {
        "model_type": "RandomForestClassifier",
        "supported": False,
        "case_count": int(len(labeled)),
        "class_count": int(len(counts)),
        "class_counts": {str(name): int(count) for name, count in counts.items()},
        "minimum_rows_per_class": MINIMUM_CATEGORY_ROWS_PER_CLASS,
        "features": list(CATEGORY_FEATURES),
        "target": CATEGORY_TARGET,
    }
    if (
        len(counts) < 2
        or int(counts.min()) < MINIMUM_CATEGORY_ROWS_PER_CLASS
    ):
        result["reason"] = (
            "The specialization-matched historical examples do not contain enough "
            "reliable subcategory labels to train a classifier. Subcategory prediction "
            "requires at least two subcategories, "
            f"with at least {MINIMUM_CATEGORY_ROWS_PER_CLASS} examples in "
            "each subcategory."
        )
        return result

    x = labeled.loc[:, list(CATEGORY_FEATURES)].copy()
    x_train, x_test, y_train, y_test = train_test_split(
        x,
        labels,
        test_size=0.2,
        random_state=RANDOM_STATE,
        stratify=labels,
    )
    pipeline, selection = _select_category_pipeline(x_train, y_train)
    pipeline.fit(x_train, y_train)
    predictions = pipeline.predict(x_test)
    classes = sorted(labels.unique())
    metrics = classification_metrics(y_test, predictions, classes)
    baseline = float(y_train.value_counts(normalize=True).max())
    ready = metrics["accuracy"] > baseline
    pipeline.fit(x, labels)
    return {
        **result,
        **selection,
        "supported": True,
        **metrics,
        "training_rows": int(len(x_train)),
        "test_rows": int(len(x_test)),
        "majority_baseline_accuracy": baseline,
        "prediction_ready": ready,
        "feature_importance": feature_importances(pipeline),
        "evaluation_note": (
            "Held-out accuracy did not exceed the majority-subcategory baseline "
            "for this specialization-matched sample; predictions are experimental."
            if not ready
            else "Held-out accuracy exceeded the majority-subcategory baseline "
            "for this specialization-matched sample; independent validation is still required."
        ),
    }


def personal_model_report(
    db: Session,
    lawyer_user_id: int,
) -> tuple[pd.DataFrame, dict[str, Any]]:
    frame, scope = load_lawyer_historical_examples(db, lawyer_user_id)
    report = {
        "training_scope": scope["scope"],
        "source": scope,
        "duration_model": _duration_metrics(frame),
        "category_model": _category_metrics(frame),
        "case_status_counts": (
            {
                str(name): int(count)
                for name, count in frame["case_status"].value_counts().items()
            }
            if not frame.empty
            else {}
        ),
        "limitations": [
            scope["notice"],
            "The model uses the historical records available in this profile's context; they are not cases verified as handled by this lawyer.",
            "No Court-linked case records are included.",
        ],
    }
    if not scope["available"]:
        report["duration_model"]["reason"] = scope["reason"]
        report["category_model"]["reason"] = scope["reason"]
    return frame, report


def _input_features(
    payload: Mapping[str, Any],
    features: tuple[str, ...],
) -> pd.DataFrame:
    filing_value = payload.get("filing_date")
    if filing_value is None or not str(filing_value).strip():
        raise ValueError("filing_date is required.")
    try:
        filing_date = pd.to_datetime(
            filing_value,
            errors="raise",
            format="mixed",
        )
    except (TypeError, ValueError, OverflowError) as exc:
        raise ValueError("filing_date must be a valid date.") from exc
    if pd.isna(filing_date):
        raise ValueError("filing_date must be a valid date.")

    values = {
        "case_type": payload.get("case_type") or np.nan,
        "court_type": payload.get("court_type") or np.nan,
        "filing_year": int(filing_date.year),
        "filing_month": int(filing_date.month),
    }
    return pd.DataFrame([values], columns=list(features))


def predict_personal_duration(
    frame: pd.DataFrame,
    payload: Mapping[str, Any],
) -> dict[str, Any]:
    report = _duration_metrics(frame)
    if not report["supported"]:
        raise ValueError(report["reason"])
    x = frame.loc[
        frame["duration_training_eligible"].fillna(False),
        list(DURATION_FEATURES),
    ].copy()
    y = frame.loc[
        frame["duration_training_eligible"].fillna(False),
        "duration_days",
    ].astype(float)
    pipeline, selection = _select_duration_pipeline(x, y)
    pipeline.fit(x, y)
    values = _input_features(payload, DURATION_FEATURES)
    return {
        "estimated_duration_days": max(
            0.0,
            float(pipeline.predict(values)[0]),
        ),
        "unit": "days",
        "case_history_count": report["case_count"],
        "training_scope": "specialization_matched_my_cases_historical_examples",
        "evaluation": {
            "selected_model": selection["selected_model"],
            "selection_metric": selection["selection_metric"],
            "selection_cv_mae_days": selection["selection_cv_mae_days"],
            "mae_days": report["mae_days"],
            "rmse_days": report["rmse_days"],
            "r2": report["r2"],
        },
        "notice": (
            "Exploratory estimate trained only on all historical examples matched "
            "to this profile's specialization. These are not verified cases "
            "handled by this lawyer or a guaranteed decision date."
        ),
    }


def predict_personal_category(
    frame: pd.DataFrame,
    payload: Mapping[str, Any],
) -> dict[str, Any]:
    report = _category_metrics(frame)
    if not report["supported"]:
        raise ValueError(report["reason"])
    labeled = frame.dropna(subset=[CATEGORY_TARGET]).copy()
    y = labeled[CATEGORY_TARGET].astype(str).str.strip()
    valid_labels = y.ne("") & y.ne("<NA>")
    labeled = labeled.loc[valid_labels]
    y = y.loc[valid_labels]
    x = labeled.loc[:, list(CATEGORY_FEATURES)].copy()
    pipeline, selection = _select_category_pipeline(x, y)
    pipeline.fit(x, y)
    values = _input_features(payload, CATEGORY_FEATURES)
    probabilities = pipeline.predict_proba(values)[0]
    prediction = str(pipeline.predict(values)[0])
    return {
        "predicted_subcategory": prediction,
        "confidence": float(max(probabilities)) if len(probabilities) else None,
        "example_count": report["case_count"],
        "prediction_ready": report["prediction_ready"],
        "selected_model": selection["selected_model"],
        "selection_metric": selection["selection_metric"],
        "selection_cv_accuracy": selection["selection_cv_accuracy"],
        "evaluation_warning": (
            None
            if report["prediction_ready"]
            else report["evaluation_note"]
        ),
        "training_scope": "specialization_matched_my_cases_historical_examples",
        "notice": (
            "This predicts a subcategory within the profile's specialization "
            "using shared historical examples, not cases verified as handled "
            "by this lawyer."
        ),
    }
