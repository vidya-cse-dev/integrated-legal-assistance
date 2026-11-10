from __future__ import annotations

from pathlib import Path
from typing import Any, Mapping

import numpy as np
import joblib
import pandas as pd

from app.lawyer.ml.category_model import CATEGORY_FEATURES
from app.lawyer.ml.duration_model import DURATION_FEATURES
from app.lawyer.ml.preprocessing import MODEL_DIR


def _load_artifact(path: Path) -> dict[str, Any]:
    if not path.is_file():
        raise FileNotFoundError(f"Trained model artifact was not found: {path}")
    artifact = joblib.load(path)
    if not isinstance(artifact, dict) or "pipeline" not in artifact:
        raise ValueError(f"Model artifact has an unsupported format: {path}")
    return artifact


def _categorical_value(value: Any) -> Any:
    if value is None:
        return np.nan
    if isinstance(value, str) and not value.strip():
        return np.nan
    return value


def _duration_features(payload: Mapping[str, Any]) -> pd.DataFrame:
    filing_value = payload.get("filing_date")
    if filing_value is None or not str(filing_value).strip():
        raise ValueError("filing_date is required for case-duration prediction.")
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
        "case_category": _categorical_value(payload.get("case_category")),
        "case_sub_category": _categorical_value(payload.get("case_sub_category")),
        "court_level": _categorical_value(payload.get("court_level")),
        "jurisdiction": _categorical_value(payload.get("jurisdiction")),
        "court_type": _categorical_value(payload.get("court_type")),
        "filing_year": int(filing_date.year),
        "filing_month": int(filing_date.month),
    }
    return pd.DataFrame([values], columns=list(DURATION_FEATURES))


def _category_features(payload: Mapping[str, Any]) -> pd.DataFrame:
    values = {
        feature: _categorical_value(payload.get(feature))
        for feature in CATEGORY_FEATURES
    }
    return pd.DataFrame([values], columns=list(CATEGORY_FEATURES))


def predict_case_duration(
    payload: Mapping[str, Any],
    model_path: Path | None = None,
) -> dict[str, Any]:
    if not isinstance(payload, Mapping):
        raise ValueError("Prediction input must be an object.")
    artifact = _load_artifact(
        model_path or MODEL_DIR / "case_duration_random_forest.joblib"
    )
    features = _duration_features(payload)
    prediction = float(artifact["pipeline"].predict(features)[0])
    return {
        "estimated_duration_days": max(0.0, prediction),
        "unit": "days",
        "evaluation": artifact.get("evaluation"),
        "notice": (
            "Exploratory statistical estimate only; it is not a guaranteed "
            "decision date or legal outcome."
        ),
    }


def predict_case_category(
    payload: Mapping[str, Any],
    model_path: Path | None = None,
) -> dict[str, Any]:
    if not isinstance(payload, Mapping):
        raise ValueError("Prediction input must be an object.")
    artifact = _load_artifact(
        model_path or MODEL_DIR / "case_category_random_forest.joblib"
    )
    features = _category_features(payload)
    pipeline = artifact["pipeline"]
    category = str(pipeline.predict(features)[0])
    probabilities = pipeline.predict_proba(features)[0]
    classes = [str(value) for value in pipeline.named_steps["model"].classes_]
    confidence = float(max(probabilities)) if len(probabilities) else None
    return {
        "predicted_category": category,
        "confidence": confidence,
        "classes": classes,
        "prediction_ready": bool(artifact.get("prediction_ready", False)),
        "evaluation_warning": (
            None
            if artifact.get("prediction_ready", False)
            else "Held-out performance did not exceed the majority-class baseline; "
            "treat this prediction as experimental."
        ),
    }
