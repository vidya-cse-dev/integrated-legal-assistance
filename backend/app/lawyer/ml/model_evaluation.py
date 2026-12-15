from __future__ import annotations

from typing import Any, Sequence

import numpy as np
from sklearn.metrics import (
    accuracy_score,
    classification_report,
    confusion_matrix,
    f1_score,
    mean_absolute_error,
    mean_squared_error,
    precision_score,
    r2_score,
    recall_score,
)


def regression_metrics(actual: Sequence[float], predicted: Sequence[float]) -> dict[str, float]:
    return {
        "mae_days": float(mean_absolute_error(actual, predicted)),
        "rmse_days": float(np.sqrt(mean_squared_error(actual, predicted))),
        "r2": float(r2_score(actual, predicted)),
    }


def classification_metrics(
    actual: Sequence[str],
    predicted: Sequence[str],
    labels: Sequence[str],
) -> dict[str, Any]:
    return {
        "accuracy": float(accuracy_score(actual, predicted)),
        "precision_macro": float(
            precision_score(actual, predicted, average="macro", zero_division=0)
        ),
        "recall_macro": float(
            recall_score(actual, predicted, average="macro", zero_division=0)
        ),
        "f1_macro": float(
            f1_score(actual, predicted, average="macro", zero_division=0)
        ),
        "precision_weighted": float(
            precision_score(actual, predicted, average="weighted", zero_division=0)
        ),
        "recall_weighted": float(
            recall_score(actual, predicted, average="weighted", zero_division=0)
        ),
        "f1_weighted": float(
            f1_score(actual, predicted, average="weighted", zero_division=0)
        ),
        "labels": list(labels),
        "confusion_matrix": confusion_matrix(
            actual,
            predicted,
            labels=labels,
        ).tolist(),
        "per_class": classification_report(
            actual,
            predicted,
            labels=labels,
            output_dict=True,
            zero_division=0,
        ),
    }


def feature_importances(pipeline: Any) -> list[dict[str, Any]]:
    model = pipeline.named_steps["model"]
    preprocessor = pipeline.named_steps["preprocessor"]
    names = preprocessor.get_feature_names_out()
    if hasattr(model, "feature_importances_"):
        importances = model.feature_importances_
    elif hasattr(model, "coef_"):
        coefficients = np.asarray(model.coef_)
        importances = np.mean(np.abs(coefficients), axis=0)
    else:
        return []
    return sorted(
        (
            {
                "feature": str(name),
                "importance": float(importance),
            }
            for name, importance in zip(names, importances)
        ),
        key=lambda item: item["importance"],
        reverse=True,
    )
