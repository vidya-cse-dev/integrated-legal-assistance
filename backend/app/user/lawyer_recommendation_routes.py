from pathlib import Path

from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import FileResponse
from fastapi.responses import FileResponse
from sqlalchemy import bindparam, inspect, text
from sqlalchemy.orm import Session

from app.db.database import get_db
from app.user.legal_query_classifier import SUPPORTED_CATEGORIES
from app.user.legal_query_routes import get_current_user_id

router = APIRouter(prefix="/api/v1/lawyers", tags=["Lawyer Recommendations"])
PROFILE_PHOTO_DIR = Path(__file__).resolve().parents[2] / "uploads" / "lawyer_profiles"
PROFILE_PHOTO_DIR = Path(__file__).resolve().parents[2] / "uploads" / "lawyer_profiles"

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


@router.get("/directory")
def get_lawyer_directory(db: Session = Depends(get_db)):
    columns = {column["name"] for column in inspect(db.get_bind()).get_columns("lawyers")}
    required_columns = {
        "id", "name", "specialization", "experience", "location",
        "languages", "consultation_fee", "description", "is_active", "is_demo",
    }
    if not required_columns <= columns:
        raise HTTPException(status_code=503, detail="The lawyer directory schema is unavailable.")
    if not {"auth_user_id", "availability", "profile_photo_filename"} <= columns:
        return {"lawyers": []}

    rows = db.execute(text("""
        SELECT id, name, specialization, experience, location, languages,
               consultation_fee, description, availability, profile_photo_filename
        FROM lawyers
        WHERE is_active = 1 AND is_demo = 0 AND auth_user_id IS NOT NULL
        ORDER BY name ASC, id ASC
    """)).mappings().all()
    return {
        "lawyers": [
            {
                "id": row["id"],
                "name": row["name"],
                "specialization": row["specialization"],
                "experience": row["experience"],
                "location": row["location"],
                "languages": row["languages"],
                "consultation_fee": row["consultation_fee"],
                "description": row["description"],
                "availability": row["availability"],
                "photo_url": (
                    f"/api/v1/lawyers/{row['id']}/photo"
                    if row["profile_photo_filename"]
                    else None
                ),
            }
            for row in rows
        ]
    }


@router.get("/{lawyer_id}/photo")
def get_lawyer_profile_photo(lawyer_id: int, db: Session = Depends(get_db)):
    columns = {column["name"] for column in inspect(db.get_bind()).get_columns("lawyers")}
    if "profile_photo_filename" not in columns:
        raise HTTPException(status_code=404, detail="Lawyer photo not found.")
    row = db.execute(
        text("""
            SELECT profile_photo_filename
            FROM lawyers
            WHERE id = :lawyer_id AND is_active = 1 AND is_demo = 0
        """),
        {"lawyer_id": lawyer_id},
    ).first()
    if row is None or not row[0]:
        raise HTTPException(status_code=404, detail="Lawyer photo not found.")
    photo_path = (PROFILE_PHOTO_DIR / row[0]).resolve()
    if photo_path.parent != PROFILE_PHOTO_DIR.resolve() or not photo_path.is_file():
        raise HTTPException(status_code=404, detail="Lawyer photo not found.")
    media_type = {
        ".jpg": "image/jpeg",
        ".png": "image/png",
        ".webp": "image/webp",
    }.get(photo_path.suffix.lower())
    if media_type is None:
        raise HTTPException(status_code=404, detail="Lawyer photo not found.")
    return FileResponse(
        photo_path,
        media_type=media_type,
        headers={"Cache-Control": "public, max-age=3600"},
    )


@router.get("/directory")
def get_lawyer_directory(db: Session = Depends(get_db)):
    columns = {column["name"] for column in inspect(db.get_bind()).get_columns("lawyers")}
    required = {
        "id", "name", "specialization", "experience", "location",
        "languages", "consultation_fee", "description", "is_active", "is_demo",
    }
    if not required <= columns:
        raise HTTPException(status_code=503, detail="The lawyer directory schema is unavailable.")
    if not {"auth_user_id", "availability", "profile_photo_filename"} <= columns:
        return {"lawyers": []}

    rows = db.execute(text("""
        SELECT id, name, specialization, experience, location, languages,
               consultation_fee, description, availability, profile_photo_filename
        FROM lawyers
        WHERE is_active = 1 AND is_demo = 0 AND auth_user_id IS NOT NULL
        ORDER BY name ASC, id ASC
    """)).mappings().all()
    return {
        "lawyers": [
            {
                "id": row["id"],
                "name": row["name"],
                "specialization": row["specialization"],
                "experience": row["experience"],
                "location": row["location"],
                "languages": row["languages"],
                "consultation_fee": row["consultation_fee"],
                "description": row["description"],
                "availability": row["availability"],
                "photo_url": (
                    f"/api/v1/lawyers/{row['id']}/photo"
                    if row["profile_photo_filename"]
                    else None
                ),
            }
            for row in rows
        ]
    }


@router.get("/{lawyer_id}/photo")
def get_lawyer_profile_photo(lawyer_id: int, db: Session = Depends(get_db)):
    columns = {column["name"] for column in inspect(db.get_bind()).get_columns("lawyers")}
    if "profile_photo_filename" not in columns:
        raise HTTPException(status_code=404, detail="Lawyer photo not found.")
    row = db.execute(
        text("""
            SELECT profile_photo_filename
            FROM lawyers
            WHERE id = :lawyer_id AND is_active = 1 AND is_demo = 0
        """),
        {"lawyer_id": lawyer_id},
    ).first()
    if row is None or not row[0]:
        raise HTTPException(status_code=404, detail="Lawyer photo not found.")
    photo_path = (PROFILE_PHOTO_DIR / row[0]).resolve()
    if photo_path.parent != PROFILE_PHOTO_DIR.resolve() or not photo_path.is_file():
        raise HTTPException(status_code=404, detail="Lawyer photo not found.")
    media_type = {
        ".jpg": "image/jpeg",
        ".png": "image/png",
        ".webp": "image/webp",
    }.get(photo_path.suffix.lower())
    if media_type is None:
        raise HTTPException(status_code=404, detail="Lawyer photo not found.")
    return FileResponse(photo_path, media_type=media_type, headers={"Cache-Control": "public, max-age=3600"})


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
               {available_column if available_column else 'NULL'} AS is_available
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
