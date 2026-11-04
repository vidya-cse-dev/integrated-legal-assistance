import json
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from app.core.security import Principal, require_admin
from app.user.legal_query_classifier import (
    MAX_QUESTION_LENGTH,
    classify_question,
)
from app.user.legal_query_routes import get_current_user_id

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


class LegalQuestionClassificationRequest(BaseModel):
    question: str = Field(min_length=1, max_length=MAX_QUESTION_LENGTH)


@router.post("/classify")
def classify_legal_question(
    data: LegalQuestionClassificationRequest,
    _user_id: int = Depends(get_current_user_id),
):
    return classify_question(data.question)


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
