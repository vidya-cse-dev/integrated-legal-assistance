from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import bindparam, text
from sqlalchemy.orm import Session

from app.db.database import get_db
from app.user.legal_query_classifier import SUPPORTED_CATEGORIES
from app.user.legal_query_routes import get_current_user_id

router = APIRouter(prefix="/api/v1/lawyers", tags=["Lawyer Recommendations"])

CATEGORY_SPECIALIZATIONS = {
    "Property Law": ("property law", "property", "real estate law", "land law"),
    "Family Law": ("family law", "family", "matrimonial law"),
    "Criminal Law": ("criminal law", "criminal", "penal law"),
    "Employment Law": (
        "employment law",
        "employment",
        "labour law",
        "labor law",
    ),
    "Consumer Rights": (
        "consumer rights",
        "consumer law",
        "consumer protection",
    ),
    "Cyber Law": ("cyber law", "cyber", "information technology law", "digital law"),
    "General": ("general", "general law"),
}
CANONICAL_CATEGORIES = {category.casefold(): category for category in SUPPORTED_CATEGORIES}
MAX_RECOMMENDATIONS = 10


@router.get("/recommendations")
def get_lawyer_recommendations(
    category: str = Query(min_length=1, max_length=50),
    _user_id: int = Depends(get_current_user_id),
    db: Session = Depends(get_db),
):
    normalized_category = category.strip().casefold()
    canonical_category = CANONICAL_CATEGORIES.get(normalized_category)
    if canonical_category is None:
        raise HTTPException(
            status_code=422,
            detail="Category must be one of the supported legal categories.",
        )

    specializations = CATEGORY_SPECIALIZATIONS[canonical_category]
    statement = text(
        """
        SELECT id, full_name, specialization, experience_years, city,
               is_verified, is_available
        FROM lawyers
        WHERE LOWER(TRIM(COALESCE(specialization, ''))) IN :specializations
        ORDER BY is_verified DESC, is_available DESC,
                 experience_years DESC, full_name ASC, id ASC
        LIMIT :result_limit
        """
    ).bindparams(bindparam("specializations", expanding=True))
    rows = db.execute(
        statement,
        {
            "specializations": specializations,
            "result_limit": MAX_RECOMMENDATIONS,
        },
    ).mappings().all()

    lawyers = [
        {
            "id": row["id"],
            "name": row["full_name"],
            "specialization": row["specialization"],
            "experience": row["experience_years"],
            "city": row["city"],
            "is_verified": bool(row["is_verified"]),
            "is_available": bool(row["is_available"]),
        }
        for row in rows
    ]

    return {
        "category": canonical_category,
        "lawyers": lawyers,
        "message": (
            None
            if lawyers
            else f"No lawyers specializing in {canonical_category} are currently listed."
        ),
    }
