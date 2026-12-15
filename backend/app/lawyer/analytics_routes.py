from __future__ import annotations

from datetime import date
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import and_, or_, text
from sqlalchemy.orm import Session

from app.db.database import get_db
from app.lawyer import analytics
from app.lawyer.profile_routes import (
    get_historical_case_examples_for_specialization,
    get_linked_lawyer,
)
from app.models.dataset_upload import DatasetUpload
from app.models.uploaded_case_status import UploadedCaseStatus

router = APIRouter(prefix="/api/v1/lawyer", tags=["Lawyer Analytics"])


class DurationPredictionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    filing_date: date
    case_type: str | None = Field(default=None, max_length=100)
    court_type: str | None = Field(default=None, max_length=200)


class CategoryPredictionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    filing_date: date
    court_type: str | None = Field(default=None, max_length=200)


def _historical_examples(
    identity: dict,
    db: Session,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    lawyer_id = identity["lawyer_id"]
    if lawyer_id is None:
        raise HTTPException(
            status_code=409,
            detail="Save your lawyer profile to load specialization-matched historical cases.",
        )
    profile = db.execute(
        text("SELECT specialization FROM lawyers WHERE id = :lawyer_id"),
        {"lawyer_id": lawyer_id},
    ).mappings().first()
    if profile is None:
        raise HTTPException(status_code=404, detail="Lawyer profile was not found.")

    examples = get_historical_case_examples_for_specialization(
        profile["specialization"]
    )
    uploaded_rows = (
        db.query(
            UploadedCaseStatus,
            DatasetUpload.filename,
            DatasetUpload.approval_status,
        )
        .join(DatasetUpload, DatasetUpload.id == UploadedCaseStatus.dataset_id)
        .filter(
            UploadedCaseStatus.lawyer_user_id == identity["user_id"],
            DatasetUpload.validation_status == "valid",
            DatasetUpload.processing_status != "archived",
            DatasetUpload.source_type.in_(["court_cases", "historical_cases"]),
            or_(
                DatasetUpload.approval_status == "approved",
                and_(
                    DatasetUpload.approval_status == "pending",
                    DatasetUpload.uploaded_by_id == identity["user_id"],
                ),
            ),
        )
        .order_by(UploadedCaseStatus.updated_at.desc(), UploadedCaseStatus.id.desc())
        .all()
    )
    uploaded_cases = []
    seen_case_numbers = set()
    for uploaded_case, filename, approval_status in uploaded_rows:
        normalized_number = uploaded_case.case_number.strip().casefold()
        if normalized_number in seen_case_numbers:
            continue
        seen_case_numbers.add(normalized_number)
        uploaded_cases.append({
            "case_number": uploaded_case.case_number,
            "case_type": uploaded_case.case_type,
            "status": uploaded_case.status,
            "filing_date": (
                uploaded_case.filing_date.isoformat()
                if uploaded_case.filing_date
                else None
            ),
            "disposal_date": (
                uploaded_case.decision_date.isoformat()
                if uploaded_case.decision_date
                else None
            ),
            "last_hearing_date": None,
            "number_of_hearings": None,
            "court_type": uploaded_case.court_name,
            "court_level": "",
            "resolution_type": "",
            "dataset_filename": filename,
            "approval_status": approval_status,
        })
    cases = [
        *uploaded_cases,
        *[
            case
            for case in examples["cases"]
            if str(case.get("case_number") or "").strip().casefold()
            not in seen_case_numbers
        ],
    ]
    scope = (
        "specialization_matched_my_cases_historical_examples"
        if examples["match_type"] == "specialization_matched"
        else f"{examples['match_type']}_historical_context"
    )
    notice = examples["notice"]
    if uploaded_cases:
        notice += (
            " Your uploaded case records are included in these personal analytics; "
            "they are self-reported and are not independently verified."
        )
    source = {
        "available": bool(cases),
        "source": examples["source"],
        "case_count": len(cases),
        "historical_case_count": len(examples["cases"]),
        "uploaded_case_count": len(uploaded_cases),
        "pending_upload_count": sum(
            item["approval_status"] == "pending" for item in uploaded_cases
        ),
        "matched_category": examples["matched_category"],
        "matched_categories": examples["matched_categories"],
        "match_type": examples["match_type"],
        "scope": (
            f"{scope}_plus_uploaded_cases" if uploaded_cases else scope
        ),
        "notice": notice,
    }
    return cases, source


@router.get(
    "/analytics/overview",
)
def analytics_overview(
    identity: dict = Depends(get_linked_lawyer),
    db: Session = Depends(get_db),
):
    cases, source = _historical_examples(identity, db)
    return analytics.get_historical_examples_overview(cases, source)


@router.get(
    "/analytics/case-trends",
)
def analytics_case_trends(
    identity: dict = Depends(get_linked_lawyer),
    db: Session = Depends(get_db),
):
    cases, _ = _historical_examples(identity, db)
    return analytics.get_historical_examples_trends(cases)


@router.get(
    "/analytics/case-categories",
)
def analytics_case_categories(
    identity: dict = Depends(get_linked_lawyer),
    db: Session = Depends(get_db),
):
    cases, _ = _historical_examples(identity, db)
    return analytics.get_historical_examples_categories(cases)


@router.get(
    "/analytics/hearing-trends",
)
def analytics_hearing_trends(
    identity: dict = Depends(get_linked_lawyer),
    db: Session = Depends(get_db),
):
    cases, _ = _historical_examples(identity, db)
    return analytics.get_historical_examples_hearing_trends(cases)


@router.get(
    "/analytics/model-metrics",
)
def analytics_model_metrics(
    identity: dict = Depends(get_linked_lawyer),
    db: Session = Depends(get_db),
):
    from app.lawyer.ml.personal_history import personal_model_report

    _, report = personal_model_report(db, identity["user_id"])
    return report


@router.get(
    "/ml/my-case-history",
)
def personal_case_history_ml(
    identity: dict = Depends(get_linked_lawyer),
    db: Session = Depends(get_db),
):
    from app.lawyer.ml.personal_history import personal_model_report

    _, report = personal_model_report(db, identity["user_id"])
    return report


@router.post(
    "/predict/case-duration",
)
def predict_lawyer_case_duration(
    request: DurationPredictionRequest,
    identity: dict = Depends(get_linked_lawyer),
    db: Session = Depends(get_db),
):
    from app.lawyer.ml.personal_history import (
        load_lawyer_historical_examples,
        predict_personal_duration,
    )

    try:
        cases, _ = load_lawyer_historical_examples(db, identity["user_id"])
        return predict_personal_duration(
            cases,
            request.model_dump(exclude_none=True),
        )
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@router.post(
    "/predict/case-category",
)
def predict_lawyer_case_category(
    request: CategoryPredictionRequest,
    identity: dict = Depends(get_linked_lawyer),
    db: Session = Depends(get_db),
):
    from app.lawyer.ml.personal_history import (
        load_lawyer_historical_examples,
        predict_personal_category,
    )

    try:
        cases, _ = load_lawyer_historical_examples(db, identity["user_id"])
        return predict_personal_category(
            cases,
            request.model_dump(exclude_none=True),
        )
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@router.get(
    "/ranking",
    dependencies=[Depends(get_linked_lawyer)],
)
def rank_lawyers(
    specialization: str | None = Query(default=None, max_length=100),
    location: str | None = Query(default=None, max_length=100),
    db: Session = Depends(get_db),
):
    requested_specialization = (specialization or "").strip().casefold()
    requested_location = (location or "").strip().casefold()
    if not requested_specialization and not requested_location:
        raise HTTPException(
            status_code=400,
            detail="Provide a specialization, a location, or both to rank lawyers.",
        )

    rows = db.execute(
        text("""
            SELECT id, name, specialization, location, is_demo
            FROM lawyers
            WHERE is_active = 1
        """)
    ).mappings().all()
    if not rows:
        return {
            "count": 0,
            "weights": {},
            "lawyers": [],
            "limitations": [
                "No active lawyer profiles are available for ranking."
            ],
        }

    specialization_weight = 70 if requested_specialization and requested_location else (
        100 if requested_specialization else 0
    )
    location_weight = 30 if requested_specialization and requested_location else (
        100 if requested_location else 0
    )
    results: list[dict[str, Any]] = []
    for row in rows:
        score = 0.0
        reasons: list[str] = []
        if requested_specialization:
            matches = (
                (row["specialization"] or "").strip().casefold()
                == requested_specialization
            )
            if matches:
                score += specialization_weight
                reasons.append(f"Specialization match (+{specialization_weight})")
            else:
                reasons.append("Specialization does not match")
        if requested_location:
            matches = (
                (row["location"] or "").strip().casefold() == requested_location
            )
            if matches:
                score += location_weight
                reasons.append(f"Location match (+{location_weight})")
            else:
                reasons.append("Location does not match")
        results.append(
            {
                "lawyer_id": int(row["id"]),
                "name": row["name"],
                "specialization": row["specialization"],
                "location": row["location"],
                "score": round(score, 2),
                "reasons": reasons,
                "is_demo_profile": bool(row["is_demo"]),
            }
        )
    results.sort(key=lambda item: (-item["score"], item["name"].casefold()))
    return {
        "count": len(results),
        "weights": {
            "specialization": specialization_weight,
            "location": location_weight,
            "verified_experience": 0,
            "relevant_case_history": 0,
        },
        "lawyers": results[:20],
        "limitations": [
            "Experience is not scored because the database has no verification status; reported profile experience is not verified.",
            "Relevant case history is not scored because the historical dataset has no lawyer IDs and no reliable case-to-lawyer links.",
            "Imported profile status is included in results; it is not evidence of advocate credentials.",
        ],
    }
