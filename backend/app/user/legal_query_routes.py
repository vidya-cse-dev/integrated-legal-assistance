
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.security import Principal, require_public_user
from app.db.database import get_db
from app.models.legal_workflow import LegalQuery

router = APIRouter(
    prefix="/api/v1/legal-queries",
    tags=["Legal Queries"],
)


class LegalQueryCreate(BaseModel):
    question: str = Field(min_length=1, max_length=5000)
    category: str = Field(default="General", min_length=1, max_length=100)


def get_current_user_id(
    principal: Principal = Depends(require_public_user),
) -> int:
    return principal.user.id


def _query_payload(query: LegalQuery) -> dict:
    return {
        "id": query.id,
        "question": query.question,
        "category": query.category,
        "answer": query.answer,
        "status": query.analysis_status,
        "analysis_status": query.analysis_status,
        "created_at": query.created_at.isoformat() + "Z",
    }


@router.post("", status_code=status.HTTP_201_CREATED)
def submit_legal_query(
    data: LegalQueryCreate,
    principal: Principal = Depends(require_public_user),
    db: Session = Depends(get_db),
):
    question = data.question.strip()
    if not question:
        raise HTTPException(status_code=422, detail="Question must not be empty.")
    query = LegalQuery(
        user_id=principal.user.id,
        question=question,
        category=data.category.strip() or "General",
        analysis_status="submitted",
    )
    db.add(query)
    db.commit()
    db.refresh(query)
    return _query_payload(query)


@router.get("/my")
def get_my_legal_queries(
    user_id: int = Depends(get_current_user_id),
    db: Session = Depends(get_db),
):
    queries = (
        db.query(LegalQuery)
        .filter(LegalQuery.user_id == user_id)
        .order_by(LegalQuery.created_at.desc(), LegalQuery.id.desc())
        .all()
    )
    return {"queries": [_query_payload(query) for query in queries]}


@router.get("/my/{query_id}")
def get_my_legal_query(
    query_id: int,
    principal: Principal = Depends(require_public_user),
    db: Session = Depends(get_db),
):
    query = (
        db.query(LegalQuery)
        .filter(
            LegalQuery.id == query_id,
            LegalQuery.user_id == principal.user.id,
        )
        .first()
    )
    if query is None:
        raise HTTPException(status_code=404, detail="Legal query not found.")
    return _query_payload(query)
