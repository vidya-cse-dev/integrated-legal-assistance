import re
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import inspect, text
from sqlalchemy.orm import Session

from app.db.database import get_db
from app.user.legal_language_support import SUPPORTED_LANGUAGES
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
MAX_RECOMMENDATIONS = 5
PRIORITY_WEIGHTS = {
    "specialization": 40,
    "location": 20,
    "language": 15,
    "experience": 10,
    "verification": 10,
    "availability": 5,
}


class LawyerRecommendationRequest(BaseModel):
    category: str = Field(min_length=1, max_length=50)
    question: str = Field(default="", max_length=5000)
    language: str | None = Field(default=None, min_length=1, max_length=50)
    location: str | None = Field(default=None, min_length=1, max_length=150)


def _normalize(value: Any) -> str:
    return " ".join(str(value or "").casefold().split())


def _normalize_specialization(value: Any) -> str:
    return _normalize(re.sub(r"[_-]+", " ", str(value or "")))


def _contains_requested_value(question: str, value: str) -> bool:
    normalized_question = _normalize(question)
    normalized_value = _normalize(value)
    if not normalized_question or not normalized_value:
        return False
    pattern = rf"(?<!\w){re.escape(normalized_value)}(?!\w)"
    return re.search(pattern, normalized_question) is not None


def _language_values(value: Any) -> set[str]:
    if not isinstance(value, str):
        return set()
    return {
        _normalize(language)
        for language in re.split(r"[,;/|]", value)
        if _normalize(language)
    }


def _status_is_true(value: Any) -> bool:
    if isinstance(value, bool):
        return value
    if isinstance(value, int):
        return value == 1
    return _normalize(value) in {"true", "yes", "verified", "available"}


def _availability_value(row: dict[str, Any]) -> bool | None:
    if row.get("is_available") is not None:
        return _status_is_true(row["is_available"])
    availability = _normalize(row.get("availability"))
    if availability:
        return availability in {"available", "accepting clients", "open"}
    return None


def rank_lawyers(
    rows: list[dict[str, Any]],
    *,
    category: str,
    question: str = "",
    language: str | None = None,
    location: str | None = None,
    available_fields: set[str] | None = None,
) -> list[dict[str, Any]]:
    all_rows = [dict(row) for row in rows]
    explicit_locations = {
        _normalize(row.get("location"))
        for row in all_rows
        if row.get("location") and _contains_requested_value(
            question,
            str(row["location"]),
        )
    }
    explicit_languages = {
        _normalize(supported_language)
        for supported_language in SUPPORTED_LANGUAGES
        if _contains_requested_value(question, supported_language)
    }
    specializations = {
        _normalize_specialization(value)
        for value in CATEGORY_SPECIALIZATIONS[category]
    }
    candidates = [
        row
        for row in all_rows
        if _normalize_specialization(row.get("specialization")) in specializations
    ]

    if explicit_locations:
        candidates = [
            row for row in candidates
            if not _normalize(row.get("location"))
            or _normalize(row.get("location")) in explicit_locations
        ]
    if explicit_languages:
        candidates = [
            row for row in candidates
            if not _language_values(row.get("languages"))
            or _language_values(row.get("languages")) & explicit_languages
        ]
    if not candidates:
        return []

    requested_locations = explicit_locations or {
        _normalize(location)
    } - {""}
    requested_languages = explicit_languages or {
        _normalize(language)
    } - {""}
    field_set = available_fields or set()
    has_location = "location" in field_set
    has_language = "languages" in field_set
    has_experience = "experience" in field_set
    has_verification = "is_verified" in field_set
    has_availability = bool({"is_available", "availability"} & field_set)
    active_weights = [PRIORITY_WEIGHTS["specialization"]]
    if requested_locations and has_location:
        active_weights.append(PRIORITY_WEIGHTS["location"])
    if requested_languages and has_language:
        active_weights.append(PRIORITY_WEIGHTS["language"])
    if has_experience:
        active_weights.append(PRIORITY_WEIGHTS["experience"])
    if has_verification:
        active_weights.append(PRIORITY_WEIGHTS["verification"])
    if has_availability:
        active_weights.append(PRIORITY_WEIGHTS["availability"])
    maximum_experience = max(
        (float(row.get("experience") or 0) for row in candidates),
        default=0,
    )
    denominator = sum(active_weights)

    ranked = []
    for row in candidates:
        points = PRIORITY_WEIGHTS["specialization"]
        reasons = [f"Specialization matches {category}"]

        if requested_locations and has_location:
            if _normalize(row.get("location")) in requested_locations:
                points += PRIORITY_WEIGHTS["location"]
                reasons.append(f"Location matches {row['location']}")
            else:
                reasons.append("Location preference not matched")

        if requested_languages and has_language:
            matched_languages = (
                _language_values(row.get("languages")) & requested_languages
            )
            if matched_languages:
                points += PRIORITY_WEIGHTS["language"]
                reasons.append(
                    "Speaks preferred language: "
                    + ", ".join(sorted(matched_languages))
                )
            else:
                reasons.append("Preferred language not listed")

        experience = float(row.get("experience") or 0)
        if has_experience and maximum_experience > 0 and experience > 0:
            points += (
                PRIORITY_WEIGHTS["experience"]
                * experience
                / maximum_experience
            )
            reasons.append(f"{row['experience']} years of listed experience")

        if has_verification:
            if _status_is_true(row.get("is_verified")):
                points += PRIORITY_WEIGHTS["verification"]
                reasons.append("Profile is verified")
            elif row.get("is_verified") is None:
                reasons.append("Verification not listed")
            else:
                reasons.append("Profile is not verified")

        availability = _availability_value(row)
        if has_availability:
            if availability is True:
                points += PRIORITY_WEIGHTS["availability"]
                reasons.append("Currently available")
            elif availability is None:
                reasons.append("Availability not listed")
            else:
                reasons.append("Not currently available")

        ranked.append(
            {
                **row,
                "is_available": availability,
                "priority_score": round(points / denominator * 100, 2),
                "matching_reasons": reasons,
            }
        )

    ranked.sort(
        key=lambda lawyer: (
            -lawyer["priority_score"],
            -float(lawyer.get("experience") or 0),
            str(lawyer.get("name") or "").casefold(),
            int(lawyer["id"]),
        )
    )
    return ranked[:MAX_RECOMMENDATIONS]


def _build_recommendations(
    data: LawyerRecommendationRequest,
    db: Session,
):
    canonical_category = CANONICAL_CATEGORIES.get(data.category.strip().casefold())
    if canonical_category is None:
        raise HTTPException(
            status_code=422,
            detail="Category must be one of the supported legal categories.",
        )

    columns = {
        column["name"]
        for column in inspect(db.get_bind()).get_columns("lawyers")
    }
    name_column = "full_name" if "full_name" in columns else "name"
    experience_column = (
        "experience_years" if "experience_years" in columns else "experience"
    )
    location_column = "city" if "city" in columns else "location"
    required_columns = {
        "id",
        name_column,
        "specialization",
        experience_column,
        location_column,
    }
    if not required_columns <= columns:
        raise HTTPException(
            status_code=503,
            detail="The lawyer directory schema is unavailable or unsupported.",
        )

    optional_columns = {
        "languages": "languages",
        "is_verified": "is_verified",
        "is_available": "is_available",
        "availability": "availability",
        "profile_photo_filename": "profile_photo_filename",
    }
    select_columns = [
        "id",
        f"{name_column} AS name",
        "specialization",
        f"{experience_column} AS experience",
        f"{location_column} AS location",
    ]
    select_columns.extend(
        f"{column} AS {alias}" if column in columns else f"NULL AS {alias}"
        for alias, column in optional_columns.items()
    )
    where_sql = "WHERE is_active = 1" if "is_active" in columns else ""
    rows = db.execute(
        text(f"""
            SELECT {', '.join(select_columns)}
            FROM lawyers
            {where_sql}
        """)
    ).mappings().all()
    available_fields = {
        "location",
        "experience",
        *(field for field in optional_columns if field in columns),
    }
    ranked = rank_lawyers(
        [dict(row) for row in rows],
        category=canonical_category,
        question=data.question,
        language=data.language,
        location=data.location,
        available_fields=available_fields,
    )
    lawyers = [
        {
            "id": row["id"],
            "name": row["name"],
            "specialization": row["specialization"],
            "experience": row["experience"],
            "city": row["location"],
            "languages": row["languages"],
            "is_verified": (
                _status_is_true(row["is_verified"])
                if row["is_verified"] is not None
                else None
            ),
            "is_available": row["is_available"],
            "availability": row["availability"],
            "photo_url": (
                f"/api/v1/lawyers/{row['id']}/photo"
                if row["profile_photo_filename"]
                else None
            ),
            "priority_score": row["priority_score"],
            "matching_reasons": row["matching_reasons"],
        }
        for row in ranked
    ]
    return {
        "category": canonical_category,
        "lawyers": lawyers,
        "message": (
            None
            if lawyers
            else f"No suitable {canonical_category} lawyers are currently listed."
        ),
    }


@router.post("/recommendations")
def get_lawyer_recommendations(
    data: LawyerRecommendationRequest,
    _user_id: int = Depends(get_current_user_id),
    db: Session = Depends(get_db),
):
    if _user_id < 1:
        raise HTTPException(status_code=401, detail="Invalid or expired token.")
    return _build_recommendations(data, db)


@router.get("/recommendations")
def get_lawyer_recommendations_legacy(
    category: str = Query(min_length=1, max_length=50),
    language: str | None = Query(default=None, min_length=1, max_length=50),
    location: str | None = Query(default=None, min_length=1, max_length=150),
    _user_id: int = Depends(get_current_user_id),
    db: Session = Depends(get_db),
):
    if _user_id < 1:
        raise HTTPException(status_code=401, detail="Invalid or expired token.")
    return _build_recommendations(
        LawyerRecommendationRequest(
            category=category,
            language=language,
            location=location,
        ),
        db,
    )
