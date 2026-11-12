import csv
from functools import lru_cache
from pathlib import Path

import joblib
from fastapi import HTTPException
from sklearn.pipeline import Pipeline

PROJECT_ROOT = Path(__file__).resolve().parents[3]
MODEL_PATH = Path(__file__).with_name("public_user_intent_classifier_v2.joblib")
SEED_DATASET_PATH = (
    PROJECT_ROOT
    / "datasets"
    / "raw"
    / "public_user"
    / "intent_classification_seed.csv"
)
SUPPORTED_INTENTS = (
    "Legal Information",
    "Lawyer Search",
    "Consultation Request",
    "General Legal Assistance",
)
MAX_UTTERANCE_LENGTH = 5000
MIN_INTENT_SCORE = 0.55
MIN_INTENT_MARGIN = 0.15


def load_seed_dataset(dataset_path: Path = SEED_DATASET_PATH) -> tuple[list[str], list[str]]:
    if not dataset_path.is_file():
        raise FileNotFoundError(f"Intent seed dataset not found: {dataset_path}")

    with dataset_path.open(encoding="utf-8", newline="") as dataset_file:
        reader = csv.DictReader(dataset_file)
        if not {"utterance", "intent", "source"}.issubset(reader.fieldnames or ()):
            raise ValueError(
                "Intent seed dataset must contain utterance, intent, and source columns."
            )
        rows = [
            (row["utterance"].strip(), row["intent"].strip(), row["source"].strip())
            for row in reader
            if row.get("utterance") and row.get("intent") and row.get("source")
        ]

    if any(source != "manual-seed" for _, _, source in rows):
        raise ValueError(
            "The intent training set must not mix manual seed examples with user data."
        )

    utterances = [utterance for utterance, _, _ in rows if utterance]
    intents = [intent for utterance, intent, _ in rows if utterance]
    unsupported_intents = set(intents) - set(SUPPORTED_INTENTS)
    if unsupported_intents:
        raise ValueError(
            "Intent seed dataset contains unsupported labels: "
            + ", ".join(sorted(unsupported_intents))
        )
    if len(utterances) != len(intents) or not utterances:
        raise ValueError("Intent seed dataset contains no valid examples.")

    return utterances, intents


@lru_cache(maxsize=1)
def load_intent_classifier() -> Pipeline:
    if not MODEL_PATH.is_file():
        raise HTTPException(
            status_code=503,
            detail=(
                "The public-user intent classifier is unavailable. "
                "Run backend/scripts/train_public_user_intent.py."
            ),
        )

    try:
        model = joblib.load(MODEL_PATH)
    except (OSError, EOFError, ValueError, ImportError) as exc:
        raise HTTPException(
            status_code=503,
            detail="The public-user intent classifier could not be loaded.",
        ) from exc

    if not isinstance(model, Pipeline) or not hasattr(model, "predict_proba"):
        raise HTTPException(
            status_code=503,
            detail="The public-user intent classifier artifact is invalid.",
        )
    if set(model.classes_) != set(SUPPORTED_INTENTS):
        raise HTTPException(
            status_code=503,
            detail="The intent classifier does not support the configured intents.",
        )

    return model


def classify_user_intent(utterance: str) -> dict[str, str | bool]:
    normalized_utterance = utterance.strip()
    if not normalized_utterance:
        raise HTTPException(status_code=422, detail="Request must not be empty.")
    if len(normalized_utterance) > MAX_UTTERANCE_LENGTH:
        raise HTTPException(
            status_code=422,
            detail=f"Request must be at most {MAX_UTTERANCE_LENGTH} characters.",
        )

    model = load_intent_classifier()
    probabilities = model.predict_proba([normalized_utterance])[0]
    ordered_indices = probabilities.argsort()[::-1]
    predicted_index = int(ordered_indices[0])
    score = float(probabilities[predicted_index])
    margin = (
        score - float(probabilities[ordered_indices[1]])
        if len(ordered_indices) > 1
        else score
    )
    intent = str(model.classes_[predicted_index])
    return {
        "intent": intent,
        "is_uncertain": (
            score < MIN_INTENT_SCORE or margin < MIN_INTENT_MARGIN
        ),
        "model_type": "TF-IDF + Logistic Regression",
        "training_data_notice": (
            "Experimental result from manually labeled generated requests. "
            "Scores are not calibrated and the model has not been validated "
            "on real user requests; please review the suggested intent."
        ),
    }
