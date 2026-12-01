from __future__ import annotations

import csv
import hashlib
import json
import math
import os
import re
import sys
import time
from collections import Counter
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any, Sequence

os.environ.setdefault("MPLBACKEND", "Agg")

import joblib
import matplotlib
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import sklearn
from sklearn.base import clone
from sklearn.cluster import KMeans
from sklearn.compose import ColumnTransformer
from sklearn.dummy import DummyRegressor
from sklearn.ensemble import RandomForestClassifier
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (
    accuracy_score,
    classification_report,
    confusion_matrix,
    davies_bouldin_score,
    mean_absolute_error,
    mean_squared_error,
    precision_recall_fscore_support,
    r2_score,
    roc_auc_score,
    silhouette_score,
)
from sklearn.model_selection import (
    GridSearchCV,
    KFold,
    StratifiedKFold,
    TimeSeriesSplit,
    cross_validate,
    cross_val_score,
    train_test_split,
)
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

PROJECT_ROOT = Path(__file__).resolve().parents[1]
BACKEND_ROOT = PROJECT_ROOT / "backend"
sys.path.insert(0, str(BACKEND_ROOT))

from app.lawyer.ml.category_model import (  # noqa: E402
    CATEGORY_FEATURES,
    CATEGORY_TARGET,
    MINIMUM_CLASS_COUNT,
    _pipeline as lawyer_category_pipeline,
)
from app.lawyer.ml.duration_model import (  # noqa: E402
    DURATION_FEATURES,
    DURATION_TARGET,
    select_duration_pipeline as lawyer_select_duration_pipeline,
)
from app.lawyer.ml.personal_history import (  # noqa: E402
    CATEGORY_FEATURES as PERSONAL_CATEGORY_FEATURES,
    CATEGORY_TARGET as PERSONAL_CATEGORY_TARGET,
    DURATION_FEATURES as PERSONAL_DURATION_FEATURES,
    MINIMUM_CATEGORY_ROWS_PER_CLASS,
    MINIMUM_DURATION_CASES,
    _category_pipeline as personal_category_pipeline,
    _duration_pipeline as personal_duration_pipeline,
)
from app.lawyer.ml.preprocessing import (  # noqa: E402
    DEFAULT_CASE_DATASET,
    MODEL_DIR as LAWYER_MODEL_DIR,
    prepare_case_data,
)
from app.lawyer.profile_routes import (  # noqa: E402
    HISTORICAL_CASE_CATEGORY_BY_SPECIALIZATION,
    get_historical_case_examples_for_specialization,
)
from app.lawyer.analytics_routes import rank_lawyers as rank_lawyers_endpoint  # noqa: E402
from app.services.court_ml import (  # noqa: E402
    REGRESSION_MODELS,
    build_regression_pipeline,
    regression_candidate_estimators,
    run_court_analyses,
)
from app.user.legal_query_classifier import (  # noqa: E402
    MODEL_PATH as LEGAL_QUERY_MODEL_PATH,
    SUPPORTED_CATEGORIES,
    _match_legal_keyword,
)
from app.user.public_user_intent import (  # noqa: E402
    MODEL_PATH as INTENT_MODEL_PATH,
    SUPPORTED_INTENTS,
)
from app.user.lawyer_recommendation_routes import (  # noqa: E402
    CATEGORY_SPECIALIZATIONS,
    rank_lawyers as rank_public_lawyers,
)

RESULTS_ROOT = PROJECT_ROOT / "evaluation" / "results"
RANDOM_STATE = 42
TEST_SIZE = 0.2
CV_SPLITS = 3
CASE_DATASET = PROJECT_ROOT / "datasets" / "court" / "court_admin_historical_case_dataset.csv"
LEGAL_QUERY_DATASET = (
    PROJECT_ROOT
    / "datasets"
    / "processed"
    / "public_user"
    / "legal_query_classification_augmented.csv"
)
INTENT_DATASET = PROJECT_ROOT / "datasets" / "raw" / "public_user" / "intent_classification_seed.csv"
LAWYER_PROFILE_DATASET = PROJECT_ROOT / "datasets" / "sample_lawyers_100.csv"
COURT_DURATION_MODEL = PROJECT_ROOT / "datasets" / "court" / "models" / "random_forest_duration.joblib"
COURT_FILING_MODEL = PROJECT_ROOT / "datasets" / "court" / "models" / "filing_duration_random_forest.joblib"
COURT_JUSTICE_MODEL = PROJECT_ROOT / "datasets" / "court" / "models" / "justice_duration_random_forest.joblib"
JUSTICE_SOURCE_DATASET = PROJECT_ROOT / "datasets" / "court" / "cleaned" / "justice_2018_training_candidate.csv"

matplotlib.use("Agg")


def json_safe(value: Any) -> Any:
    if isinstance(value, dict):
        return {str(key): json_safe(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [json_safe(item) for item in value]
    if isinstance(value, (np.integer,)):
        return int(value)
    if isinstance(value, (np.floating,)):
        return float(value) if np.isfinite(value) else None
    if isinstance(value, (np.bool_,)):
        return bool(value)
    if isinstance(value, (pd.Timestamp, datetime, date)):
        return value.isoformat()
    if isinstance(value, Path):
        return str(value.resolve())
    if isinstance(value, np.ndarray):
        return json_safe(value.tolist())
    if isinstance(value, float) and not math.isfinite(value):
        return None
    return value


def _relative_path(path: Path) -> str:
    try:
        return path.resolve().relative_to(PROJECT_ROOT).as_posix()
    except ValueError:
        return str(path.resolve())


def _sha256(path: Path) -> str | None:
    if not path.is_file():
        return None
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for block in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def dataset_quality(path: Path, *, key_columns: Sequence[str] = ()) -> dict[str, Any]:
    if not path.is_file():
        return {
            "dataset": _relative_path(path),
            "status": "missing",
            "rows": None,
            "columns": [],
            "missing_cells": None,
            "missing_cell_rate": None,
            "duplicate_rows": None,
            "duplicate_key_rows": None,
            "invalid_dates": {},
            "sha256": None,
        }

    frame = pd.read_csv(path, low_memory=False)
    total_cells = int(frame.shape[0] * frame.shape[1])
    key_columns_present = [column for column in key_columns if column in frame]
    invalid_dates: dict[str, int] = {}
    for column in frame.columns:
        if "date" not in str(column).casefold():
            continue
        parsed = pd.to_datetime(frame[column], errors="coerce", format="mixed")
        invalid_dates[str(column)] = int(
            (frame[column].notna() & parsed.isna()).sum()
        )

    duplicate_key_rows = (
        int(frame.duplicated(key_columns_present, keep=False).sum())
        if key_columns_present
        else None
    )
    missing_cells = int(frame.isna().sum().sum())
    return {
        "dataset": _relative_path(path),
        "status": "available",
        "rows": int(len(frame)),
        "columns": [str(column) for column in frame.columns],
        "missing_cells": missing_cells,
        "missing_cell_rate": (missing_cells / total_cells if total_cells else 0.0),
        "duplicate_rows": int(frame.duplicated().sum()),
        "duplicate_key_columns": key_columns_present,
        "duplicate_key_rows": duplicate_key_rows,
        "invalid_dates": invalid_dates,
        "sha256": _sha256(path),
    }


def _classification_metrics(
    y_true: Sequence[Any],
    predictions: Sequence[Any],
    labels: Sequence[str],
    probabilities: np.ndarray | None = None,
) -> dict[str, Any]:
    precision, recall, f1, _ = precision_recall_fscore_support(
        y_true,
        predictions,
        labels=list(labels),
        zero_division=0,
    )
    metrics: dict[str, Any] = {
        "accuracy": float(accuracy_score(y_true, predictions)),
        "precision_macro": float(precision.mean()),
        "recall_macro": float(recall.mean()),
        "f1_macro": float(f1.mean()),
        "precision_weighted": float(
            precision_recall_fscore_support(
                y_true, predictions, labels=list(labels), average="weighted",
                zero_division=0,
            )[0]
        ),
        "recall_weighted": float(
            precision_recall_fscore_support(
                y_true, predictions, labels=list(labels), average="weighted",
                zero_division=0,
            )[1]
        ),
        "f1_weighted": float(
            precision_recall_fscore_support(
                y_true, predictions, labels=list(labels), average="weighted",
                zero_division=0,
            )[2]
        ),
        "per_class": classification_report(
            y_true,
            predictions,
            labels=list(labels),
            output_dict=True,
            zero_division=0,
        ),
        "confusion_matrix": confusion_matrix(
            y_true,
            predictions,
            labels=list(labels),
        ).tolist(),
    }
    if probabilities is not None and len(set(y_true)) > 1:
        try:
            metrics["roc_auc_ovr_macro"] = float(
                roc_auc_score(
                    y_true,
                    probabilities,
                    labels=list(labels),
                    multi_class="ovr",
                    average="macro",
                )
            )
        except ValueError as exc:
            metrics["roc_auc_ovr_macro_unavailable_reason"] = str(exc)
    return metrics


def _regression_metrics(
    actual: Sequence[float],
    predicted: Sequence[float],
) -> dict[str, float]:
    return {
        "mae": float(mean_absolute_error(actual, predicted)),
        "mse": float(mean_squared_error(actual, predicted)),
        "rmse": float(np.sqrt(mean_squared_error(actual, predicted))),
        "r2": float(r2_score(actual, predicted)),
    }


def _feature_importances(pipeline: Any) -> list[dict[str, Any]]:
    if not hasattr(pipeline, "named_steps"):
        return []
    estimator = next(
        (
            step
            for step in reversed(list(pipeline.named_steps.values()))
            if hasattr(step, "feature_importances_")
        ),
        None,
    )
    if estimator is None:
        return []
    names: Sequence[str]
    try:
        preprocessor = pipeline.named_steps.get("preprocessor")
        if preprocessor is None:
            names = [f"feature_{index}" for index in range(len(estimator.feature_importances_))]
        else:
            names = list(preprocessor.get_feature_names_out())
    except (AttributeError, ValueError):
        names = [f"feature_{index}" for index in range(len(estimator.feature_importances_))]
    importance_items = [
        {"feature": str(name), "importance": float(value)}
        for name, value in zip(names, estimator.feature_importances_)
    ]
    return sorted(importance_items, key=lambda item: item["importance"], reverse=True)


def _model_size(path: Path | None) -> int | None:
    return path.stat().st_size if path is not None and path.is_file() else None


def _save_candidate_model(
    artifact_dir: Path,
    name: str,
    pipeline: Any,
    *,
    training_rows: int,
) -> dict[str, Any]:
    safe_name = re.sub(r"[^A-Za-z0-9_]+", "_", name).strip("_")
    if not safe_name:
        raise ValueError("Candidate artifact name must contain a letter or digit.")
    if safe_name[0].isdigit():
        safe_name = f"model_{safe_name}"
    if safe_name != name:
        name_digest = hashlib.sha256(name.encode("utf-8")).hexdigest()[:8]
        safe_name = f"{safe_name}_{name_digest}"
    model_dir = artifact_dir / "models"
    model_dir.mkdir(parents=True, exist_ok=True)
    path = model_dir / f"{safe_name}.joblib"
    joblib.dump(
        {
            "pipeline": pipeline,
            "metadata": {
                "artifact_kind": "experimental_training_partition_candidate",
                "training_rows": training_rows,
                "random_state": RANDOM_STATE,
                "production_ready": False,
            },
        },
        path,
    )
    return {
        "candidate_artifact_path": _relative_path(path),
        "candidate_artifact_sha256": _sha256(path),
        "candidate_artifact_size_bytes": _model_size(path),
        "candidate_artifact_scope": "training_partition_only_not_production_ready",
    }


def _load_pipeline_artifact(path: Path, *, wrapped: bool = False) -> Any | None:
    if not path.is_file():
        return None
    artifact = joblib.load(path)
    if wrapped:
        if not isinstance(artifact, dict) or "pipeline" not in artifact:
            raise ValueError(f"Unexpected model artifact format: {path}")
        return artifact["pipeline"]
    return artifact


def _append_cv_scores(
    output: list[dict[str, Any]],
    model_name: str,
    scores: dict[str, np.ndarray],
    fold_metadata: Sequence[dict[str, Any]],
) -> dict[str, Any]:
    summary = {}
    for metric, values in scores.items():
        clean_metric = metric.removeprefix("test_")
        numeric_values = [float(value) for value in values]
        summary[f"cv_{clean_metric}_mean"] = float(np.mean(numeric_values))
        summary[f"cv_{clean_metric}_std"] = float(np.std(numeric_values, ddof=1))
        summary["cv_source_rows"] = fold_metadata[0]["cv_source_rows"]
        summary["cv_holdout_rows_excluded"] = True
        summary["cv_scope"] = "training_partition_only"
        summary["cv_split_strategy"] = fold_metadata[0]["cv_split_strategy"]
        for fold, value in enumerate(numeric_values, start=1):
            output.append({
                "model": model_name,
                "fold": fold,
                "metric": clean_metric,
                "value": value,
                **fold_metadata[fold - 1],
            })
    return summary


def _classification_result(
    *,
    name: str,
    layer: str,
    purpose: str,
    y_train: Sequence[Any],
    y_test: Sequence[Any],
    predictions: Sequence[Any],
    labels: Sequence[str],
    probabilities: np.ndarray | None,
    training_seconds: float,
    prediction_seconds: float,
    model_path: Path | None,
    artifact_path: Path | None,
    features: Sequence[str],
    protocol: str,
    provenance: str,
    leakage: dict[str, Any],
    limitations: Sequence[str],
) -> dict[str, Any]:
    metrics = _classification_metrics(y_test, predictions, labels, probabilities)
    baseline = float(Counter(y_train).most_common(1)[0][1] / len(y_train))
    metrics["majority_baseline_accuracy"] = baseline
    metrics["beats_majority_baseline"] = metrics["accuracy"] > baseline
    return {
        "name": name,
        "layer": layer,
        "task": "classification",
        "purpose": purpose,
        "status": "evaluated",
        "source_rows": len(y_train) + len(y_test),
        "training_rows": len(y_train),
        "test_rows": len(y_test),
        "features": list(features),
        "target_unit": None,
        "training_time_seconds": training_seconds,
        "prediction_time_ms_total": prediction_seconds * 1000,
        "prediction_time_ms_per_row": (
            prediction_seconds * 1000 / len(y_test) if len(y_test) else None
        ),
        "model_size_bytes": _model_size(artifact_path or model_path),
        "artifact_path": _relative_path(artifact_path) if artifact_path else None,
        "model_sha256": _sha256(artifact_path) if artifact_path else None,
        "evaluation_protocol": protocol,
        "data_provenance": provenance,
        "leakage_check": leakage,
        "metrics": metrics,
        "limitations": list(limitations),
    }


def _regression_result(
    *,
    name: str,
    layer: str,
    purpose: str,
    y_train: Sequence[float],
    y_test: Sequence[float],
    predictions: Sequence[float],
    training_seconds: float,
    prediction_seconds: float,
    model_path: Path | None,
    artifact_path: Path | None,
    features: Sequence[str],
    unit: str,
    protocol: str,
    provenance: str,
    leakage: dict[str, Any],
    limitations: Sequence[str],
) -> dict[str, Any]:
    metrics = _regression_metrics(y_test, predictions)
    baseline = DummyRegressor(strategy="median")
    baseline.fit(np.zeros((len(y_train), 1)), y_train)
    baseline_predictions = baseline.predict(np.zeros((len(y_test), 1)))
    metrics["median_baseline"] = _regression_metrics(y_test, baseline_predictions)
    return {
        "name": name,
        "layer": layer,
        "task": "regression",
        "purpose": purpose,
        "status": "evaluated",
        "source_rows": len(y_train) + len(y_test),
        "training_rows": len(y_train),
        "test_rows": len(y_test),
        "features": list(features),
        "target_unit": unit,
        "training_time_seconds": training_seconds,
        "prediction_time_ms_total": prediction_seconds * 1000,
        "prediction_time_ms_per_row": (
            prediction_seconds * 1000 / len(y_test) if len(y_test) else None
        ),
        "model_size_bytes": _model_size(artifact_path or model_path),
        "artifact_path": _relative_path(artifact_path) if artifact_path else None,
        "model_sha256": _sha256(artifact_path) if artifact_path else None,
        "evaluation_protocol": protocol,
        "data_provenance": provenance,
        "leakage_check": leakage,
        "metrics": metrics,
        "limitations": list(limitations),
    }


def _cross_validate_classifier(
    pipeline: Pipeline,
    features: Any,
    labels: Sequence[Any],
    output: list[dict[str, Any]],
    model_name: str,
) -> dict[str, Any]:
    class_counts = Counter(labels)
    folds = min(CV_SPLITS, min(class_counts.values()))
    if folds < 2:
        return {}
    splitter = StratifiedKFold(
        n_splits=folds,
        shuffle=True,
        random_state=RANDOM_STATE,
    )
    splits = list(splitter.split(features, labels))
    scores = cross_validate(
        clone(pipeline),
        features,
        labels,
        cv=splits,
        scoring={"accuracy": "accuracy", "f1_macro": "f1_macro"},
        n_jobs=1,
        return_train_score=False,
    )
    return _append_cv_scores(
        output,
        model_name,
        {
            "test_accuracy": scores["test_accuracy"],
            "test_f1_macro": scores["test_f1_macro"],
        },
        [
            {
                "cv_source_rows": len(labels),
                "cv_train_rows": len(train_indices),
                "cv_validation_rows": len(validation_indices),
                "cv_holdout_rows_excluded": True,
                "cv_split_strategy": type(splitter).__name__,
            }
            for train_indices, validation_indices in splits
        ],
    )


def _cross_validate_regressor(
    pipeline: Pipeline,
    features: Any,
    target: Sequence[float],
    output: list[dict[str, Any]],
    model_name: str,
    *,
    cv_splitter: Any = None,
) -> dict[str, Any]:
    folds = min(CV_SPLITS, len(target))
    if folds < 2:
        return {}
    splitter = cv_splitter or KFold(
        n_splits=folds, shuffle=True, random_state=RANDOM_STATE
    )
    splits = list(splitter.split(features))
    scores = cross_validate(
        clone(pipeline),
        features,
        target,
        cv=splits,
        scoring={"mae": "neg_mean_absolute_error", "r2": "r2"},
        n_jobs=1,
        return_train_score=False,
    )
    scores["test_mae"] = -scores.pop("test_mae")
    return _append_cv_scores(
        output,
        model_name,
        scores,
        [
            {
                "cv_source_rows": len(target),
                "cv_train_rows": len(train_indices),
                "cv_validation_rows": len(validation_indices),
                "cv_holdout_rows_excluded": True,
                "cv_split_strategy": type(splitter).__name__,
            }
            for train_indices, validation_indices in splits
        ],
    )


def _store_confusion_matrix(
    output: list[dict[str, Any]],
    model_name: str,
    labels: Sequence[str],
    matrix: Sequence[Sequence[int]],
) -> None:
    for actual_index, actual_label in enumerate(labels):
        for predicted_index, predicted_label in enumerate(labels):
            output.append({
                "model": model_name,
                "actual_label": actual_label,
                "predicted_label": predicted_label,
                "count": int(matrix[actual_index][predicted_index]),
            })


def _evaluate_public_legal_query(
    results: list[dict[str, Any]],
    confusion_rows: list[dict[str, Any]],
    cv_rows: list[dict[str, Any]],
    feature_rows: list[dict[str, Any]],
    artifact_dir: Path,
) -> list[dict[str, Any]]:
    frame = pd.read_csv(LEGAL_QUERY_DATASET)
    valid = frame["question"].notna() & frame["category"].notna()
    frame = frame.loc[valid].copy()
    questions = frame["question"].astype(str).str.strip().tolist()
    labels_raw = frame["category"].astype(str).str.strip().tolist()
    supported = sorted(set(labels_raw))
    x_train, x_test, y_train, y_test = train_test_split(
        questions,
        labels_raw,
        test_size=0.25,
        random_state=RANDOM_STATE,
        stratify=labels_raw,
    )
    pipeline = Pipeline([
        ("tfidf", TfidfVectorizer(
            lowercase=True,
            strip_accents="unicode",
            ngram_range=(1, 2),
            sublinear_tf=True,
        )),
        ("classifier", LogisticRegression(
            max_iter=1000,
            class_weight="balanced",
            random_state=RANDOM_STATE,
        )),
    ])
    inner_splits = list(
        StratifiedKFold(
            n_splits=3,
            shuffle=True,
            random_state=RANDOM_STATE,
        ).split(x_train, y_train)
    )
    search = GridSearchCV(
        pipeline,
        param_grid={"classifier__C": [0.5, 1, 2, 4, 8, 16]},
        scoring="f1_macro",
        cv=inner_splits,
        n_jobs=1,
        refit=True,
    )
    train_started = time.perf_counter()
    search.fit(x_train, y_train)
    training_seconds = time.perf_counter() - train_started
    fitted = search.best_estimator_
    prediction_started = time.perf_counter()
    prediction = fitted.predict(x_test)
    probabilities = fitted.predict_proba(x_test)
    probability_labels = list(fitted.named_steps["classifier"].classes_)
    probabilities = probabilities[
        :, [probability_labels.index(label) for label in supported]
    ]
    prediction_seconds = time.perf_counter() - prediction_started
    heldout_result = _classification_result(
        name="Public User: TF-IDF + Logistic Regression",
        layer="Public User",
        purpose="English legal-query category classification",
        y_train=y_train,
        y_test=y_test,
        predictions=prediction,
        labels=supported,
        probabilities=probabilities,
        training_seconds=training_seconds,
        prediction_seconds=prediction_seconds,
        model_path=None,
        artifact_path=LEGAL_QUERY_MODEL_PATH,
        features=["question (word and bigram TF-IDF)"],
        protocol=(
            "Stratified 75/25 holdout; C selected with 3-fold stratified CV "
            "inside the training split; vectorizer fit on training data only."
        ),
        provenance=(
            f"{len(frame)} deduplicated synthetic development examples; "
            "not real-world observations."
        ),
        leakage={
            "test_rows_used_for_fit": False,
            "vectorizer_fit_on_training_only": True,
            "hyperparameter_selection_used_test_rows": False,
            "warning": (
                "Handwritten keyword rules were authored after inspecting this "
                "small seed dataset; integrated rule-plus-model scores are exploratory."
            ),
        },
        limitations=[
            "The augmented dataset is synthetic and may reflect generated wording patterns rather than real user questions.",
            "The candidate is fitted on the training partition only; the deployed artifact is not used for this holdout score.",
            "A language translation stage and curated Indic-language rules are not evaluated by this English-only labeled set.",
        ],
    )
    heldout_result["metrics"]["best_parameters"] = search.best_params_
    heldout_result["metrics"]["inner_cv_macro_f1_mean"] = float(search.best_score_)
    best_candidate_index = int(search.best_index_)
    selected_fold_scores = [
        float(search.cv_results_[f"split{index}_test_score"][best_candidate_index])
        for index in range(3)
    ]
    heldout_result["metrics"]["inner_cv_macro_f1_std"] = float(
        np.std(selected_fold_scores, ddof=1)
    )
    heldout_result["metrics"]["inner_cv_source_rows"] = len(x_train)
    heldout_result["metrics"]["inner_cv_holdout_rows_excluded"] = True
    heldout_result["metrics"]["inner_cv_split_strategy"] = "StratifiedKFold"
    heldout_result.update(
        _save_candidate_model(
            artifact_dir,
            "public_legal_query_classifier",
            fitted,
            training_rows=len(y_train),
        )
    )
    heldout_result["tfidf"] = {
        "vocabulary_size": len(fitted.named_steps["tfidf"].vocabulary_),
        "feature_dimensions": int(
            fitted.named_steps["tfidf"].transform(x_test).shape[1]
        ),
        "test_matrix_sparsity": float(
            1.0
            - fitted.named_steps["tfidf"].transform(x_test).nnz
            / max(
                1,
                fitted.named_steps["tfidf"].transform(x_test).shape[0]
                * fitted.named_steps["tfidf"].transform(x_test).shape[1],
            )
        ),
        "training_processing_time_seconds": training_seconds,
    }
    results.append(heldout_result)
    _store_confusion_matrix(
        confusion_rows,
        heldout_result["name"],
        supported,
        heldout_result["metrics"]["confusion_matrix"],
    )

    for fold, (score, (train_indices, validation_indices)) in enumerate(
        zip(selected_fold_scores, inner_splits), start=1
    ):
        cv_rows.append({
            "model": heldout_result["name"],
            "fold": fold,
            "metric": "macro_f1",
            "value": score,
            "cv_source_rows": len(x_train),
            "cv_train_rows": len(train_indices),
            "cv_validation_rows": len(validation_indices),
            "cv_holdout_rows_excluded": True,
            "cv_split_strategy": "StratifiedKFold",
        })

    rule_started = time.perf_counter()
    hybrid_predictions = []
    rule_hits = 0
    fallback_questions = []
    for question in x_test:
        matched = _match_legal_keyword(question)
        if matched:
            rule_hits += 1
            hybrid_predictions.append(matched[0])
        else:
            fallback_questions.append(question)
            hybrid_predictions.append(None)
    if fallback_questions:
        fallback_predictions = iter(fitted.predict(fallback_questions))
        hybrid_predictions = [
            next(fallback_predictions) if item is None else item
            for item in hybrid_predictions
        ]
    hybrid_seconds = time.perf_counter() - rule_started
    hybrid = _classification_result(
        name="Public User: keyword rules + TF-IDF + Logistic Regression",
        layer="Public User",
        purpose="English rule-first legal-query classification path",
        y_train=y_train,
        y_test=y_test,
        predictions=hybrid_predictions,
        labels=supported,
        probabilities=None,
        training_seconds=training_seconds,
        prediction_seconds=hybrid_seconds,
        model_path=None,
        artifact_path=LEGAL_QUERY_MODEL_PATH,
        features=["curated keyword rules", "question (word and bigram TF-IDF)"],
        protocol="Same stratified holdout as base classifier; rule priority applied before training-fold-only Logistic Regression.",
        provenance=(
            f"{len(frame)} deduplicated synthetic development examples; "
            "handwritten rules were tuned after reviewing starter examples."
        ),
        leakage={
            "test_rows_used_for_fit": False,
            "vectorizer_fit_on_training_only": True,
            "keyword_rule_design_independent_of_test": False,
            "keyword_rule_hits": rule_hits,
            "keyword_rule_hit_rate": rule_hits / len(x_test),
            "warning": "Rule overlap with the synthetic test examples creates design leakage; do not treat this as independent performance.",
        },
        limitations=[
            "Combined rule and model performance is contaminated by keyword rules designed after inspecting these examples.",
            "Do not interpret the held-out score as production accuracy.",
        ],
    )
    results.append(hybrid)
    _store_confusion_matrix(
        confusion_rows,
        hybrid["name"],
        supported,
        hybrid["metrics"]["confusion_matrix"],
    )
    for fold, (score, (train_indices, validation_indices)) in enumerate(
        zip(selected_fold_scores, inner_splits), start=1
    ):
        cv_rows.append({
            "model": hybrid["name"],
            "fold": fold,
            "metric": "logistic_inner_cv_macro_f1 (rules not cross-validated)",
            "value": score,
            "cv_source_rows": len(x_train),
            "cv_train_rows": len(train_indices),
            "cv_validation_rows": len(validation_indices),
            "cv_holdout_rows_excluded": True,
            "cv_split_strategy": "StratifiedKFold",
        })
    vectorizer = fitted.named_steps["tfidf"]
    for feature, coefficient in zip(
        vectorizer.get_feature_names_out(),
        np.mean(np.abs(fitted.named_steps["classifier"].coef_), axis=0),
    ):
        feature_rows.append({
            "model": heldout_result["name"],
            "feature": str(feature),
            "importance": float(coefficient),
            "method": "mean_absolute_logistic_coefficient",
        })
    return results


def _evaluate_public_intent(
    results: list[dict[str, Any]],
    confusion_rows: list[dict[str, Any]],
    cv_rows: list[dict[str, Any]],
    feature_rows: list[dict[str, Any]],
    artifact_dir: Path,
) -> None:
    labels = list(SUPPORTED_INTENTS)
    frame = pd.read_csv(INTENT_DATASET)
    frame = frame.dropna(subset=["utterance", "intent", "source"]).copy()
    source_counts = frame["source"].astype(str).value_counts().to_dict()
    utterances = frame["utterance"].astype(str).str.strip().tolist()
    labels_raw = frame["intent"].astype(str).str.strip().tolist()
    x_train, x_test, y_train, y_test = train_test_split(
        utterances,
        labels_raw,
        test_size=0.25,
        random_state=RANDOM_STATE,
        stratify=labels_raw,
    )
    pipeline = Pipeline([
        ("tfidf", TfidfVectorizer(
            lowercase=True,
            strip_accents="unicode",
            ngram_range=(1, 2),
            sublinear_tf=True,
        )),
        ("classifier", LogisticRegression(
            max_iter=1000,
            class_weight="balanced",
            random_state=RANDOM_STATE,
        )),
    ])
    started = time.perf_counter()
    pipeline.fit(x_train, y_train)
    training_seconds = time.perf_counter() - started
    started = time.perf_counter()
    predictions = pipeline.predict(x_test)
    probabilities = pipeline.predict_proba(x_test)
    probability_labels = list(pipeline.named_steps["classifier"].classes_)
    probabilities = probabilities[
        :, [probability_labels.index(label) for label in labels]
    ]
    prediction_seconds = time.perf_counter() - started
    result = _classification_result(
        name="Public User: intent TF-IDF + Logistic Regression",
        layer="Public User",
        purpose="Intent classification for navigation and assistance routing",
        y_train=y_train,
        y_test=y_test,
        predictions=predictions,
        labels=labels,
        probabilities=probabilities,
        training_seconds=training_seconds,
        prediction_seconds=prediction_seconds,
        model_path=None,
        artifact_path=INTENT_MODEL_PATH,
        features=["utterance (word and bigram TF-IDF)"],
        protocol=(
            "Stratified 75/25 holdout, random_state=42; TF-IDF fit on training "
            "rows only; 3-fold CV uses only the training partition."
        ),
        provenance=(
            f"{len(frame)} manually authored synthetic seed utterances; "
            f"source counts: {source_counts}; no real user requests."
        ),
        leakage={
            "test_rows_used_for_fit": False,
            "vectorizer_fit_on_training_only": True,
            "label_source": "manual-seed",
        },
        limitations=[
            "Balanced class counts in short synthetic examples do not represent real traffic.",
            "Indic-language translation and intent confidence calibration are not evaluated.",
        ],
    )
    result["tfidf"] = {
        "vocabulary_size": len(pipeline.named_steps["tfidf"].vocabulary_),
        "feature_dimensions": int(pipeline.named_steps["tfidf"].transform(x_test).shape[1]),
        "test_matrix_sparsity": float(
            1.0
            - pipeline.named_steps["tfidf"].transform(x_test).nnz
            / max(
                1,
                pipeline.named_steps["tfidf"].transform(x_test).shape[0]
                * pipeline.named_steps["tfidf"].transform(x_test).shape[1],
            )
        ),
    }
    result.update(
        _save_candidate_model(
            artifact_dir,
            "public_user_intent_classifier",
            pipeline,
            training_rows=len(y_train),
        )
    )
    results.append(result)
    _store_confusion_matrix(
        confusion_rows, result["name"], labels, result["metrics"]["confusion_matrix"]
    )
    cv_summary = _cross_validate_classifier(
        pipeline, x_train, y_train, cv_rows, result["name"]
    )
    result["metrics"].update(cv_summary)
    for feature, coefficient in zip(
        pipeline.named_steps["tfidf"].get_feature_names_out(),
        np.mean(np.abs(pipeline.named_steps["classifier"].coef_), axis=0),
    ):
        feature_rows.append({
            "model": result["name"],
            "feature": str(feature),
            "importance": float(coefficient),
            "method": "mean_absolute_logistic_coefficient",
        })


def _evaluate_lawyer_aggregate(
    results: list[dict[str, Any]],
    confusion_rows: list[dict[str, Any]],
    cv_rows: list[dict[str, Any]],
    feature_rows: list[dict[str, Any]],
    artifact_dir: Path,
) -> None:
    cases, preprocessing = prepare_case_data(
        [DEFAULT_CASE_DATASET],
        as_of_date=date.today(),
    )
    provenance = (
        "Historical case CSV provenance is not independently verified; lawyer_id "
        "is null for all rows, so results are aggregate dataset-only, not per-lawyer."
    )
    eligible = cases.loc[
        cases["duration_training_eligible"].fillna(False)
    ].dropna(subset=[DURATION_TARGET]).copy()
    if len(eligible) >= 10 and eligible[DURATION_TARGET].nunique() > 1:
        x = eligible.loc[:, list(DURATION_FEATURES)].copy()
        y = eligible[DURATION_TARGET].astype(float)
        x_train, x_test, y_train, y_test = train_test_split(
            x, y, test_size=TEST_SIZE, random_state=RANDOM_STATE
        )
        pipeline, selection = lawyer_select_duration_pipeline(x_train, y_train)
        started = time.perf_counter()
        pipeline.fit(x_train, y_train)
        training_seconds = time.perf_counter() - started
        saved_path = LAWYER_MODEL_DIR / "case_duration_random_forest.joblib"
        artifact = _load_pipeline_artifact(saved_path, wrapped=True)
        refit_predictions = pipeline.predict(x_test)
        artifact_matches_refit = False
        if artifact is not None:
            artifact_predictions = artifact.predict(x_test)
            artifact_matches_refit = bool(
                np.allclose(artifact_predictions, refit_predictions, rtol=0, atol=1e-10)
            )
        selected = artifact if artifact_matches_refit else pipeline
        started = time.perf_counter()
        predictions = selected.predict(x_test)
        prediction_seconds = time.perf_counter() - started
        result = _regression_result(
            name="Lawyer: aggregate case-duration selected regressor",
            layer="Lawyer",
            purpose="Historical filing-to-disposal duration regression",
            y_train=y_train,
            y_test=y_test,
            predictions=predictions,
            training_seconds=training_seconds,
            prediction_seconds=prediction_seconds,
            model_path=None,
            artifact_path=saved_path,
            features=DURATION_FEATURES,
            unit="days",
            protocol=(
                "80/20 fixed-seed holdout; estimator selected by 3-fold MAE "
                "cross-validation on training rows only."
            ),
            provenance=provenance,
            leakage={
                "test_rows_used_for_fit": False,
                "excluded_target_or_post_outcome_features": [
                    "decision_date", "disposal_date", "duration_days",
                    "case_status", "resolution_type", "hearings",
                ],
                "saved_artifact_matches_reproducible_train_split": artifact_matches_refit,
            },
            limitations=[
                "Unverified synthetic/sample source provenance.",
                "No lawyer-case links exist; do not interpret as lawyer-specific performance.",
            ],
        )
        result["metrics"].update(selection)
        cv_summary = _cross_validate_regressor(
            pipeline, x_train, y_train, cv_rows, result["name"]
        )
        result["metrics"].update(cv_summary)
        result.update(
            _save_candidate_model(
                artifact_dir,
                "lawyer_aggregate_case_duration",
                pipeline,
                training_rows=len(y_train),
            )
        )
        result["metrics"]["saved_artifact_match"] = artifact_matches_refit
        result["metrics"]["eligible_duration_rows"] = int(len(eligible))
        result["metrics"]["preprocessing_rows"] = preprocessing["rows_after_deduplication"]
        results.append(result)
        feature_rows.extend(
            {"model": result["name"], **entry, "method": "tree_impurity"}
            for entry in _feature_importances(selected)
        )
    else:
        results.append({
            "name": "Lawyer: aggregate case-duration selected regressor",
            "layer": "Lawyer",
            "task": "regression",
            "purpose": "Historical filing-to-disposal duration regression",
            "status": "not_evaluable",
            "reason": f"Only {len(eligible)} eligible resolved cases; at least 10 and two target values are required.",
            "data_provenance": provenance,
        })

    labeled = cases.dropna(subset=[CATEGORY_TARGET]).copy()
    labels_all = labeled[CATEGORY_TARGET].astype(str).str.strip()
    valid = labels_all.ne("") & labels_all.ne("<NA>")
    labeled = labeled.loc[valid].copy()
    labels_all = labels_all.loc[valid]
    counts = labels_all.value_counts()
    if len(counts) >= 2 and int(counts.min()) >= MINIMUM_CLASS_COUNT:
        x = labeled.loc[:, list(CATEGORY_FEATURES)].copy()
        x_train, x_test, y_train, y_test = train_test_split(
            x,
            labels_all,
            test_size=TEST_SIZE,
            random_state=RANDOM_STATE,
            stratify=labels_all,
        )
        pipeline = lawyer_category_pipeline()
        started = time.perf_counter()
        pipeline.fit(x_train, y_train)
        training_seconds = time.perf_counter() - started
        saved_path = LAWYER_MODEL_DIR / "case_category_random_forest.joblib"
        artifact = _load_pipeline_artifact(saved_path, wrapped=True)
        refit_predictions = pipeline.predict(x_test)
        artifact_matches_refit = False
        if artifact is not None:
            artifact_matches_refit = bool(
                np.array_equal(artifact.predict(x_test), refit_predictions)
            )
        selected = artifact if artifact_matches_refit else pipeline
        started = time.perf_counter()
        predictions = selected.predict(x_test)
        probabilities = selected.predict_proba(x_test)
        prediction_seconds = time.perf_counter() - started
        ordered_labels = sorted(labels_all.unique())
        result = _classification_result(
            name="Lawyer: aggregate case-category Random Forest",
            layer="Lawyer",
            purpose="Case category prediction from pre-outcome case metadata",
            y_train=y_train,
            y_test=y_test,
            predictions=predictions,
            labels=ordered_labels,
            probabilities=probabilities,
            training_seconds=training_seconds,
            prediction_seconds=prediction_seconds,
            model_path=None,
            artifact_path=saved_path,
            features=CATEGORY_FEATURES,
            protocol="Stratified 80/20 fixed-seed holdout; preprocessing fitted within training fold; 3-fold stratified CV.",
            provenance=provenance,
            leakage={
                "test_rows_used_for_fit": False,
                "excluded_target_and_post_outcome_features": [
                    "case_category", "case_sub_category", "case_stage",
                    "case_status", "resolution_type", "decision_date",
                    "disposal_date", "duration_days",
                ],
                "saved_artifact_matches_reproducible_train_split": artifact_matches_refit,
            },
            limitations=[
                "Unverified source provenance and unlinked lawyer IDs.",
                "Prediction utility is poor if held-out performance does not beat majority baseline.",
            ],
        )
        cv_summary = _cross_validate_classifier(
            lawyer_category_pipeline(), x_train, y_train, cv_rows, result["name"]
        )
        result["metrics"].update(cv_summary)
        result.update(
            _save_candidate_model(
                artifact_dir,
                "lawyer_aggregate_case_category",
                pipeline,
                training_rows=len(y_train),
            )
        )
        result["metrics"]["saved_artifact_match"] = artifact_matches_refit
        results.append(result)
        _store_confusion_matrix(
            confusion_rows,
            result["name"],
            ordered_labels,
            result["metrics"]["confusion_matrix"],
        )
        feature_rows.extend(
            {"model": result["name"], **entry, "method": "random_forest_impurity"}
            for entry in _feature_importances(selected)
        )
    else:
        results.append({
            "name": "Lawyer: aggregate case-category Random Forest",
            "layer": "Lawyer",
            "task": "classification",
            "purpose": "Case category prediction",
            "status": "not_evaluable",
            "reason": "The dataset requires at least two categories with five rows each.",
            "data_provenance": provenance,
        })


def _personal_history_frame(category: str) -> pd.DataFrame:
    rows = get_historical_case_examples_for_specialization(category)["cases"]
    frame = pd.DataFrame([
        {
            "case_id": str(row["case_number"]),
            "case_type": str(row.get("case_type") or "").strip() or pd.NA,
            "case_sub_category": str(row.get("case_sub_category") or "").strip() or pd.NA,
            "court_type": str(row.get("court_type") or "").strip() or pd.NA,
            "filing_date": row.get("filing_date"),
            "case_status": str(row.get("status") or "").strip().casefold(),
            "decision_date": row.get("disposal_date"),
        }
        for row in rows
    ])
    if frame.empty:
        return frame
    frame["filing_date"] = pd.to_datetime(frame["filing_date"], errors="coerce", format="mixed")
    frame["decision_date"] = pd.to_datetime(frame["decision_date"], errors="coerce", format="mixed")
    frame["filing_year"] = frame["filing_date"].dt.year.astype("Int64")
    frame["filing_month"] = frame["filing_date"].dt.month.astype("Int64")
    frame["duration_days"] = (frame["decision_date"] - frame["filing_date"]).dt.days
    resolved = frame["case_status"].isin({
        "closed", "complete", "completed", "decided", "disposed", "settled", "withdrawn"
    })
    frame["duration_training_eligible"] = (
        resolved
        & frame["filing_date"].notna()
        & frame["decision_date"].notna()
        & frame["duration_days"].ge(0).fillna(False)
        & frame["decision_date"].le(pd.Timestamp(date.today())).fillna(False)
    )
    return frame


def _evaluate_personal_history(
    results: list[dict[str, Any]],
    confusion_rows: list[dict[str, Any]],
    cv_rows: list[dict[str, Any]],
    feature_rows: list[dict[str, Any]],
    artifact_dir: Path,
) -> None:
    for specialization, category in HISTORICAL_CASE_CATEGORY_BY_SPECIALIZATION.items():
        frame = _personal_history_frame(specialization)
        provenance = (
            f"{len(frame)} shared historical examples of category {category}; "
            "not lawyer-owned cases, because the source lawyer_id is null."
        )
        eligible = frame.loc[
            frame["duration_training_eligible"].fillna(False)
        ].dropna(subset=["duration_days"])
        if (
            len(eligible) >= MINIMUM_DURATION_CASES
            and eligible["duration_days"].nunique() > 1
        ):
            x = eligible.loc[:, list(PERSONAL_DURATION_FEATURES)].copy()
            y = eligible["duration_days"].astype(float)
            x_train, x_test, y_train, y_test = train_test_split(
                x, y, test_size=TEST_SIZE, random_state=RANDOM_STATE
            )
            pipeline = personal_duration_pipeline()
            started = time.perf_counter()
            pipeline.fit(x_train, y_train)
            training_seconds = time.perf_counter() - started
            started = time.perf_counter()
            predictions = pipeline.predict(x_test)
            prediction_seconds = time.perf_counter() - started
            result = _regression_result(
                name=f"Lawyer personal history ({specialization}): duration Random Forest",
                layer="Lawyer",
                purpose="Per-specialization historical case duration estimate",
                y_train=y_train,
                y_test=y_test,
                predictions=predictions,
                training_seconds=training_seconds,
                prediction_seconds=prediction_seconds,
                model_path=None,
                artifact_path=None,
                features=PERSONAL_DURATION_FEATURES,
                unit="days",
                protocol=(
                    "80/20 fixed-seed holdout within one shared specialization-matched "
                    "sample; 3-fold CV uses training rows only."
                ),
                provenance=provenance,
                leakage={
                    "test_rows_used_for_fit": False,
                    "excluded_outcome_fields": ["decision_date", "disposal_date", "duration_days", "case_status"],
                    "lawyer_case_attribution": False,
                },
                limitations=[
                    "This is a shared specialization sample, not the lawyer's actual caseload.",
                    "Small sample; no per-lawyer or out-of-time validation.",
                ],
            )
            result["metrics"].update(
                _cross_validate_regressor(
                    personal_duration_pipeline(),
                    x_train,
                    y_train,
                    cv_rows,
                    result["name"],
                )
            )
            result.update(
                _save_candidate_model(
                    artifact_dir,
                    f"lawyer_personal_{specialization.replace(' ', '_').casefold()}_duration",
                    pipeline,
                    training_rows=len(y_train),
                )
            )
            results.append(result)
        else:
            results.append({
                "name": f"Lawyer personal history ({specialization}): duration Random Forest",
                "layer": "Lawyer",
                "task": "regression",
                "purpose": "Per-specialization historical case duration estimate",
                "status": "not_evaluable",
                "reason": f"Only {len(eligible)} usable duration labels; minimum required is {MINIMUM_DURATION_CASES}.",
                "data_provenance": provenance,
            })

        labeled = frame.dropna(subset=[PERSONAL_CATEGORY_TARGET]).copy()
        target = labeled[PERSONAL_CATEGORY_TARGET].astype(str).str.strip()
        valid = target.ne("") & target.ne("<NA>")
        labeled = labeled.loc[valid].copy()
        target = target.loc[valid]
        class_counts = target.value_counts()
        if len(class_counts) < 2 or int(class_counts.min()) < MINIMUM_CATEGORY_ROWS_PER_CLASS:
            results.append({
                "name": f"Lawyer personal history ({specialization}): subcategory Random Forest",
                "layer": "Lawyer",
                "task": "classification",
                "purpose": "Subcategory prediction within one specialization sample",
                "status": "not_evaluable",
                "reason": (
                    "At least two subcategory labels with five rows each are required; "
                    f"observed class counts: {class_counts.to_dict()}."
                ),
                "data_provenance": provenance,
            })
            continue
        x = labeled.loc[:, list(PERSONAL_CATEGORY_FEATURES)].copy()
        x_train, x_test, y_train, y_test = train_test_split(
            x,
            target,
            test_size=TEST_SIZE,
            random_state=RANDOM_STATE,
            stratify=target,
        )
        pipeline = personal_category_pipeline()
        started = time.perf_counter()
        pipeline.fit(x_train, y_train)
        training_seconds = time.perf_counter() - started
        started = time.perf_counter()
        predictions = pipeline.predict(x_test)
        probabilities = pipeline.predict_proba(x_test)
        prediction_seconds = time.perf_counter() - started
        labels = sorted(target.unique())
        result = _classification_result(
            name=f"Lawyer personal history ({specialization}): subcategory Random Forest",
            layer="Lawyer",
            purpose="Subcategory prediction within one specialization sample",
            y_train=y_train,
            y_test=y_test,
            predictions=predictions,
            labels=labels,
            probabilities=probabilities,
            training_seconds=training_seconds,
            prediction_seconds=prediction_seconds,
            model_path=None,
            artifact_path=None,
            features=PERSONAL_CATEGORY_FEATURES,
            protocol=(
                "Stratified 80/20 fixed-seed holdout within one specialization "
                "sample; 3-fold CV uses training rows only."
            ),
            provenance=provenance,
            leakage={
                "test_rows_used_for_fit": False,
                "excluded_target_and_outcome_fields": [
                    "case_sub_category", "case_status", "decision_date",
                    "disposal_date", "duration_days",
                ],
                "lawyer_case_attribution": False,
            },
            limitations=[
                "Shared, non-attributed examples; performance is not lawyer-specific.",
                "Small specialty cohorts and generated labels require external validation.",
            ],
        )
        result["metrics"].update(
            _cross_validate_classifier(
                personal_category_pipeline(),
                x_train,
                y_train,
                cv_rows,
                result["name"],
            )
        )
        result.update(
            _save_candidate_model(
                artifact_dir,
                f"lawyer_personal_{specialization.replace(' ', '_').casefold()}_subcategory",
                pipeline,
                training_rows=len(y_train),
            )
        )
        results.append(result)
        _store_confusion_matrix(
            confusion_rows,
            result["name"],
            labels,
            result["metrics"]["confusion_matrix"],
        )


def _court_pipeline(
    features: Sequence[str],
    spec: dict[str, Any],
    estimator: Any,
) -> Pipeline:
    numeric_features = [
        name for name in features
        if name in spec["numeric"] or name in {"filing_year", "filing_month"}
    ]
    categorical_features = [name for name in features if name not in numeric_features]
    return build_regression_pipeline(
        numeric_features,
        categorical_features,
        estimator,
    )


def _temporal_holdout(
    frame: pd.DataFrame,
    date_column: str,
) -> tuple[pd.Index, pd.Index, pd.Timestamp]:
    dates = pd.to_datetime(frame[date_column], errors="coerce", format="mixed")
    valid_dates = dates.dropna()
    unique_dates = valid_dates.sort_values().unique()
    if len(unique_dates) < 2:
        raise ValueError(
            f"At least two distinct valid {date_column} values are required "
            "for a temporal holdout."
        )
    split_at = max(
        1,
        min(len(unique_dates) - 1, math.ceil(len(unique_dates) * (1 - TEST_SIZE))),
    )
    cutoff = pd.Timestamp(unique_dates[split_at])
    train_indices = frame.index[dates.notna() & dates.lt(cutoff)]
    test_indices = frame.index[dates.notna() & dates.ge(cutoff)]
    if train_indices.empty or test_indices.empty:
        raise ValueError(
            f"Temporal holdout on {date_column} produced an empty train or test set."
        )
    return train_indices, test_indices, cutoff


def _evaluate_court_models(
    results: list[dict[str, Any]],
    cv_rows: list[dict[str, Any]],
    feature_rows: list[dict[str, Any]],
    artifact_dir: Path,
) -> None:
    frame = pd.read_csv(CASE_DATASET, low_memory=False)
    for key in ("duration_random_forest", "filing_time_random_forest"):
        spec = REGRESSION_MODELS[key]
        configured_features = spec["numeric"] + spec["categorical"]
        time_aware = key == "filing_time_random_forest"
        features = [name for name in configured_features if name in frame]
        if time_aware:
            if "filing_date" not in frame:
                raise ValueError(
                    "The filing-time court evaluation requires filing_date for "
                    "temporal validation."
                )
            filing_dates = pd.to_datetime(
                frame["filing_date"], errors="coerce", format="mixed"
            )
            frame["filing_year"] = filing_dates.dt.year
            frame["filing_month"] = filing_dates.dt.month
            features.extend(
                name
                for name in ("filing_year", "filing_month")
                if name not in features
            )
        varying = [name for name in features if frame[name].nunique(dropna=True) > 1]
        target = pd.to_numeric(frame[spec["target"]], errors="coerce")
        working = frame[varying + [spec["target"]]].copy()
        if time_aware:
            working["_filing_date"] = filing_dates
        working[spec["target"]] = target
        working = working.replace([np.inf, -np.inf], np.nan).dropna(subset=[spec["target"]])
        working = working[working[spec["target"]] > 0]
        if time_aware:
            working = working.dropna(subset=["_filing_date"])
            train_indices, test_indices, cutoff = _temporal_holdout(
                working, "_filing_date"
            )
            train_frame = working.loc[train_indices].sort_values("_filing_date")
            test_frame = working.loc[test_indices].sort_values("_filing_date")
            x_train = train_frame[varying].copy()
            x_test = test_frame[varying].copy()
            y_train = train_frame[spec["target"]].astype(float)
            y_test = test_frame[spec["target"]].astype(float)
        else:
            x = working[varying].copy()
            y = working[spec["target"]].astype(float)
            x_train, x_test, y_train, y_test = train_test_split(
                x, y, test_size=TEST_SIZE, random_state=RANDOM_STATE
            )
        candidates = regression_candidate_estimators()
        selection_splitter = (
            TimeSeriesSplit(n_splits=CV_SPLITS)
            if time_aware
            else KFold(
                n_splits=min(CV_SPLITS, len(y_train)),
                shuffle=True,
                random_state=RANDOM_STATE,
            )
        )
        selection_cv_mae = {
            model_name: float(
                -cross_val_score(
                    _court_pipeline(varying, spec, estimator),
                    x_train,
                    y_train,
                    cv=selection_splitter,
                    scoring="neg_mean_absolute_error",
                    n_jobs=1,
                ).mean()
            )
            for model_name, estimator in candidates.items()
        }
        selected_model_name = min(selection_cv_mae, key=selection_cv_mae.get)
        pipeline = _court_pipeline(
            varying,
            spec,
            candidates[selected_model_name],
        )
        started = time.perf_counter()
        pipeline.fit(x_train, y_train)
        training_seconds = time.perf_counter() - started
        artifact_path = (
            COURT_DURATION_MODEL
            if not time_aware and selected_model_name == "RandomForestRegressor"
            else None
        )
        artifact = _load_pipeline_artifact(artifact_path) if artifact_path else None
        refit_prediction = pipeline.predict(x_test)
        artifact_matches_refit = False
        if artifact is not None:
            artifact_matches_refit = bool(
                np.allclose(
                    artifact.predict(x_test),
                    refit_prediction,
                    rtol=0,
                    atol=1e-10,
                )
            )
        selected = artifact if artifact_matches_refit else pipeline
        started = time.perf_counter()
        prediction = selected.predict(x_test)
        prediction_seconds = time.perf_counter() - started
        leak_features = (
            [
                "case_age_months",
                "number_of_hearings",
                "number_of_adjournments",
                "document_count",
                "case_stage",
                "hearing_frequency",
                "case_activity_frequency",
            ]
            if key == "duration_random_forest"
            else []
        )
        leakage_risk = bool(leak_features)
        result = _regression_result(
            name=(
                f"Court: {key.replace('_random_forest', '').replace('_', ' ')} "
                f"{selected_model_name}"
            ),
            layer="Court",
            purpose=(
                "Exploratory duration estimate using historical activity fields"
                if leakage_risk
                else "Case duration estimate from filing-time metadata"
            ),
            y_train=y_train,
            y_test=y_test,
            predictions=prediction,
            training_seconds=training_seconds,
            prediction_seconds=prediction_seconds,
            model_path=None,
            artifact_path=artifact_path,
            features=varying,
            unit=spec["unit"],
            protocol=(
                "Chronological holdout by filing_date; all test dates are on "
                f"or after {cutoff.date()}; expanding-window TimeSeriesSplit "
                "within the training period."
                if time_aware
                else (
                    "80/20 fixed-seed random holdout; preprocessing fitted on "
                    "training split; 3-fold CV uses training rows only."
                )
            ),
            provenance="court_admin_historical_case_dataset.csv; provenance not independently verified.",
            leakage={
                "test_rows_used_for_fit": False,
                "features_available_at_case_filing": not leakage_risk,
                "features_with_temporal_or_target_proxy_risk": leak_features,
                "saved_artifact_matches_reproducible_train_split": artifact_matches_refit,
                "holdout_strategy": (
                    "chronological_by_filing_date" if time_aware else "random"
                ),
                "holdout_cutoff": cutoff.date().isoformat() if time_aware else None,
            },
            limitations=[
                "Source provenance is not independently verified.",
                *(
                    ["Activity, stage, case-age, and hearing features may be measured after filing or encode realized duration; metrics are not a valid filing-time estimate."]
                    if leakage_risk else []
                ),
                *(
                    []
                    if time_aware or leakage_risk
                    else ["Random split is not future-year temporal validation."]
                ),
            ],
        )
        result["metrics"]["saved_artifact_match"] = (
            artifact_matches_refit if artifact is not None else None
        )
        result["metrics"].update(
            {
                "selected_model": selected_model_name,
                "selection_metric": "training-only cross-validated MAE",
                "selection_cv_mae_by_candidate": selection_cv_mae,
            }
        )
        cv_summary = _cross_validate_regressor(
            pipeline,
            x_train,
            y_train,
            cv_rows,
            result["name"],
            cv_splitter=(
                TimeSeriesSplit(n_splits=CV_SPLITS) if time_aware else None
            ),
        )
        result["metrics"].update(cv_summary)
        result.update(
            _save_candidate_model(
                artifact_dir,
                f"court_{key}",
                pipeline,
                training_rows=len(y_train),
            )
        )
        results.append(result)
        feature_rows.extend(
            {"model": result["name"], **entry, "method": "tree_impurity"}
            for entry in _feature_importances(selected)
        )

    justice_artifact_exists = COURT_JUSTICE_MODEL.is_file()
    justice_report_path = PROJECT_ROOT / "datasets" / "court" / "models" / "justice_duration_model_report.json"
    archived_metrics = None
    if justice_report_path.is_file():
        archived = json.loads(justice_report_path.read_text(encoding="utf-8"))
        archived_metrics = archived.get("random_forest")
    results.append({
        "name": "Court: Justice-source duration Random Forest",
        "layer": "Court",
        "task": "regression",
        "purpose": "Case duration prediction from Justice 2018 records",
        "status": "not_evaluable_missing_source_data",
        "reason": f"Required dataset is absent: {_relative_path(JUSTICE_SOURCE_DATASET)}.",
        "artifact_path": _relative_path(COURT_JUSTICE_MODEL) if justice_artifact_exists else None,
        "model_size_bytes": _model_size(COURT_JUSTICE_MODEL),
        "archived_report_metrics_not_recomputed": archived_metrics,
        "data_provenance": "Old report/artifact exists, but its source rows are not present for a fresh test evaluation.",
        "limitations": [
            "Archived metrics are not current-run results and cannot be independently reproduced without the source dataset.",
        ],
    })

def _evaluate_court_kmeans(
    results: list[dict[str, Any]],
    feature_rows: list[dict[str, Any]],
) -> None:
    frame = pd.read_csv(CASE_DATASET, low_memory=False)
    durations = pd.to_numeric(frame["actual_case_duration_months"], errors="coerce")
    durations = durations.replace([np.inf, -np.inf], np.nan).dropna()
    durations = durations[durations > 0]
    values = np.log1p(durations.to_numpy()).reshape(-1, 1)
    scaler = StandardScaler()
    scaled = scaler.fit_transform(values)
    model = KMeans(n_clusters=3, random_state=RANDOM_STATE, n_init=10)
    started = time.perf_counter()
    labels = model.fit_predict(scaled)
    training_seconds = time.perf_counter() - started
    metrics = {
        "silhouette_score": float(silhouette_score(scaled, labels)),
        "davies_bouldin_index": float(davies_bouldin_score(scaled, labels)),
        "inertia": float(model.inertia_),
        "cluster_count": int(len(np.unique(labels))),
        "cluster_sizes": {
            str(int(label)): int(count)
            for label, count in zip(*np.unique(labels, return_counts=True))
        },
        "target_unit": "months",
        "feature": "log1p(actual_case_duration_months), standardized",
    }
    results.append({
        "name": "Court: K-Means duration clustering",
        "layer": "Court",
        "task": "clustering",
        "purpose": "Exploratory grouping of positive duration values",
        "status": "evaluated",
        "source_rows": int(len(durations)),
        "training_rows": int(len(durations)),
        "test_rows": None,
        "features": ["actual_case_duration_months"],
        "target_unit": "months",
        "training_time_seconds": training_seconds,
        "prediction_time_ms_total": None,
        "prediction_time_ms_per_row": None,
        "model_size_bytes": None,
        "evaluation_protocol": "Unsupervised internal validation on all usable duration values; no labels exist for external cluster validation.",
        "data_provenance": "Historical case sample; source provenance not independently verified.",
        "leakage_check": {
            "supervised_target_leakage": "not_applicable",
            "interpretation": "Clusters use the duration itself; groups do not imply case type, risk, or delay cause.",
        },
        "metrics": metrics,
        "limitations": [
            "One-dimensional clustering of the duration variable is exploratory only.",
            "Silhouette and Davies-Bouldin score assess geometric separation, not legal meaning.",
        ],
    })
    for cluster in sorted(np.unique(labels)):
        members = durations.to_numpy()[labels == cluster]
        feature_rows.append({
            "model": "Court: K-Means duration clustering",
            "feature": f"duration_group_{int(cluster)}_median_months",
            "importance": float(np.median(members)),
            "method": "cluster_summary_median_not_feature_importance",
        })


def _evaluate_lawyer_ranking(
    results: list[dict[str, Any]],
) -> None:
    frame = pd.read_csv(LAWYER_PROFILE_DATASET)
    rows = []
    for index, row in frame.iterrows():
        rows.append({
            "id": int(index + 1),
            "name": row["lawyer_name"],
            "specialization": row["specialization"],
            "experience": float(row["experience_years"]),
            "location": row["city"],
            "languages": row["languages"],
            "consultation_fee": row["consultation_fee_inr"],
            "availability": row["availability"],
            "is_sample_data": bool(row.get("is_sample_data", True)),
        })
    field_set = {"location", "experience", "languages", "consultation_fee", "availability"}
    elapsed = []
    returned = 0
    for category in CATEGORY_SPECIALIZATIONS:
        started = time.perf_counter()
        ranked = rank_public_lawyers(
            rows,
            category=category,
            available_fields=field_set,
        )
        elapsed.append(time.perf_counter() - started)
        returned += len(ranked)
    results.append({
        "name": "Public User: weighted lawyer recommender",
        "layer": "Public User",
        "task": "ranking",
        "purpose": "Prioritize lawyers using specialization, location, language, budget, experience, verification, availability",
        "status": "runtime_and_coverage_only",
        "source_rows": len(rows),
        "candidate_results": returned,
        "training_time_seconds": None,
        "prediction_time_ms_per_query": float(np.mean(elapsed) * 1000),
        "data_provenance": "100 sample lawyer profiles; all are demo/sample records, not verified advocates.",
        "evaluation_protocol": "Ran current ranking function for all supported legal categories against the supplied profile CSV.",
        "metrics": {
            "queries_run": len(CATEGORY_SPECIALIZATIONS),
            "profiles": len(rows),
            "average_query_latency_ms": float(np.mean(elapsed) * 1000),
            "p95_query_latency_ms": float(np.percentile(elapsed, 95) * 1000),
            "ranking_relevance_metrics": None,
        },
        "leakage_check": {
            "relevance_labels_available": False,
            "precision_recall_ndcg_mrr_calculated": False,
        },
        "limitations": [
            "No labeled or human-reviewed query-to-lawyer relevance judgments; Precision@K, Recall@K, NDCG@K, and MRR cannot be calculated.",
            "Synthetic/demo profiles and their listed experience or availability are not independently verified.",
        ],
    })

    class _Mappings:
        def all(self) -> list[dict[str, Any]]:
            return [
                {
                    "id": row["id"],
                    "name": row["name"],
                    "specialization": row["specialization"],
                    "location": row["location"],
                    "is_demo": row["is_sample_data"],
                }
                for row in rows
            ]

    class _QueryResult:
        def mappings(self) -> _Mappings:
            return _Mappings()

    class _ProfileDatabase:
        def execute(self, _query: Any) -> _QueryResult:
            return _QueryResult()

    ranking_queries = []
    for profile in rows:
        if profile["specialization"] and profile["location"]:
            ranking_queries.append((
                str(profile["specialization"]),
                str(profile["location"]),
            ))
    ranking_times = []
    ranked_count = 0
    scores_match_weights = True
    for specialization, location in ranking_queries:
        started = time.perf_counter()
        ranking = rank_lawyers_endpoint(
            specialization=specialization,
            location=location,
            db=_ProfileDatabase(),
        )
        ranking_times.append(time.perf_counter() - started)
        lawyers = ranking["lawyers"]
        ranked_count += len(lawyers)
        for lawyer in lawyers:
            expected = 0.0
            if str(lawyer["specialization"]).casefold() == specialization.casefold():
                expected += 70.0
            if str(lawyer["location"]).casefold() == location.casefold():
                expected += 30.0
            scores_match_weights = scores_match_weights and np.isclose(
                float(lawyer["score"]), expected
            )
    results.append({
        "name": "Lawyer: weighted specialization/location ranking endpoint",
        "layer": "Lawyer",
        "task": "ranking",
        "purpose": "Rank active profiles by specialization and location match",
        "status": "runtime_and_coverage_only",
        "source_rows": len(rows),
        "candidate_results": ranked_count,
        "training_time_seconds": None,
        "prediction_time_ms_per_query": (
            float(np.mean(ranking_times) * 1000) if ranking_times else None
        ),
        "data_provenance": "100 sample lawyer profiles; all are demo/sample records, not verified advocates.",
        "evaluation_protocol": (
            "Called the actual Lawyer ranking endpoint function with an in-memory "
            "profile database for every profile's specialization/location pair."
        ),
        "metrics": {
            "queries_run": len(ranking_queries),
            "profiles": len(rows),
            "profiles_ranked": ranked_count,
            "average_query_latency_ms": (
                float(np.mean(ranking_times) * 1000) if ranking_times else None
            ),
            "p95_query_latency_ms": (
                float(np.percentile(ranking_times, 95) * 1000) if ranking_times else None
            ),
            "returned_scores_match_expected_weights": (
                bool(ranking_queries) and bool(scores_match_weights)
            ),
            "ranking_relevance_metrics": None,
        },
        "leakage_check": {
            "verified_experience_available": False,
            "relevant_case_history_available": False,
            "relevance_labels_available": False,
        },
        "limitations": [
            "No labeled or human-reviewed query-to-lawyer relevance judgments; ranking quality metrics cannot be calculated.",
            "The endpoint intentionally does not score experience or case history because those data are not reliably verified or linked.",
            "Synthetic/demo profiles are not independently verified.",
        ],
    })


def _evaluate_lawyer_analytics(
    results: list[dict[str, Any]],
) -> None:
    frame = pd.read_csv(CASE_DATASET, low_memory=False)
    category_groups = frame.groupby("case_category", dropna=False)
    timings = []
    for category, subset in category_groups:
        started = time.perf_counter()
        _ = subset["case_status"].value_counts(dropna=False)
        _ = pd.to_datetime(subset["filing_date"], errors="coerce", format="mixed").dt.to_period("M").value_counts()
        _ = pd.to_numeric(subset["number_of_hearings"], errors="coerce").describe()
        timings.append(time.perf_counter() - started)
    results.append({
        "name": "Lawyer: Pandas case analytics",
        "layer": "Lawyer",
        "task": "descriptive_analytics",
        "purpose": "Status, category, filing trends, duration, court and hearing summaries",
        "status": "data_quality_and_runtime_only",
        "source_rows": len(frame),
        "training_time_seconds": None,
        "processing_time_seconds": float(sum(timings)),
        "data_provenance": "Shared historical sample; no lawyer_id attribution in the file.",
        "evaluation_protocol": "Recomputed category, status, filing-month and hearing summaries by case category.",
        "metrics": {
            "categories_processed": int(len(timings)),
            "mean_category_processing_ms": float(np.mean(timings) * 1000) if timings else 0.0,
            "missing_cells": int(frame.isna().sum().sum()),
            "missing_lawyer_id_rows": int(frame["lawyer_id"].isna().sum()),
            "exact_duplicate_rows": int(frame.duplicated().sum()),
            "invalid_filing_dates": int(
                (frame["filing_date"].notna()
                 & pd.to_datetime(frame["filing_date"], errors="coerce").isna()).sum()
            ),
        },
        "limitations": [
            "This is operational data processing, not a predictive model; classification/regression scores do not apply.",
            "No analytics can be attributed to individual lawyers using this dataset.",
        ],
    })


def _evaluate_public_retrieval(
    results: list[dict[str, Any]],
) -> None:
    try:
        from app.user.public_user_legal_retrieval import (
            RetrievalIndexUnavailable,
            retrieve_legal_documents,
        )
    except ImportError as exc:
        results.append({
            "name": "Public User: Sentence-Transformer + FAISS legal retrieval",
            "layer": "Public User",
            "task": "retrieval",
            "status": "not_evaluable_dependency_missing",
            "reason": str(exc),
        })
        return
    if not LEGAL_QUERY_DATASET.is_file():
        results.append({
            "name": "Public User: Sentence-Transformer + FAISS legal retrieval",
            "layer": "Public User",
            "task": "retrieval",
            "status": "not_evaluable_missing_queries",
            "reason": "No query examples are available.",
        })
        return
    queries = pd.read_csv(LEGAL_QUERY_DATASET)["question"].dropna().astype(str).head(8).tolist()
    latencies = []
    top_scores = []
    context_hits = 0
    try:
        for query in queries:
            started = time.perf_counter()
            documents = retrieve_legal_documents(query, top_k=5)
            latencies.append(time.perf_counter() - started)
            if documents:
                context_hits += 1
                top_scores.append(float(documents[0]["cosine_similarity"]))
    except RetrievalIndexUnavailable as exc:
        results.append({
            "name": "Public User: Sentence-Transformer + FAISS legal retrieval",
            "layer": "Public User",
            "task": "retrieval",
            "status": "not_evaluable_index_unavailable",
            "reason": str(exc),
            "limitations": [
                "Retrieval relevance is not measurable without query-document judgments."
            ],
        })
        return
    results.append({
        "name": "Public User: Sentence-Transformer + FAISS legal retrieval",
        "layer": "Public User",
        "task": "retrieval",
        "status": "runtime_only_no_relevance_labels",
        "purpose": "Retrieve legal document passages for RAG context",
        "source_rows": len(queries),
        "training_time_seconds": None,
        "prediction_time_ms_per_query": (
            float(np.mean(latencies) * 1000) if latencies else None
        ),
        "evaluation_protocol": "Local-only retrieval benchmark on eight synthetic legal-query examples; no remote model or API calls.",
        "metrics": {
            "queries_benchmarked": len(queries),
            "mean_latency_ms": float(np.mean(latencies) * 1000) if latencies else None,
            "p95_latency_ms": float(np.percentile(latencies, 95) * 1000) if latencies else None,
            "queries_with_context": context_hits,
            "mean_top1_cosine_similarity": float(np.mean(top_scores)) if top_scores else None,
            "precision_at_k": None,
            "recall_at_k": None,
            "mrr": None,
        },
        "limitations": [
            "No labeled query-to-document relevance judgments; cosine similarity and context hit rate are not retrieval accuracy.",
            "Synthetic query examples are not representative of actual users.",
            "RAG answer faithfulness, relevance, and completeness require reference answers or human review; no such set is present.",
        ],
    })


def _static_inventory(results: list[dict[str, Any]]) -> list[dict[str, Any]]:
    available_statuses = {item["name"]: item.get("status") for item in results}
    return [
        {
            "layer": "Public User",
            "algorithm": "Curated keyword matching",
            "purpose": "Rule-first legal-query category classification in English and selected Indic scripts",
            "evaluation": "Evaluated as part of the rule-plus-logistic-regression holdout; rules are design-contaminated by synthetic seed set.",
            "status": available_statuses.get("Public User: keyword rules + TF-IDF + Logistic Regression"),
        },
        {
            "layer": "Public User",
            "algorithm": "TF-IDF + Logistic Regression",
            "purpose": "Legal-query category classification",
            "evaluation": "Stratified holdout with training-only vectorizer and inner CV.",
            "status": available_statuses.get("Public User: TF-IDF + Logistic Regression"),
        },
        {
            "layer": "Public User",
            "algorithm": "TF-IDF + Logistic Regression",
            "purpose": "User intent classification",
            "evaluation": "Stratified holdout and 3-fold cross-validation on manual synthetic seed set.",
            "status": available_statuses.get("Public User: intent TF-IDF + Logistic Regression"),
        },
        {
            "layer": "Public User",
            "algorithm": "Sentence-Transformer embeddings + FAISS inner-product search",
            "purpose": "Semantic legal document retrieval",
            "evaluation": "Runtime/index diagnostics only; no relevance labels for Precision@K/Recall@K/MRR.",
            "status": available_statuses.get("Public User: Sentence-Transformer + FAISS legal retrieval"),
        },
        {
            "layer": "Public User",
            "algorithm": "RAG / configured generative model",
            "purpose": "Generate legal information using retrieved context",
            "evaluation": "Not scored: no verified references/human judgments; external API deliberately not called.",
            "status": "not_evaluable_no_reference_answers",
        },
        {
            "layer": "Lawyer",
            "algorithm": "RandomForestRegressor",
            "purpose": "Aggregate and specialization-scoped case duration estimation",
            "evaluation": "Held-out regression metrics where resolved date labels exist; non-attributed samples labeled explicitly.",
            "status": "see individual Lawyer regression rows",
        },
        {
            "layer": "Lawyer",
            "algorithm": "RandomForestClassifier",
            "purpose": "Aggregate case category and specialization subcategory classification",
            "evaluation": "Held-out classification metrics, confusion matrices, and baseline where labels support it.",
            "status": "see individual Lawyer classification rows",
        },
        {
            "layer": "Lawyer",
            "algorithm": "Case outcome prediction",
            "purpose": "Predict a case's legal disposition/outcome",
            "evaluation": "No reliable labeled outcome target or supported production outcome classifier is available.",
            "status": "not_evaluable_no_reliable_outcome_labels",
        },
        {
            "layer": "Lawyer",
            "algorithm": "Weighted specialization/location ranking",
            "purpose": "Rank lawyers for a query",
            "evaluation": "Runtime and coverage only; relevance-ranking metrics lack ground truth.",
            "status": "runtime_and_coverage_only",
        },
        {
            "layer": "Lawyer",
            "algorithm": "Pandas case analytics",
            "purpose": "Summarize cases, status, category, filing trends, duration, court and hearings",
            "evaluation": "Completeness, data quality, processing time; not a predictive model.",
            "status": "data_quality_and_runtime_only",
        },
        {
            "layer": "Court",
            "algorithm": "RandomForestRegressor duration variants",
            "purpose": "Estimate duration at filing or from historical activity features",
            "evaluation": "Held-out regression metrics, CV, baseline, feature importance, leakage warnings.",
            "status": "see Court regression rows",
        },
        {
            "layer": "Court",
            "algorithm": "RandomForestRegressor Justice-source model",
            "purpose": "Estimate duration from Justice 2018 case fields",
            "evaluation": f"Not reproducible because source CSV is absent: {_relative_path(JUSTICE_SOURCE_DATASET)}.",
            "status": "not_evaluable_missing_source_data",
        },
        {
            "layer": "Court",
            "algorithm": "K-Means",
            "purpose": "Exploratory duration-only clustering",
            "evaluation": "Silhouette, Davies-Bouldin, inertia, and cluster-size diagnostics.",
            "status": available_statuses.get("Court: K-Means duration clustering"),
        },
        {
            "layer": "Court",
            "algorithm": "Time-series analysis",
            "purpose": "Descriptive monthly filing and disposition counts; no forecasting model",
            "evaluation": "Data completeness and monthly summary only; MAE/RMSE/MAPE are not applicable.",
            "status": "descriptive_only_no_forecast",
        },
        {
            "layer": "Court",
            "algorithm": "Pearson correlation analysis",
            "purpose": "Exploratory numeric feature correlations",
            "evaluation": "Descriptive association only; not a predictive algorithm.",
            "status": "descriptive_only",
        },
        {
            "layer": "Court",
            "algorithm": "Random Forest pendency-risk classifier",
            "purpose": "Pendency-risk classification",
            "evaluation": "No implemented classifier or reliable risk labels found in the repository.",
            "status": "not_implemented_or_no_labeled_target",
        },
        {
            "layer": "All",
            "algorithm": "SHAP explainability",
            "purpose": "Local/global feature attribution",
            "evaluation": "SHAP is not implemented; Random Forest impurity importances are exported where available.",
            "status": "not_implemented",
        },
    ]


def _write_charts(
    output_dir: Path,
    results: list[dict[str, Any]],
    confusion_rows: list[dict[str, Any]],
    feature_rows: list[dict[str, Any]],
    court_frame: pd.DataFrame,
) -> list[str]:
    charts = []
    confusion_groups: dict[str, list[dict[str, Any]]] = {}
    for row in confusion_rows:
        confusion_groups.setdefault(row["model"], []).append(row)
    for index, (model_name, rows) in enumerate(confusion_groups.items(), start=1):
        labels = list(dict.fromkeys(row["actual_label"] for row in rows))
        matrix = np.zeros((len(labels), len(labels)), dtype=int)
        positions = {label: item for item, label in enumerate(labels)}
        for row in rows:
            matrix[positions[row["actual_label"]], positions[row["predicted_label"]]] = row["count"]
        width = min(16, max(7, len(labels) * 0.7))
        fig, axis = plt.subplots(figsize=(width, width * 0.75))
        image = axis.imshow(matrix, cmap="Blues")
        axis.set_title(model_name)
        axis.set_xlabel("Predicted")
        axis.set_ylabel("Actual")
        axis.set_xticks(range(len(labels)), labels, rotation=60, ha="right", fontsize=8)
        axis.set_yticks(range(len(labels)), labels, fontsize=8)
        for row_index in range(len(labels)):
            for column_index in range(len(labels)):
                axis.text(column_index, row_index, str(matrix[row_index, column_index]),
                          ha="center", va="center", fontsize=7)
        fig.colorbar(image, ax=axis, label="Count")
        fig.tight_layout()
        filename = f"confusion_matrix_{index:02d}.png"
        fig.savefig(output_dir / filename, dpi=160)
        plt.close(fig)
        charts.append(filename)

    classification_items = [
        item for item in results
        if item.get("task") == "classification"
        and item.get("status") == "evaluated"
        and "f1_macro" in item.get("metrics", {})
    ]
    regression_items = [
        item for item in results
        if item.get("task") == "regression"
        and item.get("status") == "evaluated"
        and "mae" in item.get("metrics", {})
    ]
    fig, axes = plt.subplots(1, 2, figsize=(15, 6))
    if classification_items:
        names = [item["name"][:38] for item in classification_items]
        scores = [item["metrics"]["f1_macro"] for item in classification_items]
        axes[0].barh(names, scores, color="#4267a9")
        axes[0].set_xlim(0, 1)
        axes[0].set_title("Classification macro F1 (held-out)")
        axes[0].set_xlabel("Macro F1")
    else:
        axes[0].text(0.5, 0.5, "No supported classification models", ha="center")
        axes[0].set_axis_off()
    if regression_items:
        names = [
            f"{item['name'][:31]} [{item.get('target_unit', '')}]"
            for item in regression_items
        ]
        maes = [item["metrics"]["mae"] for item in regression_items]
        axes[1].barh(names, maes, color="#41866b")
        axes[1].set_title("Regression MAE (units shown per model)")
        axes[1].set_xlabel("MAE; do not compare across units")
    else:
        axes[1].text(0.5, 0.5, "No supported regression models", ha="center")
        axes[1].set_axis_off()
    fig.tight_layout()
    filename = "model_comparison.png"
    fig.savefig(output_dir / filename, dpi=160)
    plt.close(fig)
    charts.append(filename)

    random_forest_features = [
        row for row in feature_rows
        if row.get("method") == "random_forest_impurity"
    ]
    if random_forest_features:
        importance_by_model: dict[str, list[dict[str, Any]]] = {}
        for row in random_forest_features:
            importance_by_model.setdefault(row["model"], []).append(row)
        model_name = max(importance_by_model, key=lambda name: len(importance_by_model[name]))
        top = sorted(
            importance_by_model[model_name],
            key=lambda row: row["importance"],
            reverse=True,
        )[:15]
        fig, axis = plt.subplots(figsize=(10, max(4, len(top) * 0.32)))
        axis.barh(
            [row["feature"] for row in reversed(top)],
            [row["importance"] for row in reversed(top)],
            color="#ce8b3c",
        )
        axis.set_title(f"Random Forest feature importance: {model_name}")
        axis.set_xlabel("Impurity-based importance")
        fig.tight_layout()
        filename = "random_forest_feature_importance.png"
        fig.savefig(output_dir / filename, dpi=160)
        plt.close(fig)
        charts.append(filename)

    if "actual_case_duration_months" in court_frame:
        durations = pd.to_numeric(
            court_frame["actual_case_duration_months"], errors="coerce"
        ).dropna()
        durations = durations[durations > 0]
        if not durations.empty:
            fig, axis = plt.subplots(figsize=(8, 5))
            axis.hist(durations, bins=20, color="#6685b5", edgecolor="white")
            axis.set_title("Court duration sample used for K-Means")
            axis.set_xlabel("Actual case duration (months)")
            axis.set_ylabel("Cases")
            fig.tight_layout()
            filename = "court_duration_clustering_input.png"
            fig.savefig(output_dir / filename, dpi=160)
            plt.close(fig)
            charts.append(filename)
    return charts


def _write_csv(path: Path, rows: list[dict[str, Any]], fieldnames: Sequence[str] | None = None) -> None:
    if fieldnames is None:
        fieldnames = list(dict.fromkeys(
            key for row in rows for key in row.keys()
        ))
    with path.open("w", encoding="utf-8", newline="") as output:
        writer = csv.DictWriter(output, fieldnames=list(fieldnames), extrasaction="ignore")
        writer.writeheader()
        for row in rows:
            writer.writerow({
                key: json.dumps(json_safe(value), ensure_ascii=False)
                if isinstance(value, (dict, list, tuple))
                else json_safe(value)
                for key, value in row.items()
            })


def _summary_text(report: dict[str, Any], chart_paths: Sequence[str]) -> str:
    lines = [
        "NYAYAMARGA ML / ANALYTICS EVALUATION",
        f"Run: {report['run_id']}",
        f"Generated: {report['evaluated_at']}",
        f"Scikit-learn: {report['environment']['scikit_learn']}",
        "",
        "EVALUATED MODELS",
    ]
    for item in report["evaluations"]:
        if item.get("status") not in {"evaluated", "evaluated_with_limitations", "runtime_only_no_relevance_labels", "runtime_and_coverage_only", "data_quality_and_runtime_only"}:
            continue
        lines.append(f"- {item['name']} [{item.get('status')}]")
        metrics = item.get("metrics") or {}
        if item.get("task") == "classification":
            lines.append(
                "  "
                + ", ".join(
                    f"{key}={metrics.get(key):.4f}"
                    for key in ("accuracy", "precision_macro", "recall_macro", "f1_macro")
                    if isinstance(metrics.get(key), (int, float))
                )
            )
        elif item.get("task") == "regression":
            parts = []
            for key in ("mae", "rmse", "r2"):
                value = metrics.get(key)
                if isinstance(value, (int, float)):
                    unit = f" {item['target_unit']}" if (
                        key in {"mae", "rmse"} and item.get("target_unit")
                    ) else ""
                    parts.append(f"{key}={value:.4f}{unit}")
            lines.append("  " + ", ".join(parts))
        else:
            lines.append(
                "  "
                + ", ".join(
                    f"{key}={value}"
                    for key, value in metrics.items()
                    if isinstance(value, (int, float, str))
                )
            )
        if item.get("training_time_seconds") is not None:
            lines.append(f"  training_time_seconds={item['training_time_seconds']:.6f}")
        if item.get("prediction_time_ms_per_row") is not None:
            lines.append(f"  prediction_time_ms_per_row={item['prediction_time_ms_per_row']:.6f}")
        if item.get("limitations"):
            lines.append(f"  limitation={item['limitations'][0]}")

    lines.extend(["", "NOT EVALUABLE / LIMITATIONS"])
    for item in report["evaluations"]:
        if item.get("status") in {"evaluated", "evaluated_with_limitations", "runtime_only_no_relevance_labels", "runtime_and_coverage_only", "data_quality_and_runtime_only"}:
            continue
        reason = item.get("reason") or "; ".join(item.get("limitations", []))
        lines.append(f"- {item.get('name')}: {reason}")
    lines.extend(["", "DATASETS"])
    for item in report["dataset_quality"]:
        lines.append(
            f"- {item['dataset']}: {item['status']}; rows={item.get('rows')}; "
            f"missing_cells={item.get('missing_cells')}; duplicate_rows={item.get('duplicate_rows')}"
        )
    lines.extend(["", "CHARTS"])
    lines.extend(f"- {chart}" for chart in chart_paths)
    candidate_models = [
        item
        for item in report["evaluations"]
        if item.get("candidate_artifact_path")
    ]
    lines.extend(["", "TRAINING-PARTITION CANDIDATE MODELS (NOT PRODUCTION READY)"])
    lines.extend(
        f"- {Path(item['candidate_artifact_path']).name}"
        for item in candidate_models
    )
    lines.extend([
        "",
        "All scores are dataset-specific. Synthetic or unverified source data do not establish real-world model performance.",
    ])
    return "\n".join(lines) + "\n"


def run_evaluation() -> Path:
    run_id = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S.%fZ")
    output_dir = RESULTS_ROOT / run_id
    output_dir.mkdir(parents=True, exist_ok=False)
    started = time.perf_counter()

    evaluations: list[dict[str, Any]] = []
    confusion_rows: list[dict[str, Any]] = []
    cv_rows: list[dict[str, Any]] = []
    feature_rows: list[dict[str, Any]] = []

    _evaluate_public_legal_query(
        evaluations, confusion_rows, cv_rows, feature_rows, output_dir
    )
    _evaluate_public_intent(
        evaluations, confusion_rows, cv_rows, feature_rows, output_dir
    )
    _evaluate_lawyer_aggregate(
        evaluations, confusion_rows, cv_rows, feature_rows, output_dir
    )
    _evaluate_personal_history(
        evaluations, confusion_rows, cv_rows, feature_rows, output_dir
    )
    _evaluate_court_models(
        evaluations, cv_rows, feature_rows, output_dir
    )
    _evaluate_court_kmeans(evaluations, feature_rows)
    _evaluate_lawyer_ranking(evaluations)
    _evaluate_lawyer_analytics(evaluations)
    _evaluate_public_retrieval(evaluations)
    evaluations.append({
        "name": "Lawyer: case outcome prediction",
        "layer": "Lawyer",
        "task": "classification",
        "status": "not_evaluable_no_reliable_outcome_labels",
        "reason": (
            "The available case data does not provide a reliable, verified outcome "
            "label suitable for supervised prediction; no outcome model is trained."
        ),
    })
    evaluations.extend([
        {
            "name": "Public User: retrieval relevance metrics",
            "layer": "Public User",
            "task": "retrieval",
            "status": "not_evaluable_no_relevance_labels",
            "reason": (
                "No labeled query-to-document relevance judgments are available "
                "to calculate Precision@K, Recall@K, NDCG, or MRR."
            ),
        },
        {
            "name": "Public User: RAG answer quality",
            "layer": "Public User",
            "task": "generation",
            "status": "not_evaluable_no_reference_answers",
            "reason": (
                "No verified reference answers or human judgments are available; "
                "external generation APIs are not called by this evaluator."
            ),
        },
        {
            "name": "Court: pendency-risk classification",
            "layer": "Court",
            "task": "classification",
            "status": "not_implemented_or_no_labeled_target",
            "reason": (
                "No implemented pendency-risk classifier with reliable labeled "
                "targets was found."
            ),
        },
    ])

    court_frame = pd.read_csv(CASE_DATASET, low_memory=False)
    quality = [
        dataset_quality(LEGAL_QUERY_DATASET, key_columns=("question",)),
        dataset_quality(INTENT_DATASET, key_columns=("utterance",)),
        dataset_quality(CASE_DATASET, key_columns=("case_id",)),
        dataset_quality(
            PROJECT_ROOT / "datasets" / "court" / "nyayamarga_sample_upload.csv",
            key_columns=("case_number",),
        ),
        dataset_quality(LAWYER_PROFILE_DATASET, key_columns=("lawyer_id",)),
        dataset_quality(JUSTICE_SOURCE_DATASET, key_columns=("ddl_case_id",)),
    ]

    # Run the Court service as shipped to capture its complete current analysis branches.
    court_service_started = time.perf_counter()
    service_reports = run_court_analyses(court_frame)
    court_service_seconds = time.perf_counter() - court_service_started
    for report in service_reports:
        if report["key"] in {"kmeans", "time_series", "correlation"}:
            evaluations.append({
                "name": f"Court service: {report['key']}",
                "layer": "Court",
                "task": "descriptive_analysis" if report["key"] != "kmeans" else "clustering",
                "purpose": report["message"],
                "status": "evaluated" if report["status"] == "ran" else "not_evaluable",
                "source_rows": report["records"],
                "processing_time_seconds": court_service_seconds,
                "metrics": report["metrics"],
                "data": report["data"],
                "limitations": [
                    "Court analysis suite elapsed time is shared across multiple routines, not a per-algorithm runtime."
                ],
            })

    inventory = _static_inventory(evaluations)
    chart_paths = _write_charts(
        output_dir, evaluations, confusion_rows, feature_rows, court_frame
    )
    report = {
        "schema_version": 1,
        "run_id": run_id,
        "evaluated_at": datetime.now(timezone.utc).isoformat(),
        "project_root": str(PROJECT_ROOT),
        "environment": {
            "python": sys.version.split()[0],
            "pandas": pd.__version__,
            "numpy": np.__version__,
            "scikit_learn": sklearn.__version__,
            "matplotlib": matplotlib.__version__,
            "random_state": RANDOM_STATE,
            "test_size": TEST_SIZE,
            "cross_validation_splits": CV_SPLITS,
        },
        "total_run_time_seconds": time.perf_counter() - started,
        "algorithm_inventory": inventory,
        "evaluations": evaluations,
        "dataset_quality": quality,
        "generated_files": {},
    }

    _write_csv(output_dir / "model_metrics.csv", evaluations)
    _write_csv(output_dir / "dataset_quality.csv", quality)
    _write_csv(output_dir / "confusion_matrices.csv", confusion_rows)
    _write_csv(output_dir / "cross_validation.csv", cv_rows)
    _write_csv(output_dir / "feature_importance.csv", feature_rows)
    report["generated_files"] = {
        "json": "evaluation_report.json",
        "txt": "evaluation_report.txt",
        "model_metrics_csv": "model_metrics.csv",
        "dataset_quality_csv": "dataset_quality.csv",
        "confusion_matrices_csv": "confusion_matrices.csv",
        "cross_validation_csv": "cross_validation.csv",
        "feature_importance_csv": "feature_importance.csv",
        "charts": chart_paths,
        "candidate_models": [
            str(
                (PROJECT_ROOT / item["candidate_artifact_path"])
                .relative_to(output_dir)
            )
            for item in evaluations
            if item.get("candidate_artifact_path")
        ],
    }
    json_path = output_dir / "evaluation_report.json"
    json_path.write_text(
        json.dumps(json_safe(report), indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    (output_dir / "evaluation_report.txt").write_text(
        _summary_text(report, chart_paths),
        encoding="utf-8",
    )

    # A run is successful only if each requested format and every referenced chart exists.
    parsed = json.loads(json_path.read_text(encoding="utf-8"))
    required = [
        "evaluation_report.json",
        "evaluation_report.txt",
        "model_metrics.csv",
        "dataset_quality.csv",
        "confusion_matrices.csv",
        "cross_validation.csv",
        "feature_importance.csv",
        *chart_paths,
        *report["generated_files"]["candidate_models"],
    ]
    missing_outputs = [name for name in required if not (output_dir / name).is_file()]
    if missing_outputs:
        raise RuntimeError("Evaluation output verification failed: " + ", ".join(missing_outputs))
    if parsed["run_id"] != run_id or not evaluations:
        raise RuntimeError("Evaluation output verification failed: report is incomplete.")
    for item in evaluations:
        candidate_path = item.get("candidate_artifact_path")
        if candidate_path:
            path = PROJECT_ROOT / candidate_path
            if not path.is_file() or _sha256(path) != item["candidate_artifact_sha256"]:
                raise RuntimeError(
                    "Evaluation output verification failed for candidate model: "
                    + candidate_path
                )

    print(_summary_text(report, chart_paths))
    print(f"JSON report: {_relative_path(json_path)}")
    print(f"CSV reports and charts: {_relative_path(output_dir)}")
    print(f"Run completed in {report['total_run_time_seconds']:.2f} seconds.")
    return output_dir


if __name__ == "__main__":
    run_evaluation()
