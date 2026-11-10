from __future__ import annotations

from pathlib import Path
from typing import Any

import joblib
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import RandomForestClassifier
from sklearn.impute import SimpleImputer
from sklearn.model_selection import train_test_split
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder

from app.lawyer.ml.model_evaluation import classification_metrics, feature_importances
from app.lawyer.ml.preprocessing import MODEL_DIR
from app.lawyer.ml.duration_model import RANDOM_STATE

CATEGORY_TARGET = "case_category"
CATEGORY_FEATURES = (
    "case_complexity",
    "court_level",
    "jurisdiction",
    "court_type",
)
MINIMUM_CLASS_COUNT = 5


def _pipeline() -> Pipeline:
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
                list(CATEGORY_FEATURES),
            ),
        ],
        remainder="drop",
    )
    return Pipeline(
        steps=[
            ("preprocessor", preprocessor),
            (
                "model",
                RandomForestClassifier(
                    n_estimators=300,
                    min_samples_leaf=2,
                    max_features="sqrt",
                    class_weight="balanced_subsample",
                    n_jobs=-1,
                    random_state=RANDOM_STATE,
                ),
            ),
        ]
    )


def train_category_model(
    cases: pd.DataFrame,
    model_path: Path | None = None,
) -> tuple[dict[str, Any], Path | None] | None:
    labeled = cases.dropna(subset=[CATEGORY_TARGET]).copy()
    labels = labeled[CATEGORY_TARGET].astype(str).str.strip()
    valid_labels = labels.ne("") & labels.ne("<NA>")
    labeled = labeled.loc[valid_labels].copy()
    labels = labels.loc[valid_labels]
    counts = labels.value_counts()
    support = {
        "supported": bool(len(counts) >= 2 and int(counts.min()) >= MINIMUM_CLASS_COUNT),
        "labeled_rows": int(len(labeled)),
        "class_count": int(len(counts)),
        "minimum_class_rows": int(counts.min()) if len(counts) else 0,
        "class_counts": {str(name): int(count) for name, count in counts.items()},
        "target": CATEGORY_TARGET,
        "features": list(CATEGORY_FEATURES),
    }
    if not support["supported"]:
        return {
            **support,
            "reason": (
                "Category prediction requires at least two labeled classes "
                f"with at least {MINIMUM_CLASS_COUNT} rows each."
            ),
        }, None

    x = labeled.loc[:, list(CATEGORY_FEATURES)].copy()
    x_train, x_test, y_train, y_test = train_test_split(
        x,
        labels,
        test_size=0.2,
        random_state=RANDOM_STATE,
        stratify=labels,
    )
    pipeline = _pipeline()
    pipeline.fit(x_train, y_train)
    predictions = pipeline.predict(x_test)
    ordered_labels = sorted(labels.unique())
    evaluation = classification_metrics(y_test, predictions, ordered_labels)
    majority_baseline_accuracy = float(y_train.value_counts(normalize=True).max())
    prediction_ready = (
        evaluation["accuracy"] > majority_baseline_accuracy
    )
    metrics = {
        **support,
        **evaluation,
        "training_rows": int(len(x_train)),
        "test_rows": int(len(x_test)),
        "random_state": RANDOM_STATE,
        "majority_baseline_accuracy": majority_baseline_accuracy,
        "prediction_ready": prediction_ready,
        "evaluation_note": (
            "Held-out accuracy did not exceed the training majority-class "
            "baseline; treat model predictions as experimental."
            if not prediction_ready
            else "Held-out accuracy exceeded the majority-class baseline; "
            "external validation is still required."
        ),
        "leakage_excluded_features": [
            "case_category",
            "case_sub_category",
            "case_stage",
            "case_status",
            "resolution_type",
            "decision_date",
            "disposal_date",
            "duration_days",
        ],
        "feature_importance": feature_importances(pipeline),
    }

    target_path = model_path or MODEL_DIR / "case_category_random_forest.joblib"
    target_path.parent.mkdir(parents=True, exist_ok=True)
    joblib.dump(
        {
            "pipeline": pipeline,
            "features": list(CATEGORY_FEATURES),
            "target": CATEGORY_TARGET,
            "classes": ordered_labels,
            "random_state": RANDOM_STATE,
            "model_type": "RandomForestClassifier",
            "prediction_ready": prediction_ready,
        },
        target_path,
    )
    return metrics, target_path
