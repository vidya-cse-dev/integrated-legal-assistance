from pathlib import Path
import re

import joblib
from fastapi import HTTPException
from sklearn.pipeline import Pipeline

from app.user.legal_query_multilingual_keywords import (
    MULTILINGUAL_KEYWORD_CATEGORIES,
)

MODEL_TYPE = "Legal keyword rules + TF-IDF + Logistic Regression"
MODEL_PATH = Path(__file__).with_name("legal_query_classifier_v2.joblib")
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

KEYWORD_CATEGORIES = {
    "Criminal Law": (
        "criminal law",
        "criminal",
        "murder",
        "murdered",
        "murdering",
        "murderer",
        "homicide",
        "killed",
        "manslaughter",
        "rape",
        "sexual assault",
        "theft",
        "steal",
        "stolen",
        "robbery",
        "robbed",
        "burglary",
        "assault",
        "assaulted",
        "assaulting",
        "attacked",
        "attack",
        "kidnapping",
        "abduction",
        "arrest",
        "bail",
        "FIR",
        "police complaint",
        "criminal case",
        "criminal offence",
        "criminal offense",
        "blackmail",
        "sexual harassment",
        "extortion",
        "vandalism",
        "trespass",
        "fraud",
        "criminal fraud",
    ),
    "Family Law": (
        "family law",
        "family",
        "divorce",
        "child custody",
        "custody",
        "child support",
        "alimony",
        "spousal maintenance",
        "marriage",
        "marital",
        "spouse",
        "domestic violence",
        "domestic abuse",
        "adoption",
        "separation",
        "visitation rights",
        "family dispute",
    ),
    "Property Law": (
        "property law",
        "property",
        "land dispute",
        "land",
        "land ownership",
        "title deed",
        "property deed",
        "tenant",
        "landlord",
        "rental",
        "rent",
        "lease",
        "eviction",
        "security deposit",
        "flat owner",
        "flat landlord",
        "apartment owner",
        "apartment landlord",
        "house owner",
        "homeowner",
        "owner of my flat",
        "owner of the flat",
        "owner of my apartment",
        "owner of the apartment",
        "boundary dispute",
        "real estate",
        "builder",
        "ownership dispute",
        "encroachment",
    ),
    "Employment Law": (
        "employment law",
        "employment",
        "employee",
        "employer",
        "salary",
        "unpaid wages",
        "wages",
        "overtime",
        "wrongful termination",
        "termination",
        "fired",
        "dismissed",
        "workplace",
        "labour law",
        "labor law",
        "labour",
        "labor",
        "gratuity",
        "provident fund",
        "workplace harassment",
        "severance",
        "experience certificate",
    ),
    "Consumer Rights": (
        "consumer rights",
        "consumer law",
        "consumer",
        "consumer complaint",
        "refund",
        "warranty",
        "defective product",
        "faulty product",
        "seller",
        "product",
        "service provider",
        "unfair trade",
        "overcharged",
        "billing dispute",
        "return policy",
        "insurance claim",
        "insurance",
        "cancelled service",
        "cancelled flight",
    ),
    "Cyber Law": (
        "cyber law",
        "cyber",
        "hacked",
        "hacking",
        "phishing",
        "data breach",
        "identity theft",
        "stole my identity",
        "stolen identity",
        "online fraud",
        "internet fraud",
        "upi fraud",
        "otp scam",
        "online scam",
        "cybercrime",
        "cyber crime",
        "unauthorized access",
        "unauthorised access",
        "ransomware",
        "account hacked",
        "social media account",
        "online harassment",
    ),
}

KANNADA_KEYWORD_CATEGORIES = {
    "Criminal Law": (
        "ಪೊಲೀಸ್ ದೂರು",
        "ಕ್ರಿಮಿನಲ್ ಪ್ರಕರಣ",
        "ಲೈಂಗಿಕ ಕಿರುಕುಳ",
        "ಅತ್ಯಾಚಾರ",
        "ಅಪಹರಣ",
        "ದರೋಡೆ",
        "ಕಳ್ಳತನ",
        "ಹಲ್ಲೆ",
        "ಜಾಮೀನು",
        "ಎಫ್‌ಐಆರ್",
        "ಎಫ್ಐಆರ್",
        "ಕೊಲೆ",
        "ಹತ್ಯೆ",
        "ಬೆದರಿಕೆ",
    ),
    "Family Law": (
        "ಮಕ್ಕಳ ಪಾಲನೆ",
        "ಮಕ್ಕಳ ಕಸ್ಟಡಿ",
        "ಗೃಹ ಹಿಂಸೆ",
        "ಜೀವನಾಂಶ",
        "ಡಿವೋರ್ಸ್",
        "ಅಲಿಮನಿ",
        "ವಿಚ್ಛೇದನ",
        "ವಿವಾಹ",
        "ಮದುವೆ",
        "ದತ್ತು",
    ),
    "Property Law": (
        "ಬಾಡಿಗೆ ಠೇವಣಿ",
        "ಆಸ್ತಿ ವಿವಾದ",
        "ಭೂ ವಿವಾದ",
        "ಮನೆ ಮಾಲೀಕ",
        "ಬಾಡಿಗೆದಾರ",
        "ರಿಯಲ್ ಎಸ್ಟೇಟ್",
        "ಬಾಡಿಗೆ ಒಪ್ಪಂದ",
        "ಜಮೀನು",
        "ಬಾಡಿಗೆ",
        "ರೆಂಟ್",
        "ಲೀಸ್",
        "ಆಸ್ತಿ",
        "ಭೂಮಿ",
    ),
    "Employment Law": (
        "ಕೆಲಸದ ಸ್ಥಳದ ಕಿರುಕುಳ",
        "ಕೆಲಸದಿಂದ ವಜಾ",
        "ಕೆಲಸದಿಂದ ತೆಗೆದುಹಾಕಿ",
        "ಗ್ರಾಚ್ಯುಟಿ",
        "ಸಾಲರಿ",
        "ಸ್ಯಾಲರಿ",
        "ವೇತನ",
        "ಸಂಬಳ",
        "ಉದ್ಯೋಗ ಕಾನೂನು",
        "ಉದ್ಯೋಗ",
    ),
    "Consumer Rights": (
        "ದೋಷಪೂರಿತ ಉತ್ಪನ್ನ",
        "ಗ್ರಾಹಕ ಹಕ್ಕು",
        "ಹಣ ಮರುಪಾವತಿ",
        "ಮರುಪಾವತಿ",
        "ರಿಫಂಡ್",
        "ವಾರಂಟಿ",
        "ಖಾತರಿ",
        "ವಿಮೆ ಕ್ಲೇಮ್",
        "ಗ್ರಾಹಕ ಕಾನೂನು",
    ),
    "Cyber Law": (
        "ಆನ್‌ಲೈನ್ ವಂಚನೆ",
        "ಯುಪಿಐ ವಂಚನೆ",
        "ಒಟಿಪಿ ವಂಚನೆ",
        "ಡೇಟಾ ಕಳವು",
        "ಸೈಬರ್ ಕ್ರೈಂ",
        "ಫಿಶಿಂಗ್",
        "ಹ್ಯಾಕಿಂಗ್",
        "ಹ್ಯಾಕ್",
        "ಸೈಬರ್",
    ),
}

_classifier_cache: tuple[int, int, Pipeline] | None = None


def _contains_kannada(text: str) -> bool:
    return any("\u0c80" <= character <= "\u0cff" for character in text)


def _match_legal_keyword(question: str) -> tuple[str, str] | None:
    normalized_question = question.casefold()
    matches = []
    keyword_categories = {
        category: (
            *keywords,
            *KANNADA_KEYWORD_CATEGORIES.get(category, ()),
            *MULTILINGUAL_KEYWORD_CATEGORIES.get(category, ()),
        )
        for category, keywords in KEYWORD_CATEGORIES.items()
    }
    for category, keywords in keyword_categories.items():
        for keyword in keywords:
            if _contains_kannada(keyword):
                if keyword.casefold() in normalized_question:
                    matches.append(
                        (len(keyword.split()), len(keyword), category, keyword)
                    )
                continue
            parts = re.split(r"\s+", keyword.casefold())
            pattern = r"(?<!\w)" + r"[\s-]+".join(
                re.escape(part) for part in parts
            ) + r"(?!\w)"
            if re.search(pattern, normalized_question):
                matches.append((len(keyword.split()), len(keyword), category, keyword))

    if not matches:
        return None

    matches.sort(reverse=True)
    longest_phrase_size = matches[0][:2]
    best_category_matches = [
        match for match in matches if match[:2] == longest_phrase_size
    ]
    best_categories = {match[2] for match in best_category_matches}
    if len(best_categories) != 1:
        return None

    return best_category_matches[0][2], best_category_matches[0][3]


def clear_classifier_cache() -> None:
    global _classifier_cache
    _classifier_cache = None


def load_classifier() -> Pipeline:
    global _classifier_cache
    if not MODEL_PATH.is_file():
        raise HTTPException(
            status_code=503,
            detail=(
                "The legal query classifier is not trained or its model file is "
                "unavailable. Run backend/scripts/train_legal_query_classifier.py."
            ),
        )

    model_stat = MODEL_PATH.stat()
    model_signature = (model_stat.st_mtime_ns, model_stat.st_size)
    if (
        _classifier_cache is not None
        and _classifier_cache[:2] == model_signature
    ):
        return _classifier_cache[2]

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

    _classifier_cache = (*model_signature, model)
    return model


def classify_question(
    question: str,
) -> dict[str, str | float | bool | None]:
    normalized_question = question.strip()
    if not normalized_question:
        raise HTTPException(status_code=422, detail="Question must not be empty.")
    if len(normalized_question) > MAX_QUESTION_LENGTH:
        raise HTTPException(
            status_code=422,
            detail=f"Question must be at most {MAX_QUESTION_LENGTH} characters.",
        )

    keyword_match = _match_legal_keyword(normalized_question)
    if keyword_match:
        predicted_category, matched_keyword = keyword_match
        return {
            "predicted_category": predicted_category,
            "confidence": None,
            "is_uncertain": False,
            "model_type": "Legal keyword match",
            "classification_method": "keyword_match",
            "matched_keyword": matched_keyword,
        }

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
        "classification_method": "tfidf_logistic_regression",
        "matched_keyword": None,
    }
