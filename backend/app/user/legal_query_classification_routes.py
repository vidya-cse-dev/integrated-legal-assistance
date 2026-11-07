import json
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from app.core.security import Principal, require_admin
from app.user.legal_language_support import (
    SupportedLanguage,
    contains_language_script,
    translate_legal_question_to_english,
)
from app.user.legal_query_classifier import (
    MAX_QUESTION_LENGTH,
    _match_legal_keyword,
    classify_question,
)
from app.user.public_user_intent import (
    MAX_UTTERANCE_LENGTH,
    classify_user_intent,
)

router = APIRouter(
    prefix="/api/v1/legal-query",
    tags=["Legal Query Classification"],
)
EVALUATION_REPORT_DIRECTORY = (
    Path(__file__).resolve().parents[2]
    / "reports"
    / "public_user"
    / "classification"
)
INTENT_EVALUATION_REPORT_DIRECTORY = (
    Path(__file__).resolve().parents[2]
    / "reports"
    / "public_user"
    / "intent"
)


class LegalQuestionClassificationRequest(BaseModel):
    question: str = Field(min_length=1, max_length=MAX_QUESTION_LENGTH)
    language: SupportedLanguage = "English"


class UserIntentClassificationRequest(BaseModel):
    utterance: str = Field(min_length=1, max_length=MAX_UTTERANCE_LENGTH)
    language: SupportedLanguage = "English"


@router.post("/classify")
async def classify_legal_question(
    data: LegalQuestionClassificationRequest,
):
    if _match_legal_keyword(data.question):
        return classify_question(data.question)
    classifier_question = data.question
    if (
        data.language != "English"
        and contains_language_script(data.question, data.language)
    ):
        classifier_question = await translate_legal_question_to_english(
            data.question,
            data.language,
        )
    return classify_question(classifier_question)


@router.post("/intent")
async def classify_public_user_intent(data: UserIntentClassificationRequest):
    utterance = data.utterance
    if (
        data.language != "English"
        and contains_language_script(data.utterance, data.language)
    ):
        utterance = await translate_legal_question_to_english(
            data.utterance,
            data.language,
        )
    return classify_user_intent(utterance)


@router.get("/evaluation-report")
def get_classifier_evaluation_report(
    _admin: Principal = Depends(require_admin),
):
    reports = sorted(
        EVALUATION_REPORT_DIRECTORY.glob("classification-*.json"),
        reverse=True,
    )
    if not reports:
        raise HTTPException(
            status_code=503,
            detail="No public-user classifier evaluation report is available.",
        )

    try:
        with reports[0].open(encoding="utf-8") as report_file:
            return json.load(report_file)
    except (OSError, json.JSONDecodeError) as exc:
        raise HTTPException(
            status_code=503,
            detail="The latest classifier evaluation report could not be read.",
        ) from exc


@router.get("/intent/evaluation-report")
def get_intent_evaluation_report(
    _admin: Principal = Depends(require_admin),
):
    reports = sorted(
        INTENT_EVALUATION_REPORT_DIRECTORY.glob("intent-*.json"),
        reverse=True,
    )
    if not reports:
        raise HTTPException(
            status_code=503,
            detail="No public-user intent evaluation report is available.",
        )

    try:
        with reports[0].open(encoding="utf-8") as report_file:
            return json.load(report_file)
    except (OSError, json.JSONDecodeError) as exc:
        raise HTTPException(
            status_code=503,
            detail="The latest intent evaluation report could not be read.",
        ) from exc
