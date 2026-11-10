import re
from decimal import Decimal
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
    "budget": 15,
    "experience": 10,
    "verification": 10,
    "availability": 5,
}


class LawyerRecommendationRequest(BaseModel):
    category: str = Field(min_length=1, max_length=50)
    question: str = Field(default="", max_length=5000)
    language: str | None = Field(default=None, min_length=1, max_length=50)
    location: str | None = Field(default=None, min_length=1, max_length=150)
    consultation_budget: Decimal | None = Field(
        default=None,
        ge=0,
        max_digits=10,
        decimal_places=2,
    )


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
        return availability in {
            "available",
            "accepting requests",
            "accepting clients",
            "limited slots",
            "open",
        }
    return None


def _availability_score(row: dict[str, Any]) -> float | None:
    if row.get("is_available") is not None:
        return 1.0 if _status_is_true(row["is_available"]) else 0.0
    availability = _normalize(row.get("availability"))
    return {
        "available": 1.0,
        "accepting requests": 0.8,
        "accepting clients": 0.8,
        "open": 0.8,
        "limited slots": 0.5,
        "busy": 0.0,
        "unavailable": 0.0,
    }.get(availability)


def rank_lawyers(
    rows: list[dict[str, Any]],
    *,
    category: str,
    question: str = "",
    language: str | None = None,
    location: str | None = None,
    consultation_budget: Decimal | float | None = None,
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
    has_budget = (
        consultation_budget is not None
        and "consultation_fee" in field_set
    )
    has_experience = "experience" in field_set
    has_verification = "is_verified" in field_set
    has_availability = bool({"is_available", "availability"} & field_set)
    active_weights = [PRIORITY_WEIGHTS["specialization"]]
    if requested_locations and has_location:
        active_weights.append(PRIORITY_WEIGHTS["location"])
    if requested_languages and has_language:
        active_weights.append(PRIORITY_WEIGHTS["language"])
    if has_budget:
        active_weights.append(PRIORITY_WEIGHTS["budget"])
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

        if has_budget:
            fee_value = row.get("consultation_fee")
            if fee_value is not None:
                fee = Decimal(str(fee_value))
                budget = Decimal(str(consultation_budget))
                if fee <= budget:
                    points += PRIORITY_WEIGHTS["budget"]
                    reasons.append(
                        f"Consultation fee fits within ₹{budget.normalize():f}"
                    )
                else:
                    reasons.append(
                        f"Consultation fee exceeds budget by ₹{fee - budget:f}"
                    )
            else:
                reasons.append("Consultation fee not listed")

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
            availability_score = _availability_score(row)
            if availability_score is not None:
                points += PRIORITY_WEIGHTS["availability"] * availability_score
                if availability_score == 1:
                    reasons.append("Currently available")
                elif availability_score > 0:
                    reasons.append(f"Availability: {row.get('availability')}")
                else:
                    reasons.append("Currently unavailable")
            else:
                reasons.append("Availability not listed")

        if row.get("is_sample_data") or row.get("is_demo"):
            reasons.append("Sample profile; not a verified advocate")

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
        "consultation_fee": "consultation_fee",
        "description": "description",
        "is_demo": "is_demo",
        "is_sample_data": "is_demo",
        "source_lawyer_id": "source_lawyer_id",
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
    where_clauses = ["is_active = 1"] if "is_active" in columns else []
    if {"is_demo", "source_lawyer_id"} <= columns:
        where_clauses.append(
            "(COALESCE(is_demo, 0) = 0 OR source_lawyer_id IS NOT NULL)"
        )
    where_sql = (
        f"WHERE {' AND '.join(where_clauses)}"
        if where_clauses
        else ""
    )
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
        consultation_budget=data.consultation_budget,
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
            "consultation_fee": row.get("consultation_fee"),
            "description": row.get("description"),
            "lawyer_id": row.get("source_lawyer_id"),
            "is_sample_data": (
                bool(row.get("is_demo"))
                if row.get("is_demo") is not None
                else False
            ),
            "is_verified": (
                _status_is_true(row.get("is_verified"))
                if row.get("is_verified") is not None
                else None
            ),
            "is_available": row.get("is_available"),
            "availability": row.get("availability"),
            "photo_url": (
                f"/api/v1/lawyers/{row['id']}/photo"
                if row.get("profile_photo_filename")
                else None
            ),
            "priority_score": row["priority_score"],
            "matching_reasons": row["matching_reasons"],
        }
        for row in ranked
    ]
    question_locations = {
        _normalize(row.get("location"))
        for row in rows
        if row.get("location") and _contains_requested_value(
            data.question,
            str(row["location"]),
        )
    }
    preferred_locations = question_locations or (
        {_normalize(data.location)} if data.location else set()
    )
    messages = []
    if lawyers and preferred_locations:
        if not any(
            _normalize(lawyer["city"]) in preferred_locations
            for lawyer in lawyers
        ):
            preferred_city = next(
                (
                    str(row["location"])
                    for row in rows
                    if _normalize(row.get("location")) in preferred_locations
                ),
                data.location,
            )
            if preferred_city:
                messages.append(
                    f"No {canonical_category} profiles are listed in {preferred_city}; "
                    "showing relevant profiles from other cities."
                )
    if lawyers and data.consultation_budget is not None:
        budget = Decimal(str(data.consultation_budget))
        if not any(
            lawyer["consultation_fee"] is not None
            and Decimal(str(lawyer["consultation_fee"])) <= budget
            for lawyer in lawyers
        ):
            messages.append(
                f"No listed {canonical_category} profile fits within ₹{budget.normalize():f}; "
                "showing relevant profiles with their fees."
            )
    return {
        "category": canonical_category,
        "lawyers": lawyers,
        "message": "; ".join(messages) if messages else (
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
    question: str = Query(default="", max_length=5000),
    consultation_budget: Decimal | None = Query(default=None, ge=0),
    _user_id: int = Depends(get_current_user_id),
    db: Session = Depends(get_db),
):
    if _user_id < 1:
        raise HTTPException(status_code=401, detail="Invalid or expired token.")
    return _build_recommendations(
        LawyerRecommendationRequest(
            category=category,
            question=question,
            language=language,
            location=location,
            consultation_budget=consultation_budget,
        ),
        db,
    )
