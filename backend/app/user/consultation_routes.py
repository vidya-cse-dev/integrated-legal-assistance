
from datetime import datetime
from typing import Literal

import jwt
from fastapi import APIRouter, Depends, HTTPException
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import inspect, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db.database import get_db
from app.user.auth_routes import (
    JWT_ALGORITHM,
    get_jwt_secret,
    is_active_public_user,
)
from app.lawyer.profile_routes import get_linked_lawyer
from app.models.dataset_upload import DatasetUpload
from app.models.lawyer_feedback import LawyerFeedback
from app.models.uploaded_case_status import UploadedCaseStatus

router = APIRouter(prefix="/api/v1", tags=["Consultations"])
bearer_scheme = HTTPBearer()


class ConsultationRequest(BaseModel):
    lawyer_id: int | None = Field(default=None, gt=0)
    subject: str = Field(min_length=1, max_length=200)
    description: str = Field(min_length=1)
    contact_name: str = Field(min_length=2, max_length=150)
    contact_email: EmailStr
    contact_phone: str = Field(min_length=7, max_length=50)
    requested_date: datetime


class ConsultationStatusUpdate(BaseModel):
    status: Literal["Accepted", "Rejected", "Completed"]


class ConsultationFeedbackCreate(BaseModel):
    rating: int = Field(ge=1, le=5)
    comment: str = Field(default="", max_length=1000)


def get_consultation_user_id(db: Session, user_id: int, claims: dict, create_missing: bool = False) -> int | None:
    if claims.get("account_source") != "auth_users":
        return user_id

    account = db.execute(
        text("""
            SELECT email, full_name, password_hash
            FROM auth_users
            WHERE id = :user_id AND role = 'public_user' AND is_active = 1
        """),
        {"user_id": user_id},
    ).mappings().first()
    if account is None:
        return None

    legacy_account = db.execute(
        text("""
            SELECT id, role, is_active FROM users
            WHERE LOWER(email) = :email
        """),
        {"email": account["email"].lower()},
    ).mappings().first()
    if legacy_account is not None:
        if legacy_account["role"] != "public_user" or not legacy_account["is_active"]:
            raise HTTPException(status_code=403, detail="The customer account is inactive.")
        return legacy_account["id"]

    if not create_missing:
        return None

    result = db.execute(
        text("""
            INSERT INTO users
                (full_name, email, password_hash, role, is_active, created_at)
            VALUES
                (:full_name, :email, :password_hash, 'public_user', 1, :created_at)
        """),
        {
            "full_name": account["full_name"] or account["email"].split("@", 1)[0],
            "email": account["email"].lower(),
            "password_hash": account["password_hash"],
            "created_at": datetime.now(),
        },
    )
    return result.lastrowid


@router.post("/consultations", status_code=201)
def create_consultation(
    data: ConsultationRequest,
    credentials: HTTPAuthorizationCredentials = Depends(bearer_scheme),
    db: Session = Depends(get_db),
):
    try:
        payload = jwt.decode(
            credentials.credentials,
            get_jwt_secret(),
            algorithms=[JWT_ALGORITHM],
        )
        user_id = int(payload["sub"])
    except (jwt.InvalidTokenError, KeyError, TypeError, ValueError):
        raise HTTPException(
            status_code=401,
            detail="Invalid or expired token.",
        )

    if not is_active_public_user(db, user_id):
        raise HTTPException(status_code=401, detail="User not found or inactive.")

    consultation_user_id = get_consultation_user_id(
        db, user_id, payload, create_missing=True
    )
    if consultation_user_id is None:
        raise HTTPException(status_code=401, detail="User not found or inactive.")

    if data.lawyer_id is not None:
        lawyer_columns = {
            column["name"]
            for column in inspect(db.get_bind()).get_columns("lawyers")
        }
        active_filter = " AND is_active = 1" if "is_active" in lawyer_columns else ""
        sample_select = ", is_demo" if "is_demo" in lawyer_columns else ""
        result = db.execute(
            text(
                "SELECT id"
                + sample_select
                + " FROM lawyers WHERE id = :lawyer_id"
                + active_filter
            ),
            {"lawyer_id": data.lawyer_id},
        )
        mappings = getattr(result, "mappings", None)
        lawyer = mappings().first() if mappings is not None else result.first()

        if not lawyer:
            raise HTTPException(status_code=404, detail="Selected lawyer was not found.")
        if "is_demo" in lawyer_columns and bool(lawyer["is_demo"]):
            raise HTTPException(
                status_code=409,
                detail="Demo lawyer profiles cannot receive consultation requests.",
            )

    subject = data.subject.strip()
    description = data.description.strip()

    if not subject or not description:
        raise HTTPException(
            status_code=422,
            detail="Subject and description cannot be empty.",
        )

    result = db.execute(
        text("""
            INSERT INTO consultation_requests
                (user_id, lawyer_id, subject, description, contact_name,
                 contact_email, contact_phone, requested_date, status, created_at)
            VALUES
                (:user_id, :lawyer_id, :subject, :description, :contact_name,
                 :contact_email, :contact_phone, :requested_date, :status, :created_at)
        """),
        {
            "user_id": consultation_user_id,
            "lawyer_id": data.lawyer_id,
            "subject": subject,
            "description": description,
            "contact_name": data.contact_name.strip(),
            "contact_email": str(data.contact_email).lower(),
            "contact_phone": data.contact_phone.strip(),
            "requested_date": data.requested_date,
            "status": "Pending",
            "created_at": datetime.now(),
        },
    )

    db.commit()

    return {
        "message": "Consultation request submitted successfully.",
        "consultation_id": result.lastrowid,
        "status": "Pending",
    }

@router.get("/consultations/my")
def get_my_consultation_count(
    credentials: HTTPAuthorizationCredentials = Depends(bearer_scheme),
    db: Session = Depends(get_db),
):
    try:
        payload = jwt.decode(
            credentials.credentials,
            get_jwt_secret(),
            algorithms=[JWT_ALGORITHM],
        )
        user_id = int(payload["sub"])
    except (jwt.InvalidTokenError, KeyError, TypeError, ValueError):
        raise HTTPException(
            status_code=401,
            detail="Invalid or expired token.",
        )

    if not is_active_public_user(db, user_id):
        raise HTTPException(
            status_code=401,
            detail="User not found or inactive.",
        )

    consultation_user_id = get_consultation_user_id(db, user_id, payload)
    if consultation_user_id is None:
        return {"count": 0, "consultations": []}

    count = db.execute(
        text("""
            SELECT COUNT(*)
            FROM consultation_requests
            WHERE user_id = :user_id
        """),
        {"user_id": consultation_user_id},
    ).scalar_one()

    consultations = db.execute(
        text("""
            SELECT cr.id, cr.subject, cr.description, cr.requested_date,
                   cr.status, cr.created_at, cr.lawyer_id,
                   l.name AS lawyer_name,
                   lf.rating AS feedback_rating,
                   CASE WHEN lf.id IS NULL THEN 0 ELSE 1 END AS feedback_submitted
            FROM consultation_requests AS cr
            LEFT JOIN lawyers AS l ON l.id = cr.lawyer_id
            LEFT JOIN lawyer_feedback AS lf
              ON lf.consultation_id = cr.id
             AND lf.reviewer_user_id = cr.user_id
            WHERE cr.user_id = :user_id
            ORDER BY cr.created_at DESC, cr.id DESC
        """),
        {"user_id": consultation_user_id},
    ).mappings().all()
    return {
        "count": count,
        "consultations": [dict(consultation) for consultation in consultations],
    }


@router.post("/consultations/{consultation_id}/feedback", status_code=201)
def submit_consultation_feedback(
    consultation_id: int,
    data: ConsultationFeedbackCreate,
    credentials: HTTPAuthorizationCredentials = Depends(bearer_scheme),
    db: Session = Depends(get_db),
):
    try:
        payload = jwt.decode(
            credentials.credentials,
            get_jwt_secret(),
            algorithms=[JWT_ALGORITHM],
        )
        user_id = int(payload["sub"])
    except (jwt.InvalidTokenError, KeyError, TypeError, ValueError) as exc:
        raise HTTPException(
            status_code=401,
            detail="Invalid or expired token.",
        ) from exc

    if not is_active_public_user(db, user_id):
        raise HTTPException(status_code=401, detail="User not found or inactive.")

    consultation_user_id = get_consultation_user_id(db, user_id, payload)
    if consultation_user_id is None:
        raise HTTPException(status_code=404, detail="Completed consultation not found.")

    consultation = db.execute(
        text("""
            SELECT id, lawyer_id, status
            FROM consultation_requests
            WHERE id = :consultation_id AND user_id = :user_id
        """),
        {"consultation_id": consultation_id, "user_id": consultation_user_id},
    ).mappings().first()
    if consultation is None or consultation["lawyer_id"] is None:
        raise HTTPException(status_code=404, detail="Completed consultation not found.")
    if consultation["status"] != "Completed":
        raise HTTPException(
            status_code=409,
            detail="Feedback is available after the consultation is completed.",
        )

    existing_feedback = db.query(LawyerFeedback).filter_by(
        consultation_id=consultation_id
    ).first()
    if existing_feedback is not None:
        raise HTTPException(
            status_code=409,
            detail="Feedback has already been submitted for this consultation.",
        )

    feedback = LawyerFeedback(
        consultation_id=consultation_id,
        lawyer_id=consultation["lawyer_id"],
        reviewer_user_id=consultation_user_id,
        rating=data.rating,
        comment=data.comment.strip() or None,
    )
    db.add(feedback)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status_code=409,
            detail="Feedback has already been submitted for this consultation.",
        ) from exc

    return {
        "consultation_id": consultation_id,
        "rating": feedback.rating,
        "feedback_submitted": True,
    }


@router.get("/cases/my-uploaded")
def get_my_uploaded_cases(
    credentials: HTTPAuthorizationCredentials = Depends(bearer_scheme),
    db: Session = Depends(get_db),
):
    try:
        payload = jwt.decode(
            credentials.credentials,
            get_jwt_secret(),
            algorithms=[JWT_ALGORITHM],
        )
        user_id = int(payload["sub"])
    except (jwt.InvalidTokenError, KeyError, TypeError, ValueError) as exc:
        raise HTTPException(status_code=401, detail="Invalid or expired token.") from exc
    if not is_active_public_user(db, user_id):
        raise HTTPException(status_code=401, detail="User not found or inactive.")

    rows = (
        db.query(UploadedCaseStatus, DatasetUpload.filename)
        .join(DatasetUpload, DatasetUpload.id == UploadedCaseStatus.dataset_id)
        .filter(
            UploadedCaseStatus.public_user_id == user_id,
            DatasetUpload.approval_status == "approved",
            DatasetUpload.validation_status == "valid",
        )
        .order_by(UploadedCaseStatus.updated_at.desc())
        .all()
    )
    return {
        "cases": [
            {
                "case_number": case.case_number,
                "title": case.title,
                "case_type": case.case_type,
                "court_name": case.court_name,
                "filing_date": case.filing_date.isoformat() if case.filing_date else None,
                "status": case.status,
                "status_source": case.status_source,
                "status_remarks": case.status_remarks,
                "decision_date": case.decision_date.isoformat() if case.decision_date else None,
                "dataset_filename": filename,
                "updated_at": case.updated_at.isoformat(),
            }
            for case, filename in rows
        ]
    }


@router.get("/lawyer/consultations")
def get_lawyer_consultations(
    identity: dict = Depends(get_linked_lawyer),
    db: Session = Depends(get_db),
):
    if identity["lawyer_id"] is None:
        raise HTTPException(
            status_code=409,
            detail="Save your professional profile before receiving consultation requests.",
        )
    consultations = db.execute(
        text("""
            SELECT id, subject, description, contact_name AS client_name,
                   contact_email, contact_phone, requested_date, created_at, status
            FROM consultation_requests
            WHERE lawyer_id = :lawyer_id
            ORDER BY created_at DESC, id DESC
        """),
        {"lawyer_id": identity["lawyer_id"]},
    ).mappings().all()
    return {"consultations": [dict(consultation) for consultation in consultations]}


@router.patch("/lawyer/consultations/{consultation_id}")
def update_lawyer_consultation_status(
    consultation_id: int,
    data: ConsultationStatusUpdate,
    identity: dict = Depends(get_linked_lawyer),
    db: Session = Depends(get_db),
):
    if identity["lawyer_id"] is None:
        raise HTTPException(status_code=409, detail="A saved lawyer profile is required.")

    previous_status = "Accepted" if data.status == "Completed" else "Pending"
    result = db.execute(
        text("""
            UPDATE consultation_requests
            SET status = :status
            WHERE id = :consultation_id
              AND lawyer_id = :lawyer_id
              AND status = :previous_status
        """),
        {
            "status": data.status,
            "previous_status": previous_status,
            "consultation_id": consultation_id,
            "lawyer_id": identity["lawyer_id"],
        },
    )
    if result.rowcount != 1:
        exists = db.execute(
            text("""
                SELECT status FROM consultation_requests
                WHERE id = :consultation_id AND lawyer_id = :lawyer_id
            """),
            {
                "consultation_id": consultation_id,
                "lawyer_id": identity["lawyer_id"],
            },
        ).first()
        if exists is None:
            raise HTTPException(status_code=404, detail="Consultation request was not found.")
        raise HTTPException(status_code=409, detail="This request has already been updated.")
    db.commit()
    return {"id": consultation_id, "status": data.status}
