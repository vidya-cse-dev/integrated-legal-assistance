from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field

from app.user.legal_query_classifier import (
    MAX_QUESTION_LENGTH,
    classify_question,
)
from app.user.legal_query_routes import get_current_user_id

router = APIRouter(
    prefix="/api/v1/legal-query",
    tags=["Legal Query Classification"],
)


class LegalQuestionClassificationRequest(BaseModel):
    question: str = Field(min_length=1, max_length=MAX_QUESTION_LENGTH)


@router.post("/classify")
def classify_legal_question(
    data: LegalQuestionClassificationRequest,
    _user_id: int = Depends(get_current_user_id),
):
    return classify_question(data.question)
