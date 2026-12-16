import re
from decimal import Decimal
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.security import HTTPAuthorizationCredentials
from pydantic import BaseModel, Field
from sqlalchemy import inspect, text
from sqlalchemy.exc import NoSuchTableError
from sqlalchemy.orm import Session

from app.db.database import get_db
from app.lawyer.photo_utils import get_photo_attribution
from app.models.auth_user import AuthUser
from app.user.legal_language_support import (
    SUPPORTED_LANGUAGES,
    contains_language_script,
    translate_legal_question_to_english,
)
from app.user.legal_query_classifier import (
    SUPPORTED_CATEGORIES,
    classify_question,
)
from app.user.legal_query_routes import (
    _decode_user_identity,
    bearer_scheme,
)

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
    "General": (
        "general",
        "general law",
        "notary",
        "notary services",
        "document preparation",
        "legal documentation",
    ),
}
CANONICAL_CATEGORIES = {category.casefold(): category for category in SUPPORTED_CATEGORIES}
MAX_RECOMMENDATIONS = 5
PRIORITY_WEIGHTS = {
    "task_relevance": 30,
    "specialization": 20,
    "relevant_experience": 15,
    "budget": 10,
    "availability": 10,
    "location": 10,
    "language": 5,
}
LEGACY_PRIORITY_WEIGHTS = {
    "specialization": 40,
    "location": 20,
    "language": 15,
    "budget": 15,
    "experience": 10,
    "verification": 10,
    "availability": 5,
}
EXPERIENCE_TARGETS = {"simple": 3, "moderate": 8, "complex": 15}
JUNIOR_PRACTICE_LEVELS = {"junior", "intern"}
JUNIOR_SUPPORTED_TASKS = {
    "notary_registration_support",
    "rental_agreement_drafting",
    "affidavit_drafting",
    "legal_notice_drafting",
    "document_review",
}
BUDGET_EXPERIENCE_BANDS = {
    Decimal("500"): (1, 3),
    Decimal("750"): (4, 6),
    Decimal("1000"): (7, 10),
    Decimal("1250"): (11, 13),
    Decimal("1500"): (14, 16),
    Decimal("1750"): (17, 19),
    Decimal("2000"): (20, 22),
    Decimal("2250"): (23, 25),
}
TASK_ALLOWED_CATEGORIES = {
    "family_property_rights": {"Family Law", "Property Law"},
    "notary_registration_support": {"General"},
}
NOTARY_APPLICATION_REQUEST = re.compile(
    r"\b(?:notary|notarial)\s+(?:registration|application|licen[cs]e|renewal)\b|"
    r"\b(?:register|apply)\s+(?:as\s+a\s+)?notary\b",
    re.I,
)
TASK_PATTERNS = (
    ("notary_registration_support", NOTARY_APPLICATION_REQUEST, "General"),
    ("family_property_rights", re.compile(
        r"\b(?:family|ancestral|inherited|inheritance|partition)\b.{0,60}\b(?:property|asset|share|ownership|self[- ]acquired)\b|"
        r"\b(?:property|asset|share|ownership)\b.{0,60}\b(?:ancestral|self[- ]acquired|inheritance|partition|family)\b",
        re.I,
    ), "Property Law"),
    ("rental_agreement_drafting", re.compile(
        r"\b(?:rent(?:al)?|lease)\s+(?:agreement|contract)\b|\b(?:draft|prepare)\b.{0,30}\b(?:rent|lease)\b",
        re.I,
    ), "Property Law"),
    ("affidavit_drafting", re.compile(
        r"\baffidavit\b(?:.{0,30}\b(?:draft|prepare|write)\b)?|\b(?:draft|prepare|write)\b.{0,30}\baffidavit\b",
        re.I,
    ), "General"),
    ("legal_notice_drafting", re.compile(
        r"\blegal\s+notice\b|\bnotice\b.{0,20}\b(?:draft|prepare|send)\b",
        re.I,
    ), "General"),
    ("document_review", re.compile(
        r"\b(?:review|check|examine)\b.{0,50}\b(?:document|agreement|contract|paperwork)\b|\b(?:document|agreement|contract)\b.{0,30}\breview\b",
        re.I,
    ), "General"),
    ("property_dispute", re.compile(
        r"\b(?:property|land|real\s+estate)\b.{0,40}\b(?:dispute|claim|ownership|boundary|possession)\b|\b(?:dispute|claim)\b.{0,30}\b(?:property|land)\b",
        re.I,
    ), "Property Law"),
    ("employment_complaint", re.compile(
        r"\b(?:employment|workplace|labou?r)\b.{0,50}\b(?:complaint|grievance|unpaid|termination|harassment|wages?)\b|\b(?:complaint|grievance)\b.{0,30}\b(?:employer|workplace|employment)\b",
        re.I,
    ), "Employment Law"),
    ("consumer_complaint", re.compile(
        r"\bconsumer\b.{0,40}\b(?:complaint|refund|defect|service|billing)\b|\b(?:complaint|refund)\b.{0,30}\bconsumer\b",
        re.I,
    ), "Consumer Rights"),
)
COMPLEXITY_ESCALATORS = re.compile(
    r"\b(?:appeal|multiple\s+parties|several\s+parties|injunction|ongoing\s+trial|"
    r"court\s+hearing|criminal\s+charge|urgent\s+court|large\s+claim|"
    r"cross[- ]border|complex|complicated)\b",
    re.I,
)
SIMPLE_TASK_MARKERS = re.compile(
    r"\b(?:simple|routine|standard|straightforward|basic)\b",
    re.I,
)
NOTARIZATION_REQUEST = re.compile(
    r"\b(?:notari[sz](?:e|ed|ing|ation)|notary(?:\s+public|\s+services?)|"
    r"notarial\s+(?:act|service)|(?:need|find|book|hire)\s+(?:a\s+)?notary)\b",
    re.I,
)


class LawyerRecommendationRequest(BaseModel):
    category: str | None = Field(default=None, min_length=1, max_length=50)
    category_confirmed: bool = False
    question: str = Field(default="", max_length=5000)
    language: str | None = Field(default=None, min_length=1, max_length=50)
    location: str | None = Field(default=None, min_length=1, max_length=150)
    consultation_budget: Decimal | None = Field(
        default=None,
        ge=0,
        max_digits=10,
        decimal_places=2,
    )


def get_current_public_user_id(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> int:
    if credentials is None:
        raise HTTPException(
            status_code=401,
            detail="Authentication required.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    user_id, account_source, role = _decode_user_identity(credentials)
    if role != "public_user":
        raise HTTPException(
            status_code=403,
            detail="Only public users can access lawyer recommendations.",
        )
    if account_source == "users":
        active_user = db.execute(
            text("""
                SELECT id FROM users
                WHERE id = :user_id
                  AND role = 'public_user'
                  AND is_active = 1
            """),
            {"user_id": user_id},
        ).first()
    else:
        auth_user = db.get(AuthUser, user_id)
        active_user = (
            auth_user
            if auth_user is not None
            and auth_user.is_active
            and auth_user.role == "public_user"
            else None
        )
    if active_user is None:
        raise HTTPException(
            status_code=401,
            detail="User not found or inactive.",
        )
    return user_id


def _normalize(value: Any) -> str:
    return " ".join(str(value or "").casefold().split())


def _normalize_specialization(value: Any) -> str:
    return _normalize(re.sub(r"[_-]+", " ", str(value or "")))


def _specialization_values(value: Any) -> set[str]:
    return {
        _normalize_specialization(item)
        for item in re.split(r"[,;/|&]", str(value or ""))
        if _normalize_specialization(item)
    }


def _contains_requested_value(question: str, value: str) -> bool:
    normalized_question = _normalize(question)
    normalized_value = _normalize(value)
    if not normalized_question or not normalized_value:
        return False
    pattern = rf"(?<!\w){re.escape(normalized_value)}(?!\w)"
    return re.search(pattern, normalized_question) is not None


def _extract_task(question: str) -> tuple[str | None, str | None]:
    matches = [
        (task_name, required_expertise)
        for task_name, pattern, required_expertise in TASK_PATTERNS
        if pattern.search(question)
    ]
    if not matches:
        return None, None
    if len(matches) == 1:
        return matches[0]
    if all(task == "property_dispute" or task == "family_property_rights" for task, _ in matches):
        return "family_property_rights", "Property Law"
    return None, None


def _classify_complexity(task: str, question: str) -> str:
    if COMPLEXITY_ESCALATORS.search(question):
        return "complex"
    if SIMPLE_TASK_MARKERS.search(question):
        return "simple"
    if task in {
        "notary_registration_support",
        "rental_agreement_drafting",
        "affidavit_drafting",
        "legal_notice_drafting",
        "document_review",
    }:
        return "simple"
    if task == "family_property_rights":
        return "moderate"
    return "moderate"


def _extract_budget(question: str) -> Decimal | None:
    amount = re.search(
        r"\b(?:budget|under|below|within|up\s+to|maximum|max|not\s+more\s+than)"
        r"\D{0,16}(?:₹|rs\.?|inr)?\s*([\d,]+(?:\.\d{1,2})?)",
        question,
        re.I,
    )
    if amount is None:
        amount = re.search(
            r"(?:₹|rs\.?|inr)\s*([\d,]+(?:\.\d{1,2})?).{0,24}\b(?:budget|maximum|max)\b",
            question,
            re.I,
        )
    if amount is None:
        return None
    try:
        return Decimal(amount.group(1).replace(",", ""))
    except ArithmeticError:
        return None


async def _understand_query(
    question: str,
    language: str | None,
) -> dict[str, Any]:
    if not question.strip():
        return {
            "category_classification": None,
            "task": None,
            "required_expertise": None,
            "complexity": None,
            "notarization_requested": False,
            "parsed_budget": None,
        }
    classifier_question = question
    if (
        language in SUPPORTED_LANGUAGES
        and language != "English"
        and contains_language_script(question, language)
    ):
        classifier_question = await translate_legal_question_to_english(
            question,
            language,
        )
    classification = classify_question(classifier_question)
    task, required_expertise = _extract_task(classifier_question)
    if task == "notary_registration_support":
        required_expertise = "General"
    elif required_expertise == "General":
        required_expertise = classification["predicted_category"]
    return {
        "category_classification": classification,
        "task": task,
        "required_expertise": required_expertise,
        "complexity": (
            _classify_complexity(task, classifier_question) if task else None
        ),
        "notarization_requested": bool(
            NOTARIZATION_REQUEST.search(classifier_question)
        ) and not bool(
            NOTARY_APPLICATION_REQUEST.search(classifier_question)
        ),
        "parsed_budget": _extract_budget(classifier_question),
    }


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


def _status_is_false(value: Any) -> bool:
    if isinstance(value, bool):
        return not value
    if isinstance(value, int):
        return value == 0
    return _normalize(value) in {"false", "no", "not verified", "unavailable"}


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
        "not available": 0.0,
        "not accepting requests": 0.0,
        "not accepting clients": 0.0,
        "closed": 0.0,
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
    active_weights = [LEGACY_PRIORITY_WEIGHTS["specialization"]]
    if requested_locations and has_location:
        active_weights.append(LEGACY_PRIORITY_WEIGHTS["location"])
    if requested_languages and has_language:
        active_weights.append(LEGACY_PRIORITY_WEIGHTS["language"])
    if has_budget:
        active_weights.append(LEGACY_PRIORITY_WEIGHTS["budget"])
    if has_experience:
        active_weights.append(LEGACY_PRIORITY_WEIGHTS["experience"])
    if has_verification:
        active_weights.append(LEGACY_PRIORITY_WEIGHTS["verification"])
    if has_availability:
        active_weights.append(LEGACY_PRIORITY_WEIGHTS["availability"])
    maximum_experience = max(
        (float(row.get("experience") or 0) for row in candidates),
        default=0,
    )
    denominator = sum(active_weights)

    ranked = []
    for row in candidates:
        points = LEGACY_PRIORITY_WEIGHTS["specialization"]
        reasons = [f"Specialization matches {category}"]

        if requested_locations and has_location:
            if _normalize(row.get("location")) in requested_locations:
                points += LEGACY_PRIORITY_WEIGHTS["location"]
                reasons.append(f"Location matches {row['location']}")
            else:
                reasons.append("Location preference not matched")

        if requested_languages and has_language:
            matched_languages = (
                _language_values(row.get("languages")) & requested_languages
            )
            if matched_languages:
                points += LEGACY_PRIORITY_WEIGHTS["language"]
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
                    points += LEGACY_PRIORITY_WEIGHTS["budget"]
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
                LEGACY_PRIORITY_WEIGHTS["experience"]
                * experience
                / maximum_experience
            )
            reasons.append(f"{row['experience']} years of listed experience")

        if has_verification:
            if _status_is_true(row.get("is_verified")):
                points += LEGACY_PRIORITY_WEIGHTS["verification"]
                reasons.append("Profile is verified")
            elif row.get("is_verified") is None:
                reasons.append("Verification not listed")
            else:
                reasons.append("Profile is not verified")

        availability = _availability_value(row)
        if has_availability:
            availability_score = _availability_score(row)
            if availability_score is not None:
                points += LEGACY_PRIORITY_WEIGHTS["availability"] * availability_score
                if availability_score == 1:
                    reasons.append("Currently available")
                elif availability_score > 0:
                    reasons.append(f"Availability: {row.get('availability')}")
                else:
                    reasons.append("Currently unavailable")
            else:
                reasons.append("Availability not listed")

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


def _is_recommendation_eligible(
    row: dict[str, Any],
    available_fields: set[str],
) -> bool:
    if "is_active" in available_fields and not _status_is_true(row.get("is_active")):
        return False
    if (
        "is_demo" in available_fields
        and _status_is_true(row.get("is_demo"))
        and not row.get("source_lawyer_id")
    ):
        return False
    if row.get("auth_user_id") is not None:
        if "auth_is_active" in available_fields and not _status_is_true(
            row.get("auth_is_active")
        ):
            return False
        if "auth_role" in available_fields and _normalize(row.get("auth_role")) != "lawyer":
            return False
    return True


def _rank_task_aware_lawyers(
    rows: list[dict[str, Any]],
    *,
    category: str,
    task: str,
    complexity: str,
    question: str,
    language: str | None,
    location: str | None,
    consultation_budget: Decimal | None,
    available_fields: set[str],
) -> list[dict[str, Any]]:
    aliases = {
        _normalize_specialization(value)
        for value in CATEGORY_SPECIALIZATIONS[category]
    }
    candidates = [
        row
        for row in rows
        if _is_recommendation_eligible(row, available_fields)
        and bool(_specialization_values(row.get("specialization")) & aliases)
    ]

    def eligible_for_task(row: dict[str, Any]) -> bool:
        practice_level = _normalize(row.get("practice_level") or "licensed")
        if practice_level == "licensed":
            return True
        return (
            practice_level in JUNIOR_PRACTICE_LEVELS
            and task in JUNIOR_SUPPORTED_TASKS
            and complexity == "simple"
            and bool(str(row.get("supervisor_name") or "").strip())
        )

    candidates = [row for row in candidates if eligible_for_task(row)]
    budget_experience_range = (
        BUDGET_EXPERIENCE_BANDS.get(Decimal(str(consultation_budget)))
        if consultation_budget is not None
        else None
    )
    if budget_experience_range:
        min_years, max_years = budget_experience_range

        def experience_in_budget_band(row: dict[str, Any]) -> bool:
            if _normalize(row.get("practice_level")) in JUNIOR_PRACTICE_LEVELS:
                return True
            years_value = row.get("task_relevant_experience")
            if years_value is None:
                years_value = row.get("experience")
            if years_value is None:
                return False
            years = float(years_value)
            return min_years <= years <= max_years

        candidates = [
            row for row in candidates if experience_in_budget_band(row)
        ]
    requested_locations = {
        _normalize(row.get("location"))
        for row in candidates
        if row.get("location")
        and _contains_requested_value(question, str(row["location"]))
    } or ({_normalize(location)} - {""})
    requested_languages = {
        _normalize(value)
        for value in SUPPORTED_LANGUAGES
        if _contains_requested_value(question, value)
    } or ({_normalize(language)} - {""})
    has_task_experience = "task_relevant_experience" in available_fields
    has_listed_experience = "experience" in available_fields
    has_task_services = bool(
        {"legal_services", "practice_areas"} & available_fields
    )
    has_availability = bool(
        {"is_available", "availability"} & available_fields
    )
    has_budget = consultation_budget is not None and (
        "consultation_fee" in available_fields
    )
    has_location = bool(requested_locations) and "location" in available_fields
    has_language = bool(requested_languages) and "languages" in available_fields

    weights = {"specialization": PRIORITY_WEIGHTS["specialization"]}
    if has_task_services:
        weights["task_relevance"] = PRIORITY_WEIGHTS["task_relevance"]
    if has_task_experience or has_listed_experience:
        weights["relevant_experience"] = PRIORITY_WEIGHTS["relevant_experience"]
    if has_budget:
        weights["budget"] = PRIORITY_WEIGHTS["budget"]
    if has_availability:
        weights["availability"] = PRIORITY_WEIGHTS["availability"]
    if has_location:
        weights["location"] = PRIORITY_WEIGHTS["location"]
    if has_language:
        weights["language"] = PRIORITY_WEIGHTS["language"]
    target_experience = EXPERIENCE_TARGETS[complexity]

    ranked = []
    for row in candidates:
        availability = _availability_score(row)
        if availability == 0:
            continue

        factors = {"specialization": 100.0}
        reasons = [f"Specialization matches {category}"]
        practice_level = _normalize(row.get("practice_level") or "licensed")
        if practice_level in JUNIOR_PRACTICE_LEVELS:
            reasons.append(
                "Junior/intern profile is suggested for supervised simple-task support only"
            )
            reasons.append(
                f"Self-reported supervisor: {row['supervisor_name']}"
            )
        if (
            budget_experience_range
            and practice_level not in JUNIOR_PRACTICE_LEVELS
        ):
            reasons.append(
                "Listed experience matches the selected budget band: "
                f"{budget_experience_range[0]}–"
                f"{budget_experience_range[1]} years"
            )
        if has_task_services:
            service_value = row.get("legal_services") or row.get("practice_areas")
            if service_value:
                service_values = {
                    _normalize(value)
                    for value in re.split(r"[,;/|]", str(service_value))
                    if _normalize(value)
                }
                task_value = _normalize(task.replace("_", " "))
                task_aliases = {
                    task_value,
                    task_value.replace(" drafting", ""),
                    task_value.replace(" complaint", ""),
                }
                factors["task_relevance"] = (
                    100.0 if service_values & task_aliases else 0.0
                )
                reasons.append(
                    f"Task-specific service matches {task.replace('_', ' ')}"
                    if factors["task_relevance"] == 100
                    else f"Task-specific service not listed for {task.replace('_', ' ')}"
                )
            else:
                reasons.append("Task-specific services not listed")
        if has_task_experience or has_listed_experience:
            years_value = row.get("task_relevant_experience")
            experience_basis = "task-relevant experience"
            if years_value is None and has_listed_experience:
                years_value = row.get("experience")
                experience_basis = "total listed experience (not task-specific)"
            if years_value is not None:
                years = float(years_value)
                factors["relevant_experience"] = max(
                    0.0,
                    100.0 - abs(years - target_experience) * 8.0,
                )
                reasons.append(
                    f"{experience_basis.title()} fit for a {complexity} task: "
                    f"{years_value} listed years "
                    f"(reference point {target_experience} years)"
                )
        if has_budget:
            fee_value = row.get("consultation_fee")
            if fee_value is not None:
                fee = Decimal(str(fee_value))
                factors["budget"] = (
                    100.0 if fee <= consultation_budget else 0.0
                )
                reasons.append(
                    "Consultation fee fits the stated budget"
                    if fee <= consultation_budget
                    else "Consultation fee exceeds the stated budget"
                )
        if has_availability and availability is not None:
            factors["availability"] = (availability or 0.0) * 100
            reasons.append(
                "Currently available"
                if availability == 1
                else f"Availability: {row.get('availability') or 'not listed'}"
            )
        if has_location and row.get("location"):
            matches_location = _normalize(row.get("location")) in requested_locations
            factors["location"] = 100.0 if matches_location else 0.0
            reasons.append(
                f"Location matches {row.get('location')}"
                if matches_location
                else "Location preference not matched"
            )
        if has_language and row.get("languages"):
            matches = _language_values(row.get("languages")) & requested_languages
            factors["language"] = 100.0 if matches else 0.0
            reasons.append(
                "Speaks preferred language: " + ", ".join(sorted(matches))
                if matches
                else "Preferred language not listed"
            )

        active_weights = {
            factor: weight for factor, weight in weights.items()
            if factor in factors
        }
        active_denominator = sum(active_weights.values())
        score = sum(
            factors[factor] * weight
            for factor, weight in active_weights.items()
        ) / active_denominator
        ranked.append({
            **row,
            "is_available": _availability_value(row),
            "priority_score": round(score, 2),
            "score_breakdown": {
                factor: {
                    "score": round(factors[factor], 2),
                    "weight": weight,
                }
                for factor, weight in active_weights.items()
            },
            "matching_reasons": reasons,
        })

    def budget_sort_key(lawyer: dict[str, Any]) -> tuple[float, float]:
        fee = lawyer.get("consultation_fee")
        if not has_budget:
            affordability_order = 0
        elif fee is None:
            affordability_order = 2
        else:
            affordability_order = (
                0 if Decimal(str(fee)) <= consultation_budget else 1
            )

        return (float(affordability_order), 0.0)

    ranked.sort(
        key=lambda lawyer: (
            *budget_sort_key(lawyer),
            0
            if (
                complexity == "simple"
                and task in JUNIOR_SUPPORTED_TASKS
                and _normalize(lawyer.get("practice_level")) in JUNIOR_PRACTICE_LEVELS
            )
            else 1,
            -lawyer["priority_score"],
            str(lawyer.get("name") or "").casefold(),
            int(lawyer["id"]),
        )
    )
    return ranked[:MAX_RECOMMENDATIONS]


async def _build_recommendations(
    data: LawyerRecommendationRequest,
    db: Session,
):
    understanding = await _understand_query(data.question, data.language)
    classification = understanding["category_classification"]
    requested_category = data.category or (
        classification["predicted_category"] if classification else None
    )
    canonical_category = (
        CANONICAL_CATEGORIES.get(requested_category.strip().casefold())
        if requested_category
        else None
    )
    if canonical_category is None:
        if data.category:
            raise HTTPException(
                status_code=422,
                detail="Category must be one of the supported legal categories.",
            )
        canonical_category = (
            classification["predicted_category"] if classification else None
        )
    if canonical_category is None:
        return {
            "category": None,
            "lawyers": [],
            "message": "Describe the legal task so its category and suitable service can be identified.",
            "needs_clarification": True,
            "clarification": "What specific legal task do you need help with?",
            "task": None,
            "required_expertise": None,
            "complexity": None,
            "classification": classification,
            "ranking_weights": PRIORITY_WEIGHTS,
        }

    parsed_budget = (
        data.consultation_budget
        if data.consultation_budget is not None
        else understanding["parsed_budget"]
    )
    task = understanding["task"]
    complexity = understanding["complexity"]
    if understanding["notarization_requested"]:
        return {
            "category": canonical_category,
            "lawyers": [],
            "message": (
                "Notarization is a separate authorized service. The directory "
                "does not contain verified notary-authority records, so no "
                "notarization provider can be recommended."
            ),
            "needs_clarification": True,
            "clarification": (
                "Do you need document drafting/review from a lawyer, "
                "notarization from an authorized notary, or both?"
            ),
            "task": task,
            "required_expertise": understanding["required_expertise"],
            "complexity": complexity,
            "classification": classification,
            "ranking_weights": PRIORITY_WEIGHTS,
        }
    if (
        task
        and understanding["required_expertise"]
        and understanding["required_expertise"] != canonical_category
        and canonical_category not in TASK_ALLOWED_CATEGORIES.get(task, set())
    ):
        clarification = (
            f"The task appears to require {understanding['required_expertise']}, "
            f"but the selected category is {canonical_category}. Please clarify "
            "which category best describes your request."
        )
        return {
            "category": canonical_category,
            "lawyers": [],
            "message": clarification,
            "needs_clarification": True,
            "clarification": clarification,
            "task": task,
            "required_expertise": understanding["required_expertise"],
            "complexity": complexity,
            "classification": classification,
            "ranking_weights": PRIORITY_WEIGHTS,
        }
    if classification and classification["is_uncertain"] and not data.category_confirmed:
        clarification = (
            "The legal category prediction is uncertain. Please confirm the category "
            "or clarify the legal task before viewing recommendations."
        )
        return {
            "category": canonical_category,
            "lawyers": [],
            "message": clarification,
            "needs_clarification": True,
            "clarification": clarification,
            "task": task or "category_match",
            "required_expertise": understanding["required_expertise"],
            "complexity": complexity,
            "classification": classification,
            "ranking_weights": PRIORITY_WEIGHTS,
        }
    if task is None:
        task = "category_match"
        complexity = "moderate"

    inspector = inspect(db.get_bind())

    def table_columns(table: str) -> set[str]:
        try:
            return {column["name"] for column in inspector.get_columns(table)}
        except NoSuchTableError:
            return set()

    columns = table_columns("lawyers")
    auth_columns = table_columns("auth_users")
    profile_columns = table_columns("lawyer_profiles")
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
        "languages": ("lawyer", "languages"),
        "is_available": ("lawyer", "is_available"),
        "availability": ("lawyer", "availability"),
        "profile_photo_filename": ("lawyer", "profile_photo_filename"),
        "consultation_fee": ("lawyer", "consultation_fee"),
        "description": ("lawyer", "description"),
        "is_demo": ("lawyer", "is_demo"),
        "is_sample_data": ("lawyer", "is_demo"),
        "source_lawyer_id": ("lawyer", "source_lawyer_id"),
        "auth_user_id": ("lawyer", "auth_user_id"),
        "qualification_verified": ("lawyer", "qualification_verified"),
        "legal_authorization_verified": ("lawyer", "legal_authorization_verified"),
        "task_relevant_experience": ("lawyer", "task_relevant_experience"),
        "legal_services": ("lawyer", "legal_services"),
        "practice_areas": ("lawyer", "practice_areas"),
        "practice_level": ("lawyer", "practice_level"),
        "supervisor_name": ("lawyer", "supervisor_name"),
    }
    profile_join = (
        "auth_user_id" in columns
        and {"id", "role", "is_active"} <= auth_columns
        and {"user_id", "is_active", "is_verified"} <= profile_columns
    )
    if profile_join:
        optional_columns["is_verified"] = ("profile", "is_verified")
        for field in ("qualification_verified", "legal_authorization_verified"):
            if field in profile_columns:
                optional_columns[field] = ("profile", field)
    elif "is_verified" in columns:
        optional_columns["is_verified"] = ("lawyer", "is_verified")

    select_columns = [
        "lawyer.id AS id",
        f"lawyer.{name_column} AS name",
        "lawyer.specialization",
        f"lawyer.{experience_column} AS experience",
        f"lawyer.{location_column} AS location",
        "lawyer.is_active AS is_active"
        if "is_active" in columns
        else "NULL AS is_active",
        "lawyer.auth_user_id AS auth_user_id"
        if "auth_user_id" in columns
        else "NULL AS auth_user_id",
    ]
    for alias, (table, column) in optional_columns.items():
        table_fields = {
            "lawyer": columns,
            "profile": profile_columns,
        }[table]
        table_alias = {"lawyer": "lawyer", "profile": "profile"}[table]
        select_columns.append(
            f"{table_alias}.{column} AS {alias}"
            if column in table_fields
            else f"NULL AS {alias}"
        )
    select_columns.extend([
        "auth_user.is_active AS auth_is_active"
        if "is_active" in auth_columns
        else "NULL AS auth_is_active",
        "auth_user.role AS auth_role"
        if "role" in auth_columns
        else "NULL AS auth_role",
    ])
    joins = []
    if "auth_user_id" in columns and "id" in auth_columns:
        joins.append(
            "LEFT JOIN auth_users AS auth_user "
            "ON auth_user.id = lawyer.auth_user_id"
        )
    if profile_join:
        joins.append(
            "LEFT JOIN lawyer_profiles AS profile "
            "ON profile.user_id = auth_user.id AND profile.is_active = 1"
        )
    where_clauses = ["lawyer.is_active = 1"] if "is_active" in columns else []
    if "is_demo" in columns:
        if "source_lawyer_id" in columns:
            where_clauses.append(
                "(COALESCE(lawyer.is_demo, 0) = 0 "
                "OR lawyer.source_lawyer_id IS NOT NULL)"
            )
        else:
            where_clauses.append("COALESCE(lawyer.is_demo, 1) = 0")
    where_sql = (
        f"WHERE {' AND '.join(where_clauses)}"
        if where_clauses
        else ""
    )
    rows = db.execute(
        text(f"""
            SELECT {', '.join(select_columns)}
            FROM lawyers AS lawyer
            {' '.join(joins)}
            {where_sql}
        """)
    ).mappings().all()
    available_fields = {"location", "experience"}
    for alias, (table, column) in optional_columns.items():
        table_fields = columns if table == "lawyer" else profile_columns
        if column in table_fields:
            available_fields.add(alias)
    if "is_active" in columns:
        available_fields.add("is_active")
    if "is_active" in auth_columns:
        available_fields.add("auth_is_active")
    if "role" in auth_columns:
        available_fields.add("auth_role")
    eligible_rows = [
        dict(row)
        for row in rows
        if _is_recommendation_eligible(dict(row), available_fields)
    ]
    ranked = _rank_task_aware_lawyers(
        eligible_rows,
        category=canonical_category,
        task=task,
        complexity=complexity,
        question=data.question,
        language=data.language,
        location=data.location,
        consultation_budget=parsed_budget,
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
            "is_qualification_verified": (
                _status_is_true(row.get("qualification_verified"))
                if row.get("qualification_verified") is not None
                else None
            ),
            "is_legal_authorization_verified": (
                _status_is_true(row.get("legal_authorization_verified"))
                if row.get("legal_authorization_verified") is not None
                else None
            ),
            "practice_level": _normalize(
                row.get("practice_level") or "licensed"
            ),
            "supervisor_name": row.get("supervisor_name"),
            "requires_supervision": (
                _normalize(row.get("practice_level")) in JUNIOR_PRACTICE_LEVELS
            ),
            "is_available": row.get("is_available"),
            "availability": row.get("availability"),
            "photo_url": (
                f"/api/v1/lawyers/{row['id']}/photo"
                if row.get("profile_photo_filename")
                else None
            ),
            "photo_attribution": get_photo_attribution(
                row.get("profile_photo_filename")
            ),
            "priority_score": row["priority_score"],
            "score_breakdown": row["score_breakdown"],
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
    if lawyers and parsed_budget is not None:
        budget = Decimal(str(parsed_budget))
        if not any(
            lawyer["consultation_fee"] is not None
            and Decimal(str(lawyer["consultation_fee"])) <= budget
            for lawyer in lawyers
        ):
            messages.append(
                f"No listed {canonical_category} profile fits within ₹{budget.normalize():f}; "
                "showing relevant profiles with their fees."
            )
    budget_experience_range = (
        BUDGET_EXPERIENCE_BANDS.get(Decimal(str(parsed_budget)))
        if parsed_budget is not None
        else None
    )
    empty_message = (
        f"No {canonical_category} lawyer profiles with "
        f"{budget_experience_range[0]}–{budget_experience_range[1]} years "
        f"of listed experience are currently available for the selected "
        f"₹{Decimal(str(parsed_budget)).normalize():f} budget."
        if budget_experience_range
        else (
            f"No matching {canonical_category} lawyer profiles are currently listed."
        )
    )
    return {
        "category": canonical_category,
        "lawyers": lawyers,
        "budget_experience_range": (
            {
                "min_years": budget_experience_range[0],
                "max_years": budget_experience_range[1],
            }
            if budget_experience_range
            else None
        ),
        "task": task,
        "required_expertise": understanding["required_expertise"],
        "complexity": complexity,
        "classification": classification,
        "needs_clarification": False,
        "clarification": None,
        "eligibility_notice": (
            "These profiles match the selected legal category, but the "
            "system cannot independently verify professional qualifications "
            "or legal authorization from the current database. Please check "
            "credentials directly before engaging a lawyer."
            if lawyers and (
                not {
                    "qualification_verified",
                    "legal_authorization_verified",
                } <= available_fields
            )
            else (
                None
                if lawyers
                else (
                    "No active lawyer profiles match this category."
                )
            )
        ),
        "junior_suggestion_notice": (
            (
                "Junior and intern profiles are shown only for simple paperwork support. "
                "Their supervisor details are self-reported; verify credentials and "
                "supervision directly. These profiles are not authorized for independent "
                "legal representation or notarization."
                if any(lawyer["requires_supervision"] for lawyer in lawyers)
                else (
                    "No eligible junior or intern profile with a listed supervisor is "
                    "available for this simple task. A lawyer account can create a "
                    "profile from My Professional Profile; the supervisor details are "
                    "self-reported and require independent verification."
                )
            )
            if task in JUNIOR_SUPPORTED_TASKS and complexity == "simple"
            else None
        ),
        "ranking_weights": PRIORITY_WEIGHTS,
        "message": "; ".join(messages) if messages else (
            None
            if lawyers
            else empty_message
        ),
    }


@router.post("/recommendations")
async def get_lawyer_recommendations(
    data: LawyerRecommendationRequest,
    _user_id: int = Depends(get_current_public_user_id),
    db: Session = Depends(get_db),
):
    if _user_id < 1:
        raise HTTPException(status_code=401, detail="Invalid or expired token.")
    return await _build_recommendations(data, db)


@router.get("/recommendations")
async def get_lawyer_recommendations_legacy(
    category: str | None = Query(default=None, min_length=1, max_length=50),
    category_confirmed: bool = False,
    language: str | None = Query(default=None, min_length=1, max_length=50),
    location: str | None = Query(default=None, min_length=1, max_length=150),
    question: str = Query(default="", max_length=5000),
    consultation_budget: Decimal | None = Query(default=None, ge=0),
    _user_id: int = Depends(get_current_public_user_id),
    db: Session = Depends(get_db),
):
    if _user_id < 1:
        raise HTTPException(status_code=401, detail="Invalid or expired token.")
    return await _build_recommendations(
        LawyerRecommendationRequest(
            category=category,
            category_confirmed=category_confirmed,
            question=question,
            language=language,
            location=location,
            consultation_budget=consultation_budget,
        ),
        db,
    )
