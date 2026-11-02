from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import bindparam, inspect, text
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
    columns = {column["name"] for column in inspect(db.get_bind()).get_columns("lawyers")}
    if {"full_name", "experience_years", "city", "specialization", "id"} <= columns:
        name_column = "full_name"
        experience_column = "experience_years"
        city_column = "city"
    elif {"name", "experience", "location", "specialization", "id"} <= columns:
        name_column = "name"
        experience_column = "experience"
        city_column = "location"
    else:
        raise HTTPException(
            status_code=503,
            detail="The lawyer directory schema is unavailable or unsupported.",
        )

    verified_column = "is_verified" if "is_verified" in columns else None
    available_column = "is_available" if "is_available" in columns else None
    photo_column = (
        "profile_photo_filename"
        if "profile_photo_filename" in columns
        else None
    )
    where_clauses = [
        "LOWER(TRIM(COALESCE(specialization, ''))) IN :specializations"
    ]
    if "is_active" in columns:
        where_clauses.append("is_active = 1")
    if "is_demo" in columns:
        where_clauses.append("is_demo = 0")

    order_columns = [
        f"{column} DESC"
        for column in (verified_column, available_column)
        if column is not None
    ]
    order_columns.extend((f"{experience_column} DESC", f"{name_column} ASC", "id ASC"))
    statement = text(
        f"""
        SELECT id, {name_column} AS full_name, specialization,
               {experience_column} AS experience_years,
               {city_column} AS city,
               {verified_column if verified_column else 'NULL'} AS is_verified,
               {available_column if available_column else 'NULL'} AS is_available,
               {photo_column if photo_column else 'NULL'} AS profile_photo_filename
        FROM lawyers
        WHERE {' AND '.join(where_clauses)}
        ORDER BY {', '.join(order_columns)}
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
            "is_verified": (
                bool(row["is_verified"])
                if row["is_verified"] is not None
                else None
            ),
            "is_available": (
                bool(row["is_available"])
                if row["is_available"] is not None
                else None
            ),
            "photo_url": (
                f"/api/v1/lawyers/{row['id']}/photo"
                if row["profile_photo_filename"]
                else None
            ),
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
