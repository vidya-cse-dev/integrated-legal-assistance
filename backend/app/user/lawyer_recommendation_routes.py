from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.core.security import Principal, require_public_user
from app.db.database import get_db
from app.models.auth_user import AuthUser
from app.models.legal_workflow import (
    Appointment,
    AvailabilitySlot,
    LawyerProfile,
    UserProfile,
)
from app.services.legal_workflow import slot_is_booked
from app.user.legal_query_classifier import SUPPORTED_CATEGORIES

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
    city: str | None = Query(default=None, max_length=150),
    principal: Principal = Depends(require_public_user),
    db: Session = Depends(get_db),
):
    normalized_category = category.strip().casefold()
    canonical_category = CANONICAL_CATEGORIES.get(normalized_category)
    if canonical_category is None:
        raise HTTPException(
            status_code=422,
            detail="Category must be one of the supported legal categories.",
        )

    specializations = tuple(
        specialization.casefold()
        for specialization in CATEGORY_SPECIALIZATIONS[canonical_category]
    )
    user_profile = db.get(UserProfile, principal.user.id)
    preferred_city = (city or (user_profile.location if user_profile else None) or "").strip()
    preferred_language = (
        user_profile.preferred_language.casefold() if user_profile else ""
    )
    profiles = (
        db.query(LawyerProfile)
        .join(AuthUser, AuthUser.id == LawyerProfile.user_id)
        .filter(
            AuthUser.is_active.is_(True),
            LawyerProfile.is_active.is_(True),
            func.lower(func.trim(LawyerProfile.specialization)).in_(specializations),
        )
        .order_by(LawyerProfile.experience_years.desc(), LawyerProfile.full_name.asc())
        .all()
    )

    lawyers = []
    for profile in profiles:
        slots = (
            db.query(AvailabilitySlot)
            .filter(
                AvailabilitySlot.lawyer_id == profile.id,
                AvailabilitySlot.is_active.is_(True),
                AvailabilitySlot.starts_at > datetime.now(timezone.utc).replace(
                    tzinfo=None
                ),
            )
            .all()
        )
        available = any(not slot_is_booked(db, slot.id) for slot in slots)
        lawyer_languages = [
            language.strip().casefold()
            for language in profile.languages.split(",")
            if language.strip()
        ]
        lawyers.append(
            {
                "id": profile.id,
                "name": profile.full_name,
                "specialization": profile.specialization,
                "experience": profile.experience_years,
                "city": profile.city,
                "languages": profile.languages,
                "consultation_fee": profile.consultation_fee,
                "biography": profile.biography,
                "is_verified": profile.is_verified,
                "is_available": available,
                "match": {
                    "specialization": True,
                    "city": bool(
                        preferred_city
                        and profile.city
                        and profile.city.casefold() == preferred_city.casefold()
                    ),
                    "language": bool(
                        preferred_language
                        and preferred_language in lawyer_languages
                    ),
                },
            }
        )

    lawyers.sort(
        key=lambda profile: (
            not profile["match"]["city"],
            not profile["match"]["language"],
            not profile["is_available"],
            -profile["experience"],
            profile["name"].casefold(),
        )
    )
    lawyers = lawyers[:MAX_RECOMMENDATIONS]

    return {
        "category": canonical_category,
        "lawyers": lawyers,
        "message": (
            None
            if lawyers
            else f"No active lawyer profiles specializing in {canonical_category} are currently listed."
        ),
        "criteria": ["specialization", "city", "preferred language", "configured availability"],
    }
