
from datetime import datetime

import jwt
from fastapi import APIRouter, Depends, HTTPException
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import inspect, text
from sqlalchemy.orm import Session

from app.db.database import get_db
from app.user.auth_routes import get_jwt_secret, JWT_ALGORITHM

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

    user = db.execute(
        text("""
            SELECT id FROM users
            WHERE id = :user_id AND is_active = 1
        """),
        {"user_id": user_id},
    ).first()

    if not user:
        raise HTTPException(status_code=401, detail="User not found or inactive.")

    if data.lawyer_id is not None:
        lawyer_columns = {
            column["name"]
            for column in inspect(db.get_bind()).get_columns("lawyers")
        }
        active_filter = " AND is_active = 1" if "is_active" in lawyer_columns else ""
        lawyer = db.execute(
            text(
                "SELECT id FROM lawyers WHERE id = :lawyer_id"
                + active_filter
            ),
            {"lawyer_id": data.lawyer_id},
        ).first()

        if not lawyer:
            raise HTTPException(status_code=404, detail="Selected lawyer was not found.")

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
            "user_id": user_id,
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

    user = db.execute(
        text("""
            SELECT id FROM users
            WHERE id = :user_id AND is_active = 1
        """),
        {"user_id": user_id},
    ).first()

    if not user:
        raise HTTPException(
            status_code=401,
            detail="User not found or inactive.",
        )

    count = db.execute(
        text("""
            SELECT COUNT(*)
            FROM consultation_requests
            WHERE user_id = :user_id
        """),
        {"user_id": user_id},
    ).scalar_one()

    return {"count": count}
