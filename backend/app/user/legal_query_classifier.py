from functools import lru_cache
from pathlib import Path

import joblib
from fastapi import HTTPException
from sklearn.pipeline import Pipeline

MODEL_TYPE = "TF-IDF + Logistic Regression"
MODEL_PATH = Path(__file__).with_name("legal_query_classifier.joblib")
SUPPORTED_CATEGORIES = (
    "Property Law",
    "Family Law",
    "Criminal Law",
    "Employment Law",
    "Consumer Rights",
    "Cyber Law",
    "General",
)
MAX_QUESTION_LENGTH = 5000
MIN_CONFIDENCE = 0.40
MIN_CONFIDENCE_MARGIN = 0.08


@lru_cache(maxsize=1)
def load_classifier() -> Pipeline:
    if not MODEL_PATH.is_file():
        raise HTTPException(
            status_code=503,
            detail=(
                "The legal query classifier is not trained or its model file is "
                "unavailable. Run backend/scripts/train_legal_query_classifier.py."
            ),
        )

    try:
        model = joblib.load(MODEL_PATH)
    except (OSError, EOFError, ValueError, ImportError) as exc:
        raise HTTPException(
            status_code=503,
            detail="The legal query classifier model could not be loaded.",
        ) from exc

    if not isinstance(model, Pipeline) or not hasattr(model, "predict_proba"):
        raise HTTPException(
            status_code=503,
            detail="The legal query classifier model artifact is invalid.",
        )

    trained_categories = set(model.classes_)
    if trained_categories != set(SUPPORTED_CATEGORIES):
        raise HTTPException(
            status_code=503,
            detail="The classifier does not support the configured legal categories.",
        )

    return model


def classify_question(question: str) -> dict[str, str | float | bool]:
    normalized_question = question.strip()
    if not normalized_question:
        raise HTTPException(status_code=422, detail="Question must not be empty.")
    if len(normalized_question) > MAX_QUESTION_LENGTH:
        raise HTTPException(
            status_code=422,
            detail=f"Question must be at most {MAX_QUESTION_LENGTH} characters.",
        )

    model = load_classifier()
    probabilities = model.predict_proba([normalized_question])[0]
    ordered_indices = probabilities.argsort()[::-1]
    predicted_index = int(ordered_indices[0])
    confidence = float(probabilities[predicted_index])
    margin = (
        confidence - float(probabilities[ordered_indices[1]])
        if len(ordered_indices) > 1
        else confidence
    )
    predicted_category = str(model.classes_[predicted_index])

    return {
        "predicted_category": predicted_category,
        "confidence": confidence,
        "is_uncertain": (
            confidence < MIN_CONFIDENCE or margin < MIN_CONFIDENCE_MARGIN
        ),
        "model_type": MODEL_TYPE,
    }
